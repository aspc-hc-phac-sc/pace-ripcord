# spider.py
import os
import traceback
import random
import asyncio
import csv
from typing import Dict, Set, List
from urllib.parse import urljoin, urlparse
from playwright.async_api import BrowserContext, Page, Playwright

try:
    from . import config
    from . import pace_logging
    from . import utils
    from . import sitemap
    from . import scraper
    from . import inspector
    from . import captcha
    from . import modal_handler
    from . import agm_bypass
    from . import dedup
except ImportError:
    import config
    import pace_logging
    import utils
    import sitemap
    import scraper
    import inspector
    import captcha
    import modal_handler
    import agm_bypass
    import dedup

logger = pace_logging.get_logger(__name__)

# Global controls
captcha_lock = asyncio.Lock()
pause_spider = asyncio.Event()
stop_spider = asyncio.Event()
pause_spider.set()  # Run by default
rate_limit_clear = asyncio.Event()
rate_limit_clear.set()

class RateLimited(Exception):
    """Raised when the site answers HTTP 429 Too Many Requests"""

    def __init__(self, url: str, retry_after: int):
        self.url = url
        self.retry_after = retry_after
        super().__init__(f"HTTP 429 at {url}")

BACKOFF_START = 30 # pause this many seconds when hit a 429 response, doubles each time to MAX
BACKOFF_MAX = 600
MIN_GAP = 1.0 # time to wait before crawling each page.
MAX_GAP = 30.0

class Throttle:
    """Limits concurrency in response to a HTTP 429 response"""

    def __init__(self, limit: int):
        self.limit = max(1, limit)
        self.active = 0
        self.gap = MIN_GAP
        self.next_start = 0.0
        self.strikes = 0 # number of times hit a 429 response
        self.resumed_at = 0.0 # time the last task ended
        self.started = {} # current task
        self.backing_off = False
        self.cond = asyncio.Condition()

    async def __aenter__(self):
        await wait_if_paused()
        loop = asyncio.get_running_loop()
        async with self.cond:
            await self.cond.wait_for(lambda: self.active < self.limit and rate_limit_clear.is_set())
            self.active += 1
            now = loop.time()
            start = max(now, self.next_start)
        await asyncio.sleep(start - now)
        while not rate_limit_clear.is_set():
            await rate_limit_clear.wait()
        self.started[asyncio.current_task()] = loop.time()

    async def __aexit__(self, exc_type, *exc):
        started = self.started.pop(asyncio.current_task(), 0.0)
        if exc_type is None and started > self.resumed_at:
            self.strikes = 0
        async with self.cond:
            self.active -= 1
            self.cond.notify_all()

    async def back_off(self, retry_after: int) -> None:
        if self.backing_off:
            await rate_limit_clear.wait()
            return

        self.backing_off = True
        self.strikes += 1
        delay = max(retry_after, min(BACKOFF_START * 2 ** (self.strikes - 1), BACKOFF_MAX))
        self.limit = max(1, self.limit // 2)
        self.gap = min(self.gap * 2, MAX_GAP)
        logger.warning(f"[WARN] HTTP 429 - (#{self.strikes} in a row) pausing all workers for {delay}s, concurrency now {self.limit}, {self.gap:g}s between pages")
        rate_limit_clear.clear()
        try:
            await asyncio.sleep(delay)
        finally:
            self.resumed_at = asyncio.get_running_loop().time()
            rate_limit_clear.set()
            self.backing_off = False
            async with self.cond:
                self.cond.notify_all()


class URLPriority:
    """URL priority levels for intelligent crawling"""
    PRODUCT = 1
    GALLERY = 2
    CONTENT = 3
    DANGEROUS = 99
    SKIP = 100


def classify_url_priority(url: str) -> int:
    """
    Classify URL by crawl priority and safety.
    Lower number = higher priority.
    """
    path = urlparse(url).path.lower()
    query = urlparse(url).query.lower()

    # SKIP: Never crawl these
    skip_patterns = [
        '/cart', '/checkout', '/basket',
        '/account', '/login', '/register', '/signin', '/signup', '/my-account',
        '/admin', '/wp-admin', '/dashboard',
        '/api/', '/ajax/', '/_next/', '/static/',
        '.pdf', '.zip', '.xml', '.json', '.css', '.js',
        '/password', '/reset',
    ]
    if any(pattern in path for pattern in skip_patterns):
        return URLPriority.SKIP

    # DANGEROUS: Might trigger CAPTCHA
    dangerous_patterns = [
        '/search', '?search=', '?q=', '?query=',
        '/wishlist', '/compare', '/favorite',
        '/reviews/submit', '/review/add',
        '?add-to-cart=', '?add_to_cart=',
        '/apply', '/submit',
    ]
    if any(pattern in path or pattern in query for pattern in dangerous_patterns):
        return URLPriority.DANGEROUS

    # PRODUCT: Highest value
    product_patterns = [
        '/product/', '/products/', '/item/', '/items/',
        '/p/', '/pd/', '/sku/', '/goods/',
    ]
    if any(pattern in path for pattern in product_patterns):
        return URLPriority.PRODUCT

    # GALLERY: High value
    gallery_patterns = [
        '/shop/', '/store/', '/catalog/',
        '/category/', '/categories/',
        '/collection/', '/collections/',
        '/brand/', '/brands/',
        '/tag/', '/tags/',
    ]
    if any(pattern in path for pattern in gallery_patterns):
        return URLPriority.GALLERY

    # CONTENT: Low priority but safe
    content_patterns = [
        '/about', '/contact', '/faq', '/help',
        '/blog/', '/news/', '/article/', '/post/',
        '/terms', '/privacy', '/policy',
        '/shipping', '/returns', '/warranty',
    ]
    if any(pattern in path for pattern in content_patterns):
        return URLPriority.CONTENT

    # Homepage
    if path in ['/', '']:
        return URLPriority.GALLERY

    # Default: treat as gallery (moderate priority)
    return URLPriority.GALLERY


def should_crawl_url(url: str) -> bool:
    """Check if URL should be crawled"""
    priority = classify_url_priority(url)
    return priority not in [URLPriority.SKIP, URLPriority.DANGEROUS]


async def wait_if_paused():
    """Wait if spider is paused"""
    await pause_spider.wait()
    await rate_limit_clear.wait()


def pause():
    """Pause the spider"""
    pause_spider.clear()


def resume():
    """Resume the spider"""
    pause_spider.set()

async def is_error_page(page: Page) -> bool:
    """
    Detect if page is an error/404 page.
    Returns True if page should be skipped.
    """
    try:
        # Check page title for error indicators
        title = await page.title()
        title_lower = title.lower()

        error_titles = [
            "404", "not found", "page not found",
            "error", "oops", "our bad",
            "page doesn't exist", "no longer available"
        ]

        if any(err in title_lower for err in error_titles):
            return True

        # Check page content for error patterns - TOO AGRESSIVE
        #content = await page.content()
        #content_lower = content.lower()
        #
        #error_patterns = [
        #    "error__head",
        #    "error__message",
        #    "error-404",
        #    "page-not-found",
        #    "product not found",
        #    "item no longer available",
        #    "this product is unavailable",
        #    "error__head_ourbad",  # Your specific 180smoke.ca error
        #    "error__message_exception"  # Your specific 180smoke.ca error
        #]
        #
        #if any(pattern in content_lower for pattern in error_patterns):
        #    if config.log_level <= 0:
        #        print(f"[DEBUG] Checking page: {page.url}")
        #        print(f"[DEBUG] Title: {title}")
        #        h1 = await page.evaluate("() => document.querySelector('h1')?.textContent || 'none'")
        #        print(f"[DEBUG] H1: {h1}")

        #    return True

        return False

    except Exception as e:
        if config.log_level <= 0:
            logger.debug(f"[DEBUG] Error checking if error page: {e}")
        return False

async def collect_all_urls(
    context: BrowserContext,
    base_url: str
) -> Dict[int, Set[str]]:
    """
    Collect URLs from multiple sources and organize by priority.
    Returns dict mapping priority to set of URLs.
    """
    all_urls = {
        URLPriority.PRODUCT: set(),
        URLPriority.GALLERY: set(),
        URLPriority.CONTENT: set(),
    }

    seen_urls = set()

    # Always include homepage
    seen_urls.add(utils.normalize_url(base_url))
    all_urls[URLPriority.GALLERY].add(utils.normalize_url(base_url))

    # Source 1: Sitemap
    if config.log_level <= 0:
        logger.info("[INFO] Collecting URLs from sitemap...")

    try:
        sitemap_urls, _ = await sitemap.get_sitemap(base_url, browser_context=context)

        for url in sitemap_urls:
            if not utils.on_same_site(url):
                continue

            normalized = utils.normalize_url(url)
            if normalized in seen_urls:
                continue

            priority = classify_url_priority(normalized)

            if priority == URLPriority.SKIP:
                continue

            if priority == URLPriority.DANGEROUS:
                if config.log_level <= 0:
                    logger.info(f"[SKIP] Dangerous: {normalized}")
                continue

            seen_urls.add(normalized)
            all_urls[priority].add(normalized)

        if config.log_level <= 0:
            logger.info(f"[INFO] Sitemap: {len(seen_urls)} valid URLs")

    except Exception as e:
        if config.log_level <= 1:
            logger.warning(f"[WARN] Error collecting sitemap: {e}")

    # Source 2: Homepage links (find categories not in sitemap)
    if config.log_level <= 0:
        logger.info("[INFO] Sampling homepage for additional URLs...")

    page = await context.new_page()
    try:
        await page.goto(base_url, timeout=15000, wait_until="domcontentloaded")
        homepage_links = await scraper.extract_links(page, base_url)

        new_count = 0
        for link in homepage_links:
            normalized = utils.normalize_url(link)

            if normalized in seen_urls or not utils.on_same_site(normalized):
                continue

            priority = classify_url_priority(normalized)

            if priority in [URLPriority.SKIP, URLPriority.DANGEROUS]:
                continue

            seen_urls.add(normalized)
            all_urls[priority].add(normalized)
            new_count += 1

        if config.log_level <= 0:
            logger.info(f"[INFO] Homepage: +{new_count} URLs")

    except Exception as e:
        if config.log_level <= 1:
            logger.warning(f"[WARN] Could not sample homepage: {e}")

    finally:
        await page.close()

    # Source 3: Sample a few gallery pages (find products not in sitemap)
    gallery_samples = list(all_urls[URLPriority.GALLERY])[:5]

    if gallery_samples and config.log_level <= 0:
        logger.info(f"[INFO] Sampling {len(gallery_samples)} gallery pages...")

    for gal_url in gallery_samples:
        page = await context.new_page()

        try:
            await page.goto(gal_url, timeout=10000, wait_until="domcontentloaded")
            gallery_links = await scraper.extract_links(page, gal_url)

            for link in gallery_links:
                normalized = utils.normalize_url(link)

                if normalized in seen_urls or not utils.on_same_site(normalized):
                    continue

                priority = classify_url_priority(normalized)

                # Only interested in products from galleries
                if priority == URLPriority.PRODUCT:
                    seen_urls.add(normalized)
                    all_urls[priority].add(normalized)

        except Exception:
            pass  # Silent fail for gallery sampling

        finally:
            await page.close()

    # Print summary
    total = sum(len(urls) for urls in all_urls.values())
    if config.log_level <= 0:
        logger.info(f"[INFO] Total URLs: {total}")
        logger.info(f"[INFO]   Product: {len(all_urls[URLPriority.PRODUCT])}")
        logger.info(f"[INFO]   Gallery: {len(all_urls[URLPriority.GALLERY])}")
        logger.info(f"[INFO]   Content: {len(all_urls[URLPriority.CONTENT])}")

    return all_urls

async def trap_page(page: Page) -> Dict:
    """Prevent a loaded page from redirecting before PACE can analyse it"""
    state = {"pinned": False, "blocked": []}
    cdp = await page.context.new_cdp_session(page)
    main_frame = (await cdp.send("Page.getFrameTree"))["frameTree"]["frame"]["id"]

    async def on_paused(ev):
        try:
            if state["pinned"] and ev.get("frameId") == main_frame:
                state["blocked"].append(ev["request"]["url"])
                logger.info(f"[INFO] Blocked redirect {page.url} -> {ev['request']['url']}")
                await cdp.send("Fetch.failRequest", {"requestId": ev["requestId"], "errorReason": "Aborted"})
            else:
                await cdp.send("Fetch.continueRequest", {"requestId": ev["requestId"]})
        except Exception as e:
            logger.warning(f"[WARN] trap handler error: {e}")

    cdp.on("Fetch.requestPaused", lambda ev: asyncio.create_task(on_paused(ev)))
    await cdp.send("Fetch.enable", {"patterns": [{"urlPattern": "*", "resourceType": "Document", "requestStage": "Request"}]})
#    async def handler(route, request):
#        try:
#            if (state["pinned"] and request.is_navigation_request() and request.frame == page.main_frame):
#                state["blocked"].append(request.url)
#                logger.info(f"[INFO] Blocked redirect {page.url} -> {request.url}")
#                await route.abort("aborted")
#                return
#        except Exception as e:
#            logger.warning(f"[WARN] trap handler error on {request.url}: {e}")
#        try:
#            await route.continue_()
#        except Exception:
#            pass
#
#    await page.route("**/*", handler)
    return state


async def crawl_page(
    url: str,
    page: Page,
    queue: asyncio.Queue,
    visited: set,
    semaphore: asyncio.Semaphore,
    playwright: Playwright
) -> None:
    """Crawl a single page"""

    async with semaphore:
        try:
            if config.log_level <= 0:
                logger.info(f"[INFO] Crawling: {url}")

            # Prevent redirect by trapping page
            trap = await trap_page(page)
            
            # Random delay (CAPTCHA avoidance)
            await asyncio.sleep(random.uniform(0.1, 0.3))

            # Navigate
            response = await page.goto(url, timeout=30000, wait_until="commit")

            trap["pinned"] = True
            await page.wait_for_load_state("domcontentloaded", timeout=30000)

            if response.status == 429:
                retry_after = response.headers.get("retry-after", "")
                raise RateLimited(url, min(int(retry_after), 300) if retry_after.isdigit() else 30)

            if response.status >= 400:
                if config.log_level <= 0:
                    logger.info(f"[SKIP] HTTP {response.status}: {url}")
                config.pages_skipped += 1
                return False

            if await is_error_page(page):
                if config.log_level <= 0:
                    logger.info(f"[SKIP] Error page detected: {url}")
                config.pages_skipped += 1
                return False


            if await agm_bypass.find_agm(page):
                trap["pinned"] = False
                if await agm_bypass.recheck_agm(page) and utils.normalize_url(page.url) != utils.normalize_url(url):
                    await page.goto(url, timeout=30000, wait_until="domcontentloaded") 
                trap["pinned"] = True

            await modal_handler.check_and_handle_modals(page)

            # Human-like behavior
            #await page.mouse.move(
            #    random.uniform(10, 560),
            #    random.uniform(10, 820),
            #    steps=30
            #)
            #await asyncio.sleep(random.uniform(0.1, 0.3))

            # Check for CAPTCHA
            if await captcha.detect_captcha(page):
                raise captcha.CaptchaDetected(url=url, page=page)

            # Inspect page
            await inspector.inspect_page(page)

            config._default_config.pages_visited += 1

            if config.log_level <= 0:
                logger.info(f"[INFO] Progress: {config._default_config.pages_visited} pages crawled, {config._default_config.pages_skipped} pages skipped.")

            return True

        except (captcha.CaptchaDetected, RateLimited):
            raise

        except Exception as e:
            if config.log_level <= 1:
                logger.warning(f"[WARN] Error crawling {url}: {e}")
            config._default_config.pages_skipped += 1
            return False


async def worker(
    context: BrowserContext,
    queue: asyncio.Queue,
    visited: set,
    semaphore: asyncio.Semaphore,
    playwright: Playwright
) -> None:
    """Worker that processes pages from queue"""

    last_url = None
    page = None

    try:
        while not stop_spider.is_set():
            task_complete = False

            try:
                await wait_if_paused()

                # Get next URL
                try:
                    url = await asyncio.wait_for(queue.get(), timeout=3)
                except asyncio.TimeoutError:
                    if config.log_level <= 0:
                        logger.info(f"[INFO] Worker idle, last: {last_url}")
                    break

                last_url = url

                # Skip if already visited
                if url in visited:
                    queue.task_done()
                    continue

                visited.add(url)

                # Create page
                page = await context.new_page()

                # Crawl
                crawled = await crawl_page(url, page, queue, visited, semaphore, playwright)

                task_complete = True

                # Check cutoff
                if config._default_config.page_cutoff > 0 and crawled:
                    if config._default_config.pages_visited >= config._default_config.page_cutoff:
                        if config.log_level <= 0:
                            logger.info(f"[INFO] Page cutoff reached ({config._default_config.pages_visited} pages)")
                        stop_spider.set()
                        utils.kill_queue(queue)
                        break

            except RateLimited as e:
                visited.discard(url)
                await queue.put(url)
                task_complete = True
                await semaphore.back_off(e.retry_after)

            except captcha.CaptchaDetected as e:
                visited.discard(url)
                await queue.put(url)
                task_complete = True
                async with captcha_lock:
                    if pause_spider.is_set():
                        pause()
                        try:
                            if config.log_level <= 0:
                                logger.info(f"[INFO] CAPTCHA at {url}")
                            await captcha.wait_for_manual_continue()
                        finally:
                            resume()
                            if config.log_level <= 0:
                                logger.info("[INFO] Crawl resumed")
                    else:
                        await pause_spider.wait()


            except asyncio.CancelledError:
                if config.log_level <= 0:
                    logger.info(f"[INFO] Worker cancelled at {last_url}")
                raise

            except Exception as e:
                if config.log_level <= 1:
                    logger.warning(f"[WARN] Worker error at {last_url}: {e}")

            finally:
                if task_complete:
                    queue.task_done()
                else:
                    # Log error
                    error_file = os.path.join(config.inspection_path, "PACE Errors.csv")
                    try:
                        with open(error_file, "a", newline="", encoding="utf-8") as f:
                            writer = csv.writer(f)
                            writer.writerow([url])
                    except Exception:
                        pass

                # Close page
                if page:
                    try:
                        await page.close()
                    except Exception:
                        pass
                    page = None

                if config.log_level <= 0:
                    logger.info(f"[INFO] Queue size: {queue.qsize()}")

    except Exception as e:
        if config.log_level <= 1:
            logger.warning(f"[WARN] Worker died: {e}")
            logger.warning(traceback.format_exc())

    finally:
        if page:
            try:
                await page.close()
            except Exception:
                pass


async def spider(
    context: BrowserContext,
    base_url: str,
    playwright: Playwright
) -> None:
    """
    Hybrid spider: Collects URLs from sitemap + selective crawling,
    then crawls in priority order (products first).
    """
    dedup.reset()
    stop_spider.clear()
    pause_spider.set()

    # Phase 1: Collect all URLs and prioritize
    if config.log_level <= 0:
        logger.info("[INFO] === Phase 1: URL Collection ===")

    url_sets = await collect_all_urls(context, base_url)

    # Phase 2: Build queue in priority order
    if config.log_level <= 0:
        logger.info("[INFO] === Phase 2: Queue Initialization ===")

    queue = asyncio.Queue()
    visited = set()

    priorities = [
        URLPriority.PRODUCT,
        URLPriority.GALLERY,
        URLPriority.CONTENT,
    ]

    for priority_level in priorities:
        for url in url_sets[priority_level]:
            await queue.put(url)

    if config.log_level <= 0:
        logger.info(f"[INFO] Queue: {queue.qsize()} URLs ready")
        logger.info("[INFO] === Phase 3: Crawling ===")

    # Phase 3: Crawl with workers
    semaphore = Throttle(config.max_concurrency) #asyncio.Semaphore(config.max_concurrency)
    num_workers = max(1, config.max_concurrency)

    workers = [
        asyncio.create_task(
            worker(context, queue, visited, semaphore, playwright)
        )
        for _ in range(num_workers)
    ]

    try:
        # Wait for completion
        await queue.join()
    finally: 
        # Cleanup
        for w in workers:
            w.cancel()

        await asyncio.gather(*workers, return_exceptions=True)

    if config.log_level <= 0:
        logger.info(f"[INFO] Crawling complete. Visited {len(visited)} pages")

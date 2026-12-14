# sitemap.py
import re
import requests
import asyncio
from urllib.parse import urlparse
from xml.etree import ElementTree as ET
from typing import Tuple, List, Set, Optional
from playwright.async_api import BrowserContext

try:
    from . import config
    from . import pace_logging
    from . import utils
except ImportError:
    import config
    import pace_logging
    import utils

logger = pace_logging.get_logger(__name__)

SITEMAP_RE = re.compile(r"(?im)^\s*Sitemap:\s*(\S+)")

SITEMAP_NS = {
    "sm": "http://www.sitemaps.org/schemas/sitemap/0.9",
    "image": "http://www.google.com/schemas/sitemap-image/1.1"
}

BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": (
        "text/html,application/xhtml+xml,application/xml;q=0.9,"
        "image/avif,image/webp,*/*;q=0.8"
    ),
    "Accept-Language": "en-CA,en-US;q=0.9,en;q=0.8",
    "Accept-Encoding": "gzip, deflate", #, br",
    "Cache-Control": "no-cache",
    "Pragma": "no-cache",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Upgrade-Insecure-Requests": "1",
}

def _fetch_text_requests(url: str, timeout: int = 10) -> str | None:
    """Fetch text content from URL with error handling"""
    try:
        r = requests.get(url, timeout=timeout, headers=BROWSER_HEADERS)
        #r.raise_for_status()
        if r.status_code >= 400:
            content_lower = r.text.lower()[:5000]
            has_sitemap_markers = (
                "xml sitemap" in content_lower or
                "<urlset" in content_lower or
                "<sitemapindex" in content_lower or
                "sitemap" in content_lower and ".xml" in content_lower
            )

            if not has_sitemap_markers:
                r.raise_for_status()  # Actually treat as error
        return r.text
    except requests.RequestException as e:
        if config.log_level <= 1:
            logger.warning(f"[WARN] Failed to fetch {url}: {e}")
        return None

async def _fetch_text_browser(context: BrowserContext, url: str, timeout: int = 10) -> str | None:
    page = None
    try:
        page = await context.new_page()
        response = await page.goto(url, timeout=timeout * 1000, wait_until="domcontentloaded")

        if not response:
            return None

        #if not response.ok:
        #    if config.log_level <= 0:
        #        print(f"[WARN] Browser fetch got status {response.status} for {url}")
        #    return None

        content_type = response.headers.get("content-type", "").lower()

        if "xml" in content_type:
            body = await response.body()
            content = body.decode("utf-8", errors="replace")
        else:
            content = await page.content()

        if not content or len(content) < 100:
            if config.log_level <= 0:
                logger.warning(f"[WARN] Browser fetch: empty/tiny response ({response.status}) for {url}")
            return None

        return content

    except Exception as e:
        if config.log_level <= 1:
            logger.warning(f"[WARN] Browser fetch failed for {url}: {e}")
        return None

    finally:
        await page.wait_for_timeout(30000)
        if page:
            try:
                await page.close()
            except Exception:
                pass

async def fetch_text(url: str, timeout: int = 10, browser_context: Optional[BrowserContext] = None) -> Optional[str]:
    text = _fetch_text_requests(url, timeout)
    if text:
        return text

    if browser_context:
        if config.log_level <= 0:
            logger.info(f"[INFO] Retrying {url} via browser")
        text = await _fetch_text_browser(browser_context, url, timeout)
        if text:
            return text

    if config.log_level <= 1:
        logger.warning(f"[WARN] Failed to fetch {url}")

    return None

def extract_sitemap_urls(xml_text: str) -> Tuple[Set[str], Set[str]]:
    """Extract all URLs from sitemap XML"""
    page_urls = set()
    image_urls = set()

    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as e:
        if config.log_level <= 1:
            logger.warning(f"[WARN] XML parse error: {e}")
        return page_urls, image_urls

    # Extract page URLs
    for loc in root.findall(".//sm:url/sm:loc", SITEMAP_NS):
        if loc.text:
            page_urls.add(loc.text.strip())

    # Also check without namespace (some sitemaps don't use it)
    if not page_urls:
        for loc in root.findall(".//url/loc"):
            if loc.text:
                page_urls.add(loc.text.strip())

    # Extract image URLs
    for loc in root.findall(".//image:image/image:loc", SITEMAP_NS):
        if loc.text:
            image_urls.add(loc.text.strip())

    return page_urls, image_urls


async def get_sitemap(url: str, browser_context: Optional[BrowserContext] = None) -> Tuple[Set[str], Set[str]]:
    """
    Find and parse sitemap(s) for a given URL.
    Tries multiple URL variants (with/without www, different schemes).
    Returns (page_urls, image_urls)
    """
    sitemap_urls_to_process = []
    page_urls = set()
    image_urls = set()

    # Generate URL variants to try
    from urllib.parse import urlparse
    from tldextract import extract as tld_extract

    url = url.rstrip("/") # cleanup

    parsed = urlparse(url)
    extracted = tld_extract(url)
    domain = f"{extracted.domain}.{extracted.suffix}"

    # Try both with and without www
    variants = [url]
    if extracted.subdomain == "www":
        # Has www, also try without
        no_www = f"{parsed.scheme}://{domain}"
        variants.append(no_www)
    elif not extracted.subdomain:
        # No www, also try with
        with_www = f"{parsed.scheme}://www.{domain}"
        variants.append(with_www)

    # Try robots.txt on each variant
    for variant in variants:
        robots_text = await fetch_text(f"{variant}/robots.txt")
        if robots_text:
            matches = SITEMAP_RE.findall(robots_text)
            if matches:
                sitemap_urls_to_process.extend(matches)
                if config.log_level <= 0:
                    logger.info(f"[INFO] Found {len(matches)} sitemap(s) in robots.txt at {variant}")
                break  # Found sitemaps, no need to try other variants

    # Fallback: try common sitemap locations on each variant
    if not sitemap_urls_to_process:
        SITEMAP_NAMES = [
            "sitemap.xml",
            "sitemap_index.xml",
            "sitemap-index.xml",
            "wp-sitemap.xml",
            "sitemap1.xml",
        ]

        for variant in variants:
            for name in SITEMAP_NAMES:
                candidate_url = f"{variant}/{name}"
                if await fetch_text(candidate_url):
                    sitemap_urls_to_process.append(candidate_url)
                    if config.log_level <= 0:
                        logger.info(f"[INFO] Found sitemap at {candidate_url}")
                    break

            if sitemap_urls_to_process:
                break  # Found a sitemap, stop trying variants

    if not sitemap_urls_to_process:
        if config.log_level <= 1:
            logger.warning("[WARN] Unable to find sitemap; will use fallback indexing")
        return page_urls, image_urls

    # Process all sitemaps (including nested sitemap indexes)
    processed = set()
    while sitemap_urls_to_process:
        sm_url = sitemap_urls_to_process.pop(0)

        if sm_url in processed:
            continue
        processed.add(sm_url)

        if config.log_level <= 0:
            logger.info(f"[INFO] Processing sitemap: {sm_url}")

        xml_text = await fetch_text(sm_url, browser_context=browser_context)
        if not xml_text:
            continue

        # Check if this is a sitemap index (contains other sitemaps)
        try:
            root = ET.fromstring(xml_text)
        except ET.ParseError:
            continue

        # Look for nested sitemaps
        sitemapindex = root.findall(".//sm:sitemap", SITEMAP_NS)
        if not sitemapindex:
            # Try without namespace
            sitemapindex = root.findall(".//sitemap")

        if sitemapindex:
            # This is a sitemap index, add child sitemaps to queue
            for sm in sitemapindex:
                loc = sm.find("sm:loc", SITEMAP_NS)
                if loc is None:
                    loc = sm.find("loc")  # Try without namespace
                if loc is not None and loc.text:
                    sitemap_urls_to_process.append(loc.text.strip())
            continue

        # Extract URLs from this sitemap
        p_urls, i_urls = extract_sitemap_urls(xml_text)
        page_urls.update(p_urls)
        image_urls.update(i_urls)

    if config.log_level <= 0:
        logger.info(f"[INFO] Found {len(page_urls)} page URLs and {len(image_urls)} image URLs")

    return page_urls, image_urls


def filter_sitemap_urls(urls: Set[str]) -> List[str]:
    """Filter sitemap URLs based on exclusion keywords"""
    EXCLUDE_KEYWORDS = utils.excel_column_to_list(
        config.heuristics_wb, "Page Type", "OTH SKIP"
    )

    # First filter to only same-site URLs (like original)
    same_site_urls = [url for url in urls if utils.on_same_site(url)]

    filtered = [config.base_url]  # Always include homepage

    for url in same_site_urls:
        # Check for excluded keywords
        path = urlparse(url).path.lower()
        if any(kw in path for kw in EXCLUDE_KEYWORDS):
            continue

        filtered.append(url)

    if config.log_level <= 0:
        logger.info(f"[INFO] Filtered {len(urls)} URLs -> {len(same_site_urls)} same-site -> {len(filtered)} after exclusions")

    return filtered

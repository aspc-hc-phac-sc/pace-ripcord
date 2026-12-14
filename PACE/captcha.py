# captcha.py
import sys
import asyncio
from typing import Optional
from playwright.async_api import Page, Response

try:
    from . import config
    from . import pace_logging
except ImportError:
    import config
    import pace_logging

logger = pace_logging.get_logger(__name__)


class CaptchaDetected(Exception):
    """Exception raised when CAPTCHA is detected"""

    def __init__(self, url: str, page: Page):
        self.url = url
        self.page = page
        super().__init__(f"CAPTCHA detected at {url}")


async def detect_captcha(page: Page, response: Optional[Response] = None) -> bool:
    """
    Detect if current page contains a CAPTCHA challenge.
    Uses multiple heuristics: title, HTML content, selectors, and HTTP response.
    Now more conservative to avoid false positives.
    """
    try:
        # Heuristic 1: Check page title (most reliable)
        try:
            title = (await page.title()).lower()
            captcha_titles = [
                "captcha",
                "are you human",
                "checking your browser",
                "just a moment",
                "attention required",
                "security check",
            ]

            # Only trigger if exact match or very clear CAPTCHA title
            for t in captcha_titles:
                if t in title:
                    if config.log_level <= 0:
                        logger.info(f"[INFO] CAPTCHA detected via title: {title}")
                    return True

        except Exception as e:
            if config.log_level <= 0:
                logger.debug(f"[DEBUG] Error checking page title: {e}")

        # Heuristic 2: Check for visible CAPTCHA iframes (most reliable)
        captcha_iframe_selectors = [
            "iframe[src*='recaptcha']",
            "iframe[src*='hcaptcha']",
            "iframe[src*='funcaptcha']",
        ]

        for selector in captcha_iframe_selectors:
            try:
                element = await page.query_selector(selector)
                if element:
                    # MUST be visible to count as CAPTCHA
                    try:
                        is_visible = await element.is_visible()
                        if is_visible:
                            if config.log_level <= 0:
                                logger.info(f"[INFO] CAPTCHA detected via visible iframe: {selector}")
                            return True
                    except Exception:
                        # If can't check visibility, don't assume CAPTCHA
                        pass

            except Exception as e:
                if config.log_level <= 0:
                    logger.debug(f"[DEBUG] Error checking iframe {selector}: {e}")
                continue

        # Heuristic 3: Check for visible CAPTCHA containers
        captcha_container_selectors = [
            ".g-recaptcha",
            ".h-recaptcha",
            "div.cf-browser-verification",  # Cloudflare challenge
        ]

        for selector in captcha_container_selectors:
            try:
                element = await page.query_selector(selector)
                if element:
                    try:
                        is_visible = await element.is_visible()
                        if is_visible:
                            if config.log_level <= 0:
                                logger.info(f"[INFO] CAPTCHA detected via visible container: {selector}")
                            return True
                    except Exception:
                        pass

            except Exception as e:
                if config.log_level <= 0:
                    logger.debug(f"[DEBUG] Error checking container {selector}: {e}")
                continue

        # Heuristic 4: Check HTML for active CAPTCHA scripts
        # Only check if CAPTCHA scripts are actually loaded and active
        try:
            html = (await page.content()).lower()

            # More specific patterns that indicate active CAPTCHA
            active_captcha_patterns = [
                "grecaptcha.render",  # reCAPTCHA being rendered
                "hcaptcha.render",    # hCAPTCHA being rendered
                "data-sitekey",       # Active CAPTCHA with sitekey
            ]

            for pattern in active_captcha_patterns:
                if pattern in html:
                    if config.log_level <= 0:
                        logger.info(f"[INFO] CAPTCHA detected via active pattern: {pattern}")
                    return True

        except Exception as e:
            if config.log_level <= 0:
                logger.debug(f"[DEBUG] Error checking HTML content: {e}")

        # Heuristic 5: Check HTTP response status (only for severe cases)
        if response:
            status = response.status

            # Only 403 with Cloudflare is likely CAPTCHA
            # 429 and 503 can be temporary - don't pause crawler for these
            if status == 403:
                try:
                    server_header = response.headers.get("server", "").lower()
                    if "cloudflare" in server_header:
                        if config.log_level <= 0:
                            logger.info(f"[INFO] CAPTCHA suspected via Cloudflare 403")
                        return True
                except Exception:
                    pass

        # No CAPTCHA detected
        return False

    except Exception as e:
        if config.log_level <= 1:
            logger.warning(f"[WARN] Error in CAPTCHA detection: {e}")
        # Err on the side of NOT detecting CAPTCHA (avoid false positives)
        return False

    except Exception as e:
        if config.log_level <= 1:
            logger.warning(f"[WARN] Error in CAPTCHA detection: {e}")
        # Err on the side of caution
        return False


async def wait_for_manual_continue() -> None:
    """
    Wait for user to press Enter after manually solving CAPTCHA.
    This is a blocking operation.
    """
    logger.warning("\n" + "="*60)
    logger.warning("CAPTCHA DETECTED - Manual Intervention Required")
    logger.warning("="*60)
    logger.warning("Please solve the CAPTCHA in your browser, then press ENTER to continue...")
    logger.warning("="*60 + "\n")

    try:
        # Use asyncio.to_thread for non-blocking input
        await asyncio.to_thread(sys.stdin.readline)
        logger.info("\n[INFO] Manual intervention complete, resuming crawl...")

    except Exception as e:
        logger.error(f"\n[ERROR] Error waiting for input: {e}")
        raise


async def inject_continue_button(page: Page) -> None:
    """
    Inject a button into the page that user can click after solving CAPTCHA.
    Alternative to terminal-based continuation.
    """
    try:
        await page.evaluate("""
            () => {
                // Don't inject if already exists
                if (document.getElementById('__captcha_continue__')) return;

                const btn = document.createElement('button');
                btn.id = '__captcha_continue__';
                btn.innerText = 'Continue PACE ✓';
                btn.style.position = 'fixed';
                btn.style.top = '20px';
                btn.style.right = '20px';
                btn.style.zIndex = '999999';
                btn.style.padding = '15px 20px';
                btn.style.backgroundColor = '#4CAF50';
                btn.style.color = 'white';
                btn.style.border = 'none';
                btn.style.borderRadius = '5px';
                btn.style.fontSize = '16px';
                btn.style.fontWeight = 'bold';
                btn.style.cursor = 'pointer';
                btn.style.boxShadow = '0 4px 6px rgba(0,0,0,0.3)';

                btn.onmouseover = () => {
                    btn.style.backgroundColor = '#45a049';
                };
                btn.onmouseout = () => {
                    btn.style.backgroundColor = '#4CAF50';
                };

                btn.onclick = () => {
                    window.__captchaSolved = true;
                    btn.innerText = 'Resuming...';
                    btn.style.backgroundColor = '#999';
                };

                document.body.appendChild(btn);
            }
        """)

    except Exception as e:
        if config.log_level <= 1:
            logger.warning(f"[WARN] Failed to inject continue button: {e}")


async def wait_for_continue(page: Page) -> None:
    """Wait for user to click the injected continue button"""
    try:
        await page.wait_for_function(
            "() => window.__captchaSolved === true",
            timeout=300000  # 5 minutes
        )
        logger.info("[INFO] Continue button clicked, resuming...")

    except Exception as e:
        if config.log_level <= 1:
            logger.warning(f"[WARN] Timeout waiting for continue button: {e}")
        raise


async def wait_for_captcha_solve(page: Page, timeout: int = 300) -> bool:
    """
    Wait for CAPTCHA elements to disappear from the page.
    Returns True if solved, False if timeout.
    """
    captcha_patterns = [
        "iframe[src*='recaptcha']",
        "iframe[src*='funcaptcha']",
        "iframe[src*='hcaptcha']",
        "iframe[src*='captcha']",
        ".g-recaptcha",
        ".h-recaptcha",
        "div[role='presentation'] >> iframe",
        "#captcha",
        "[class*='captcha']"
    ]

    start_time = asyncio.get_event_loop().time()

    try:
        while True:
            # Check if timeout exceeded
            if asyncio.get_event_loop().time() - start_time > timeout:
                if config.log_level <= 1:
                    logger.warning(f"[WARN] Timeout waiting for CAPTCHA solve")
                return False

            # Check if any CAPTCHA elements are still visible
            captcha_visible = False
            for pattern in captcha_patterns:
                try:
                    locator = page.locator(pattern).first
                    if await locator.is_visible():
                        captcha_visible = True
                        break
                except Exception:
                    # Element doesn't exist or can't be checked
                    continue

            # If no CAPTCHA elements visible, assume solved
            if not captcha_visible:
                if config.log_level <= 0:
                    logger.info("[INFO] CAPTCHA appears to be solved")
                return True

            # Wait a bit before checking again
            await asyncio.sleep(1)

    except Exception as e:
        if config.log_level <= 1:
            logger.warning(f"[WARN] Error waiting for CAPTCHA solve: {e}")
        return False


async def captcha_intervention(page: Page, use_button: bool = False) -> None:
    """
    Handle CAPTCHA intervention.

    Args:
        page: The page with CAPTCHA
        use_button: If True, inject button; if False, use terminal input
    """
    if config.log_level <= 0:
        logger.info(f"[INFO] CAPTCHA detected at {page.url}")

    try:
        if use_button:
            # Method 1: Inject button in page
            await inject_continue_button(page)
            await wait_for_continue(page)
        else:
            # Method 2: Terminal-based (simpler, more reliable)
            await wait_for_manual_continue()

            # Optional: Wait for CAPTCHA elements to disappear
            # This provides additional confirmation
            solved = await wait_for_captcha_solve(page, timeout=5)
            if not solved:
                if config.log_level <= 1:
                    logger.warning("[WARN] CAPTCHA elements still present, but continuing anyway")

    except Exception as e:
        if config.log_level <= 1:
            logger.warning(f"[WARN] Error in CAPTCHA intervention: {e}")
        # Don't re-raise - allow crawl to continue

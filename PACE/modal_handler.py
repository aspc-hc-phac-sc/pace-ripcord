# modal_handler.py
import re
import os
import time
import asyncio
from typing import Optional
from playwright.async_api import Page, Locator
 
try:
    from . import config
    from . import utils
    from . import inspector
    from . import scraper
    from . import agm_bypass
except ImportError:
    import config
    import utils
    import inspector
    import scraper
    import agm_bypass
 
 
MODAL_WATCH_MS = 3500     # how long to watch a freshly loaded page for popups
MODAL_QUIET_MS = 1500     # after closing a popup, keep watching this long for the next one
MAX_MODALS = 8            # per page
CLICK_TIMEOUT_MS = 2000   # Playwright's default is 30 s
 
PROMO_RE = re.compile(
    r"subscri|sign\s?up|newsletter|\bsave\b|discount|%\s*off|free shipping|welcome|exclusive|offer|"
    r"coupon|\bspin\b|\bwin\b|unlock|first order|\bjoin\b|special|\bsale\b|\bdeals?\b|"
    r"infolettre|abonne|rabais|réduction|\boffre", re.I)
COOKIE_RE = re.compile(r"cookie|consent|privacy|témoins|confidentialit", re.I)
 
# Labels of controls that close a popup (×, close, no thanks, reject cookies, ...)
CLOSE_RE = (r"^(×|✕|✖|x)$|(^|[^a-z])(close|dismiss|fermer)([^a-z]|$)|no,?\s*thanks|non,?\s*merci|maybe later|"
            r"not now|plus tard|reject|decline|refuse|necessary only|nécessaires")
# Labels we never click, even if they also match CLOSE_RE
NEVER_CLICK_RE = r"accept|agree|allow|subscri|sign\s?up|\bjoin\b|\bspin\b|claim|\bshop\b|\bbuy\b|\byes\b|\boui\b|submit|unlock"
 
_logged_modals: set[str] = set()   # popups already screenshotted in this inspection
 
 
async def detect_modal(page: Page) -> Optional[dict]:
    """
    Find the popup covering the page, if any: the outermost fixed (or high z-index)
    element that sits on top of the content at several points across the screen.
    Marks it with data-pace-modal and returns its text, or None.
    """
    try:
        return await page.evaluate("""() => {
            document.querySelectorAll('[data-pace-modal]').forEach(e => e.removeAttribute('data-pace-modal'));
            const vw = innerWidth, vh = innerHeight;
            const onTop = [];
            for (const fy of [.15, .3, .5, .7, .85])
                for (const fx of [.1, .3, .5, .7, .9]) onTop.push(document.elementFromPoint(vw * fx, vh * fy));
 
            const found = [];
            for (const el of document.body.querySelectorAll('*')) {
                const s = getComputedStyle(el);
                if (s.position !== 'fixed' && !(s.position === 'absolute' && +s.zIndex >= 1000)) continue;
                const r = el.getBoundingClientRect();
                if (r.width < 200 || r.height < 100) continue;                              // chat bubbles, badges
                if (el.closest('header, nav, [data-pace-hidden]')) continue;                // site header/menus, popups we hid
                if (r.top <= 0 && r.width >= vw * .9 && r.height < vh * .25) continue;      // fixed top bar
                if (el.querySelectorAll('a[href], button, input, select').length > 40) continue;  // page content
                const hits = onTop.filter(t => t && el.contains(t)).length;
                if (hits) found.push({el, hits});
            }
            const outer = found.filter(f => !found.some(o => o !== f && o.el.contains(f.el)));
            if (!outer.length) return null;
            const modal = outer.sort((a, b) => b.hits - a.hits)[0].el;
            modal.setAttribute('data-pace-modal', '1');
            const media = modal.querySelector('img, iframe');
            return {
                text: (modal.innerText || '').replace(/\\s+/g, ' ').trim().slice(0, 300),
                hasEmail: !!modal.querySelector('input[type=email], input[name*=mail i], input[placeholder*=mail i]'),
                media: media ? media.src : '',
            };
        }""")
    except Exception:
        return None     # page navigated / closed
 
 
def _is_promotional_popup(modal: dict) -> bool:
    """Promotions get screenshotted for assessment; cookie banners, sign-in prompts,
    store pickers, notices etc. are just closed."""
    text = modal["text"]
    if COOKIE_RE.search(text):
        return False
    image_only = len(text) < 10 and bool(modal["media"])     # promo text inside an image / iframe
    return modal["hasEmail"] or bool(PROMO_RE.search(text)) or image_only
 
 
async def find_close_button(page: Page) -> Optional[Locator]:
    """Best close control INSIDE the detected popup (never searches the rest of the page)."""
    found = await page.evaluate("""([closeRe, neverRe]) => {
        document.querySelectorAll('[data-pace-close]').forEach(e => e.removeAttribute('data-pace-close'));
        const modal = document.querySelector('[data-pace-modal]');
        if (!modal) return false;
        const close = new RegExp(closeRe, 'i'), never = new RegExp(neverRe, 'i');
        for (const el of modal.querySelectorAll('button, a, [role=button], [aria-label], [class*=close i], [class*=dismiss i]')) {
            const r = el.getBoundingClientRect();
            if (!r.width || r.width > 400 || r.height > 150) continue;
            const link = el.closest('a[href]');
            if (link && !/^(#|javascript:)/i.test(link.getAttribute('href') || '#')) continue;   // would leave the page
            const text = (el.innerText || '').trim();
            const attrs = [el.getAttribute('aria-label'), el.title, el.getAttribute('class')].join(' ');
            if (never.test(text) || !(close.test(text) || close.test(attrs))) continue;
            el.setAttribute('data-pace-close', '1');
            return true;
        }
        return false;
    }""", [CLOSE_RE, NEVER_CLICK_RE])
    return page.locator('[data-pace-close]').first if found else None
 
 
async def _modal_gone(page: Page, timeout_ms: int = 1500) -> bool:
    try:
        await page.locator('[data-pace-modal]').wait_for(state="hidden", timeout=timeout_ms)
        return True
    except Exception:
        return False
 
 
async def _hide_modal(page: Page) -> None:
    """Last resort: hide the popup with CSS and undo its page scroll lock
    (otherwise full-page screenshots are cut to one screen)."""
    await page.evaluate("""() => {
        const modal = document.querySelector('[data-pace-modal]');
        if (modal) modal.setAttribute('data-pace-hidden', '1');
        if (!document.getElementById('pace-hide')) {
            const st = document.createElement('style');
            st.id = 'pace-hide';
            st.textContent = '[data-pace-hidden]{display:none!important}' +
                             'html,body{overflow:visible!important;height:auto!important}';
            document.head.appendChild(st);
        }
    }""")
 
 
async def close_modal(page: Page) -> str:
    """Close the detected popup: its own close button, then Escape, then hide it."""
    close_btn = await find_close_button(page)
    if close_btn:
        try:
            await close_btn.click(timeout=CLICK_TIMEOUT_MS)
        except Exception:
            await close_btn.dispatch_event("click")          # covered by another layer
        if await _modal_gone(page):
            return "close button"
 
    await page.keyboard.press("Escape")
    if await _modal_gone(page, 800):
        return "Escape"
 
    await _hide_modal(page)
    return "hidden"
 
 
async def screenshot_modal(page: Page, modal: dict) -> None:
    """Screenshot a promotional popup once per inspection and log it for assessment in RIPCORD."""
    key = modal["text"].lower() + modal["media"]
    if key in _logged_modals:
        return
    _logged_modals.add(key)
 
    with config.screenshot_lock:
        screenshot_num = config._default_config.screenshot_count
        config._default_config.screenshot_count += 1
    safe_url = utils.url_to_path(page.url)
    screenshot_name = f"img{screenshot_num}_MODAL - {safe_url[-20:]}.png"
 
    # Viewport screenshot: shows the popup as a visitor sees it (a full-page one
    # stretches the backdrop over the whole page and loses the popup in the middle)
    try:
        await page.screenshot(path=os.path.join(config.inspection_path, "Images", screenshot_name))
    except Exception as e:
        if config.log_level <= 1:
            print(f"[WARN] Failed to take modal screenshot: {e}")
        return      # no image, no row
 
    h1 = await scraper.get_h1(page)
    assessment = {
        "screenshotName": screenshot_name,
        "productType": "vaping",
        "manufacturer": "",
        "brandName": h1[:100] if h1 else "",
        "concentrations": "",
        "volume": "",
        "otherInfo": "",
        "urlFound": page.url,
 
        "tvpa 30.1-1": 0,
        "tvpa 30.1-1_label": 0,
        "tvpa 30.1-1_image": 0,
        "tvpa 30.1-1_desc": 0,
        "tvpa 30.1-1_oth": 0,
        "tvpa 30.1-1_comment": "",
 
        "tvpa 30.1-2": 0,
        "tvpa 30.1-2_label": 0,
        "tvpa 30.1-2_image": 0,
        "tvpa 30.1-2_desc": 0,
        "tvpa 30.1-2_oth": 0,
        "tvpa 30.1-2_comment": "",
 
        "tvpa 30.2": 0,
        "tvpa 30.2_label": 0,
        "tvpa 30.2_image": 0,
        "tvpa 30.2_desc": 0,
        "tvpa 30.2_oth": 0,
        "tvpa 30.2_comment": "",
 
        "tvpa 30.21(1)": 0,
        "tvpa 30.21_label": 0,
        "tvpa 30.21_image": 0,
        "tvpa 30.21_desc": 0,
        "tvpa 30.21_oth": 0,
        "tvpa 30.21(1)_comment": "",
 
        "tvpa 30.48(1)": 0,
        "tvpa 30.48_label": 0,
        "tvpa 30.48_image": 0,
        "tvpa 30.48_desc": 0,
        "tvpa 30.48_oth": 0,
        "tvpa 30.48(1)_comment": "",
 
        "vppr 2(1)": 0,
        "vppr 2(1)_label": 0,
        "vppr 2(1)_image": 0,
        "vppr 2(1)_desc": 0,
        "vppr 2(1)_oth": 0,
        "vppr 2(1)_comment": "",
 
        "img_delete": 0
    }
    await inspector.write_assessment_to_file(assessment)
 
    if config.log_level <= 0:
        print(f"[INFO] Modal screenshot saved: {screenshot_name}")
 
 
async def handle_modal(page: Page, closed: set[str]) -> bool:
    """
    Detect one popup; screenshot it if promotional, then close it.
    Returns True if a popup was handled, False if none was found.
    """
    modal = await detect_modal(page)
    if not modal:
        return False

    if await agm_bypass.recheck_agm(page):
        return True
 
    if _is_promotional_popup(modal):
        await screenshot_modal(page, modal)
 
    if modal["text"] in closed:
        await _hide_modal(page)          # came back after we closed it - stop clicking
        how = "hidden (reappeared)"
    else:
        how = await close_modal(page)
    closed.add(modal["text"])
 
    if config.log_level <= 0:
        print(f"[INFO] Modal '{modal['text'][:60]}' closed via {how}")
    return True
 
 
async def check_and_handle_modals(page: Page, watch_ms: int = MODAL_WATCH_MS) -> None:
    """
    Handle popups until the page stays clear. Closing one popup often opens the next,
    so after each one keep watching for MODAL_QUIET_MS.
    Pass watch_ms=0 for a quick pass right before taking a screenshot.
    """
    start = last = time.monotonic()
    closed: set[str] = set()
    handled = 0
    try:
        while handled < MAX_MODALS:
            if await handle_modal(page, closed):
                handled += 1
                last = time.monotonic()
                continue
            now = time.monotonic()
            if (now - start) * 1000 >= watch_ms and (handled == 0 or (now - last) * 1000 >= MODAL_QUIET_MS):
                break
            await asyncio.sleep(0.3)
 
    except Exception as e:
        if config.log_level <= 1:
            print(f"[WARN] Error in modal checking: {e}")



#import random
#import asyncio
#from typing import Optional
#from playwright.async_api import Page, ElementHandle
#
#try:
#    from . import config
#    from . import pace_logging
#    from . import utils
#    from . import inspector
#    from . import scraper
#except ImportError:
#    import config
#    import pace_logging
#    import utils
#    import inspector
#    import scraper
#
#logger = pace_logging.get_logger(__name__)
#
#
#async def detect_modal(page: Page) -> Optional[ElementHandle]:
#    """
#    Detect if there's a modal/popup covering the page.
#    Returns the modal element if found, None otherwise.
#    """
#    try:
#        # Common modal/popup selectors
#        modal_selectors = [
#            # Generic modals
#            '[role="dialog"]',
#            '[role="alertdialog"]',
#            '.modal.show',
#            '.modal.in',
#            '.modal-open .modal',
#            '#modal',
#            '[class*="modal"][style*="display: block"]',
#            '[class*="modal"][style*="display:block"]',
#
#            # Popup overlays
#            '.popup',
#            '.popup-overlay',
#            '[class*="popup"][style*="display: block"]',
#
#            # Newsletter/promo popups
#            '[class*="newsletter"]',
#            '[class*="promotion"]',
#            '[class*="promo-popup"]',
#            '[id*="newsletter"]',
#            '[id*="popup"]',
#
#            # Age verification (non-standard ones)
#            '[class*="age-gate"]',
#            '[class*="age-verify"]',
#            '[id*="age-gate"]',
#
#            # Overlay/backdrop
#            '.overlay.active',
#            '.backdrop.show',
#            '[class*="overlay"][style*="display: block"]',
#        ]
#
#        candidates = []
#        for selector in modal_selectors:
#            try:
#                elements = await page.query_selector_all(selector)
#                for element in elements:
#                    if await element.is_visible():
#                        candidates.append((element, selector))
#            except Exception:
#                continue
#
#        for element, selector in candidates:
#            if await _is_promotional_popup(page, element):
#                if config.log_level <= 0:
#                    logger.info(f"[INFO] Promotional pop up detected: {selector}")
#                return element
#
#    except Exception as e:
#        if config.log_level <= 1:
#            logger.warning(f"[WARN] Error detecting modal: {e}")
#        return None
#
#    #    # Try each selector
#    #    for selector in modal_selectors:
#    #        try:
#    #            element = await page.query_selector(selector)
#    #            if element:
#    #                # Check if element is actually visible
#    #                is_visible = await element.is_visible()
#    #                if is_visible:
#    #                    if config.log_level <= 0:
#    #                        print(f"[INFO] Modal detected: {selector}")
#    #                    return element
#    #        except Exception:
#    #            continue
#    #
#    #    # Additional check: Look for elements with high z-index
#    #    try:
#    #        high_z_element = await page.evaluate("""
#    #            () => {
#    #                const elements = document.querySelectorAll('*');
#    #                for (let el of elements) {
#    #                    const style = window.getComputedStyle(el);
#    #                    const zIndex = parseInt(style.zIndex);
#    #                    const display = style.display;
#    #                    const visibility = style.visibility;
#    #
#    #                    // High z-index, visible, and takes up space
#    #                    if (zIndex > 1000 &&
#    #                        display !== 'none' &&
#    #                        visibility !== 'hidden' &&
#    #                        el.offsetWidth > 200 &&
#    #                        el.offsetHeight > 200) {
#    #                        return true;
#    #                    }
#    #                }
#    #                return false;
#    #            }
#    #        """)
#    #
#    #        if high_z_element:
#    #            # Try to get the actual element
#    #            modal = await page.query_selector('[style*="z-index"]')
#    #            if modal and await modal.is_visible():
#    #                if config.log_level <= 0:
#    #                    print("[INFO] Modal detected: high z-index element")
#    #                return modal
#    #
#    #    except Exception:
#    #        pass
#    #
#    #    return None
#    #
#    #except Exception as e:
#    #    if config.log_level <= 1:
#    #        print(f"[WARN] Error detecting modal: {e}")
#    #    return None
#
#async def _is_promotional_popup(page: Page, element: ElementHandle) -> bool:
#    """
#    Determine if an element is an intrusive promotional popup vs.
#    legitimate page content (footer newsletter, banner, etc.)
#    """
#    try:
#        # Gather element metrics
#        metrics = await page.evaluate("""
#            (el) => {
#                const rect = el.getBoundingClientRect();
#                const style = window.getComputedStyle(el);
#                const viewportW = window.innerWidth;
#                const viewportH = window.innerHeight;
#
#                // Is it in the viewport (not scrolled off-screen)?
#                const inViewport = rect.top < viewportH &&
#                                   rect.bottom > 0 &&
#                                   rect.left < viewportW &&
#                                   rect.right > 0;
#
#                // Is it positioned as an overlay?
#                const position = style.position;
#                const isOverlayPositioned = (position === 'fixed' || position === 'absolute');
#
#                // Does it have a high z-index?
#                const zIndex = parseInt(style.zIndex) || 0;
#
#                // How much of the viewport does it occupy?
#                const areaRatio = (rect.width * rect.height) / (viewportW * viewportH);
#
#                // Distance from viewport center (real popups center themselves)
#                const elCenterX = rect.left + rect.width / 2;
#                const elCenterY = rect.top + rect.height / 2;
#                const vpCenterX = viewportW / 2;
#                const vpCenterY = viewportH / 2;
#                const distFromCenter = Math.sqrt(
#                    Math.pow(elCenterX - vpCenterX, 2) +
#                    Math.pow(elCenterY - vpCenterY, 2)
#                );
#
#                // Get some text for content analysis
#                const text = (el.textContent || '').toLowerCase().substring(0, 500);
#
#                return {
#                    width: rect.width,
#                    height: rect.height,
#                    top: rect.top,
#                    inViewport: inViewport,
#                    isOverlayPositioned: isOverlayPositioned,
#                    zIndex: zIndex,
#                    areaRatio: areaRatio,
#                    distFromCenter: distFromCenter,
#                    text: text
#                };
#            }
#        """, element)
#
#        # === FILTER: Skip if not currently on screen ===
#        if not metrics['inViewport']:
#            return False
#
#        # === FILTER: Skip tiny elements (< 200x100) ===
#        if metrics['width'] < 200 or metrics['height'] < 100:
#            return False
#
#        # === FILTER: Skip huge elements that are basically the whole page ===
#        # These are usually not popups, they're page content
#        if metrics['areaRatio'] > 0.85:
#            return False
#
#        # === FILTER: Skip if positioned in normal document flow ===
#        # Real popups are always fixed or absolute positioned
#        if not metrics['isOverlayPositioned']:
#            return False
#
#        # === POSITIVE SIGNALS ===
#        signals = 0
#
#        # High z-index suggests overlay
#        if metrics['zIndex'] > 100:
#            signals += 1
#        if metrics['zIndex'] > 1000:
#            signals += 1
#
#        # Contains promotional keywords
#        promo_keywords = [
#            'subscribe', 'sign up', 'signup', 'newsletter',
#            'save', 'discount', '% off', 'free shipping',
#            'welcome', 'exclusive', 'offer', 'coupon',
#            'spin', 'win', 'unlock', 'first order',
#            'join', 'get started', 'special'
#        ]
#        text = metrics['text']
#        keyword_matches = sum(1 for kw in promo_keywords if kw in text)
#        if keyword_matches >= 1:
#            signals += 1
#        if keyword_matches >= 3:
#            signals += 1
#
#        # Has an input field (email capture is huge signal)
#        try:
#            has_email_input = await element.query_selector('input[type="email"], input[type="text"][name*="email" i]')
#            if has_email_input:
#                signals += 2  # Very strong signal
#        except Exception:
#            pass
#
#        # Has a close button (real popups always have one)
#        try:
#            has_close = await element.query_selector(
#                '[aria-label*="close" i], .close, [class*="close"], button:has-text("×"), button:has-text("X")'
#            )
#            if has_close:
#                signals += 1
#        except Exception:
#            pass
#
#        # Reasonably centered in viewport (real popups are centered)
#        # Distance under 400px from center is "centered enough"
#        if metrics['distFromCenter'] < 400:
#            signals += 1
#
#        # Reasonable modal size (25-75% of viewport area)
#        if 0.10 <= metrics['areaRatio'] <= 0.75:
#            signals += 1
#
#        # Need at least 2 positive signals to be considered a promo popup
#        return signals >= 2
#
#    except Exception as e:
#        if config.log_level <= 1:
#            logger.warning(f"[WARN] Error evaluating popup: {e}")
#        return False
#
#
#async def find_close_button(page: Page, modal: ElementHandle) -> Optional[ElementHandle]:
#    """
#    Find the close button within a modal.
#    Returns the close button element if found.
#    """
#    try:
#        # Common close button selectors (search within modal and globally)
#        close_selectors = [
#            # X buttons
#            'button[aria-label*="close" i]',
#            'button[aria-label*="dismiss" i]',
#            '[aria-label*="close" i]',
#            '[title*="close" i]',
#
#            # Classes
#            '.close',
#            '.modal-close',
#            '.popup-close',
#            '[class*="close-button"]',
#            '[class*="close-btn"]',
#
#            # Icons
#            '.fa-times',
#            '.fa-close',
#            '[class*="icon-close"]',
#            '[class*="icon-x"]',
#
#            # Text content
#            'button:has-text("Close")',
#            'button:has-text("X")',
#            'a:has-text("Close")',
#
#            # Generic buttons near top
#            'button[class*="close"]',
#            'a[class*="close"]',
#        ]
#
#        # Try to find close button within modal first
#        try:
#            for selector in close_selectors:
#                close_btn = await modal.query_selector(selector)
#                if close_btn and await close_btn.is_visible():
#                    if config.log_level <= 0:
#                        logger.info(f"[INFO] Found close button: {selector}")
#                    return close_btn
#        except Exception:
#            pass
#
#        # Try to find close button in page
#        for selector in close_selectors:
#            try:
#                close_btn = await page.query_selector(selector)
#                if close_btn and await close_btn.is_visible():
#                    if config.log_level <= 0:
#                        logger.info(f"[INFO] Found close button: {selector}")
#                    return close_btn
#            except Exception:
#                continue
#
#        return None
#
#    except Exception as e:
#        if config.log_level <= 1:
#            logger.warning(f"[WARN] Error finding close button: {e}")
#        return None
#
#
#async def handle_modal(page: Page) -> bool:
#    """
#    Detect and handle promotional modals/popups.
#    Takes screenshot of modal, then attempts to close it.
#    Returns True if modal was handled, False if no modal found.
#    """
#    try:
#        # Wait a moment for modal to fully appear
#        await page.wait_for_timeout(800)
#
#        # Check if modal exists
#        modal = await detect_modal(page)
#
#        if not modal:
#            return False
#
#        if config.log_level <= 0:
#            logger.info("[INFO] Handling modal popup...")
#
#        # Take screenshot of page WITH modal
#        safe_url = utils.url_to_path(page.url)
#        screenshot_name = f"img{config.screenshot_count}_MODAL - {safe_url[-20:]}.png"
#        saved_name = await utils.screenshot(page, screenshot_name)
#
#        if not save_name:
#            if config.log_level <= 1:
#                logger.warning(f"[WARN] failed to take screenshot: {screenshot_name}")
#            raise Exception
#
#        if config.log_level <= 0:
#            logger.info(f"[INFO] Modal screenshot saved: {screenshot_name}")
#
#        # Try to find and click close button
#        close_btn = await find_close_button(page, modal)
#
#        if close_btn:
#            try:
#                await close_btn.click()
#                await page.wait_for_timeout(500)  # Wait for modal to close
#                if config.log_level <= 0:
#                    logger.info("[INFO] Modal closed via close button")
#                return True
#            except Exception as e:
#                if config.log_level <= 0:
#                    logger.debug(f"[DEBUG] Close button click failed: {e}")
#
#        # Fallback 1: Try pressing Escape key
#        try:
#            await page.keyboard.press("Escape")
#            await page.wait_for_timeout(500)
#
#            # Check if modal is still there
#            modal_still_there = await detect_modal(page)
#            if not modal_still_there:
#                if config.log_level <= 0:
#                    logger.info("[INFO] Modal closed via Escape key")
#                return True
#        except Exception:
#            pass
#
#        # Fallback 2: Click outside modal (on overlay/backdrop)
#        try:
#            # Click at a random point outside the modal center
#            # Try clicking near edges where overlay usually is
#            click_x = random.choice([50, page.viewport_size["width"] - 50])
#            click_y = random.choice([50, page.viewport_size["height"] - 50])
#
#            await page.mouse.click(click_x, click_y)
#            await page.wait_for_timeout(500)
#
#            # Check if modal is still there
#            modal_still_there = await detect_modal(page)
#            if not modal_still_there:
#                if config.log_level <= 0:
#                    logger.info("[INFO] Modal closed via overlay click")
#                return True
#        except Exception:
#            pass
#
#        # Fallback 3: Click directly on modal element (might trigger close)
#        try:
#            # Get modal bounding box
#            box = await modal.bounding_box()
#            if box:
#                # Click in top-right corner (common close button location)
#                await page.mouse.click(
#                    box["x"] + box["width"] - 20,
#                    box["y"] + 20
#                )
#                await page.wait_for_timeout(500)
#
#                if config.log_level <= 0:
#                    logger.info("[INFO] Attempted to close modal via corner click")
#        except Exception:
#            pass
#
#        # If all else fails, just continue
#        # Modal might auto-dismiss or not block content
#        if config.log_level <= 0:
#            logger.info("[INFO] Could not close modal, continuing anyway")
#
#        logger.info("[INFO] Logging modal screenshot for assessment")
#
#        h1 = await scraper.get_h1(page)
#        assessment = {
#            "screenshotName": screenshot_name,
#            "productType": "vaping",
#            "manufacturer": "",  # Don't infer for non-product pages
#            "brandName": h1[:100] if h1 else "",  # Just use heading as identifier
#            "concentrations": "",
#            "volume": "",
#            "otherInfo": "",
#            "urlFound": page.url,
#
#            "tvpa 30.1-1": 0,
#            "tvpa 30.1-1_label": 0,
#            "tvpa 30.1-1_image": 0,
#            "tvpa 30.1-1_desc": 0,
#            "tvpa 30.1-1_oth": 0,
#            "tvpa 30.1-1_comment": "",
#
#            "tvpa 30.1-2": 0,
#            "tvpa 30.1-2_label": 0,
#            "tvpa 30.1-2_image": 0,
#            "tvpa 30.1-2_desc": 0,
#            "tvpa 30.1-2_oth": 0,
#            "tvpa 30.1-2_comment": "",
#
#            "tvpa 30.2": 0,
#            "tvpa 30.2_label": 0,
#            "tvpa 30.2_image": 0,
#            "tvpa 30.2_desc": 0,
#            "tvpa 30.2_oth": 0,
#            "tvpa 30.2_comment": "",
#
#            "tvpa 30.21(1)": 0,
#            "tvpa 30.21_label": 0,
#            "tvpa 30.21_image": 0,
#            "tvpa 30.21_desc": 0,
#            "tvpa 30.21_oth": 0,
#            "tvpa 30.21(1)_comment": "",
#
#            "tvpa 30.48(1)": 0,
#            "tvpa 30.48_label": 0,
#            "tvpa 30.48_image": 0,
#            "tvpa 30.48_desc": 0,
#            "tvpa 30.48_oth": 0,
#            "tvpa 30.48(1)_comment": "",
#
#            "vppr 2(1)": 0,
#            "vppr 2(1)_label": 0,
#            "vppr 2(1)_image": 0,
#            "vppr 2(1)_desc": 0,
#            "vppr 2(1)_oth": 0,
#            "vppr 2(1)_comment": "",
#
#            "img_delete": 0
#        }
#        await inspector.write_assessment_to_file(assessment)
#
#        return True
#
#    except Exception as e:
#        if config.log_level <= 1:
#            logger.warning(f"[WARN] Error handling modal: {e}")
#        return False
#
#
#async def check_and_handle_modals(page: Page) -> None:
#    """
#    Check for and handle any modals that might appear.
#    Can be called multiple times as modals might appear with delay.
#    """
#    try:
#        # Some modals appear immediately, some after a delay
#        # Check at 0.5s, 2s, and 4s intervals
#        #delays = [500, 2000, 4000]
#        delays = [1500, 4000]
#
#        for delay in delays:
#            await page.wait_for_timeout(delay)
#
#            modal_handled = await handle_modal(page)
#
#            if modal_handled:
#                # Give page time to settle after modal closes
#                await page.wait_for_timeout(1000)
#
#                # Check if another modal appeared
#                another_modal = await detect_modal(page)
#                if another_modal:
#                    if config.log_level <= 0:
#                        logger.info("[INFO] Another modal detected, handling...")
#                    await handle_modal(page)
#
#                # Exit early if we handled a modal
#                break
#
#    except Exception as e:
#        if config.log_level <= 1:
#            logger.warning(f"[WARN] Error in modal checking: {e}")

# utils.py
import os
import asyncio
import re
import base64
import hashlib
import traceback
from pathlib import Path
from typing import Optional, List
from tldextract import extract
from urllib.parse import urlparse, urlunparse, parse_qsl, urlencode
from playwright.async_api import Page, ElementHandle
from openpyxl import Workbook

try:
    from . import config
    from . import pace_logging
except ImportError:
    import config
    import pace_logging

logger = pace_logging.get_logger(__name__)


def normalize_url(url: str) -> str:
    """
    Normalize URL by removing fragments and query params we want to ignore.
    This prevents crawling duplicate pages.
    """
    IGNORE_KEYS = {"page"}  # Query params to keep

    parsed = urlparse(url)

    # Remove fragment
    parsed = parsed._replace(fragment="")

    # Remove trailing slash from path
    parsed = parsed._replace(path=parsed.path.rstrip("/"))

    # Filter query params - only keep ignored ones
    query_params = dict(parse_qsl(parsed.query))
    kept_params = {k: v for k, v in query_params.items() if k in IGNORE_KEYS}

    parsed = parsed._replace(query=urlencode(kept_params))

    return urlunparse(parsed)


def on_same_site(url: str) -> bool:
    """Check if URL is on the same domain as base_url"""
    if not validate_url(url):
        return False

    base_site = extract(config.base_url)
    url_site = extract(url)

    return (base_site.domain, base_site.suffix) == (url_site.domain, url_site.suffix)

LAZY_IMAGES_JS = Path(__file__).with_name("lazy_images.js")
IMAGE_WAIT_MS = 3000

async def wait_for_images(page: Page, timeout: int = 10000) -> None:
    """
    Make sure the images load before taking the screenshot.
    """
    try:
        result = await page.evaluate("ms => window[Symbol.for('pace.loadImages')]?.(ms)", 3000)
    except Exception as e:
        logger.warning(f"[WARN] Images may not have finished loading on {page.url}: {e}")
        return
    if not result:
        return


async def screenshot(page: Page, filename: str, timeout: float = 60.0) -> str:
    """
    Take a full-page screenshot with fallback to CDP if needed.
    Returns the filename on success, empty string on failure.
    """
    if not hasattr(config, 'inspection_path') or not config.inspection_path:
        logger.warning("[WARN] No inspection_path set, cannot save screenshot")
        return ""

    output_path = os.path.join(config.inspection_path, "Images", filename)
    await wait_for_images(page)

    try:
        try:
            dimensions = await page.evaluate("""
            () => ({
                width: Math.max(
                    document.body.scrollWidth,
                    document.documentElement.scrollWidth,
                    document.body.offsetWidth,
                    document.documentElement.offsetWidth
                ),
                height: Math.max(
                    document.body.scrollHeight,
                    document.documentElement.scrollHeight,
                    document.body.offsetHeight,
                    document.documentElement.offsetHeight
                )
            })
            """)

            page_width = dimensions["width"]
            page_height = dimensions["height"]

            max_width = 10000
            max_height= 100000

            #if page_width > max_width or page_height > max_height:
            #    logger.warning(f"[WARN] Skipping screenshot - page dimensions outside of normal browser page: {page_width}x{page_height} for {page.url}")
            #    return ""

            if page_width > max_width or page_height > max_height:
                logger.info(f"[INFO] Page dimentions {page_width}x{page_height} exceed limits, will clip to {min(page_width, max_width)}x{min(page_height, max_height)}")

        except Exception as dim_err:
            logger.warning(f"[WARN] Could not check page dimentions: {dim_err}")
            page_width = None
            page_height = None


        logger.info(f"[INFO] Taking screenshot: {filename}")

        # Try standard screenshot first
        try:

            # fix any "sticky" headers that will block content in full-page screenshot
            await page.add_style_tag(content="""
                header, nav,
                [class*="header"],
                [class*="warning"],
                [class*="banner"],
                [role="banner"] {
                    position: static !important;
                    top: auto !important;
                    z-index: auto !important;
                }
            """)

            await page.wait_for_timeout(300)

            if page_width and page_height:
                if page_width > max_width or page_height > max_height:
                    await page.screenshot(
                        path=output_path,
                        clip={"x":0, "y":0, "width": min(page_width, max_width), "height": min(page_height, max_height)},
                        animations="disabled",
                        timeout=int(timeout * 1000)
                    )
                else:
                    await page.screenshot(
                        path=output_path,
                        full_page=True,
                        animations="disabled",
                        timeout=int(timeout * 1000)
                    )
            else:
                await page.screenshot(
                    path=output_path,
                    full_page=True,
                    animations="disabled",
                    timeout=int(timeout * 1000)  # Convert to ms
                )

            #config._default_config.screenshot_count += 1

            logger.info(f"[INFO] Screenshot saved: {filename}")

            return filename

        except Exception as screenshot_err:
            # Fallback to CDP method
            logger.info(f"[INFO] Standard screenshot failed, trying CDP method...")

            session = await page.context.new_cdp_session(page)

            try:
                result = await asyncio.wait_for(
                    session.send(
                        "Page.captureScreenshot",
                        {
                            "format": "png",
                            "captureBeyondViewport": True,
                            "fromSurface": True
                        },
                    ),
                    timeout=timeout
                )

                # Write the base64 data to file
                with open(output_path, "wb") as f:
                    f.write(base64.b64decode(result["data"]))

                #config._default_config.screenshot_count += 1

                logger.info(f"[INFO] Screenshot saved via CDP: {filename}")

                return filename

            finally:
                # Close CDP session
                try:
                    await session.detach()
                except Exception:
                    pass

    except asyncio.TimeoutError:
        logger.warning(f"[WARN] Screenshot timeout for {page.url}")
        return ""

    except asyncio.CancelledError:
        logger.warning(f"[WARN] Screenshot cancelled for {page.url}")
        raise

    except Exception as e:
        logger.warning(f"[WARN] Screenshot failed for {page.url}: {e}")
        logger.warning(traceback.format_exc())
        return ""


async def hash_element(element: ElementHandle) -> str:
    """Generate MD5 hash of element's outer HTML"""
    try:
        outer_html = await element.evaluate("(element) => element.outerHTML")
        return hashlib.md5(str(outer_html).encode()).hexdigest()
    except Exception as e:
        # Return random hash if evaluation fails
        return hashlib.md5(str(id(element)).encode()).hexdigest()


def url_to_path(url: str) -> str:
    """
    Convert URL to a safe filename.
    Removes protocol and replaces special characters with underscores.
    """
    # Remove protocol
    url = re.sub(r"https?://", "", url)

    # Replace non-alphanumeric with underscore
    safe_filename = re.sub(r"[^a-zA-Z0-9]", "_", url)

    # Limit length (filesystem limits)
    if len(safe_filename) > 200:
        safe_filename = safe_filename[:200]

    return safe_filename


def kill_queue(queue: asyncio.Queue) -> None:
    """
    Empty and mark all items in queue as done.
    Used for emergency shutdown.
    """
    while not queue.empty():
        try:
            queue.get_nowait()
            queue.task_done()
        except asyncio.QueueEmpty:
            break


def excel_column_to_list(
    wb: Workbook,
    sheet_name: str,
    column_name: str
) -> List[str]:
    """
    Extract all non-null values from a column in an Excel sheet.
    Returns list of strings (all lowercased for comparison).
    """
    if not wb:
        logger.warning(f"[WARN] No workbook provided to excel_column_to_list")
        return []

    try:
        ws = wb[sheet_name]
    except KeyError:
        logger.warning(f"[WARN] Sheet '{sheet_name}' not found in workbook")
        return []

    # Build header mapping
    headers = {cell.value: idx for idx, cell in enumerate(ws[1], start=1)}

    if column_name not in headers:
        logger.warning(f"[WARN] Column '{column_name}' not found in sheet '{sheet_name}'")
        return []

    col_idx = headers[column_name]

    # Extract values (skip header row)
    values = [
        str(ws.cell(row=row, column=col_idx).value).lower().strip()
        for row in range(2, ws.max_row + 1)
        if ws.cell(row=row, column=col_idx).value is not None
    ]

    return values


def validate_url(url: str) -> bool:
    """Validate that URL is well-formed"""
    try:
        result = urlparse(url)
        return all([result.scheme in ("http", "https"), result.netloc])
    except Exception:
        return False


def truncate_string(s: str, max_length: int = 100) -> str:
    """Truncate string with ellipsis if too long"""
    if len(s) <= max_length:
        return s
    return s[:max_length-3] + "..."

# scraper.py
import asyncio
from typing import List
from playwright.async_api import Page, ElementHandle
from bs4 import BeautifulSoup
from urllib.parse import urljoin

try:
    from . import config
    from . import pace_logging
    from . import utils
except ImportError:
    import config
    import pace_logging
    import utils

logger = pace_logging.get_logger(__name__)


async def extract_links(page: Page, base_url: str) -> List[str]:
    """
    Extract all links from the current page.
    Returns list of normalized, absolute URLs on the same site.
    """
    try:
        # Extract all href attributes
        hrefs = await page.eval_on_selector_all(
            "a[href]",
            "els => els.map(e => e.href)"
        )

        clean = []
        for href in hrefs:
            try:
                # Make absolute and normalize
                absolute = urljoin(base_url, href)
                normalized = utils.normalize_url(absolute)

                # Only keep links on same site
                if utils.on_same_site(normalized):
                    clean.append(normalized)

            except Exception as e:
                # Skip malformed URLs
                if config.log_level <= 0:
                    logger.warning(f"[WARN] Skipping malformed URL {href}: {e}")
                continue

        # Remove duplicates while preserving order
        clean = list(dict.fromkeys(clean))

        if config.log_level <= 0:
            logger.info(f"[INFO] Extracted {len(clean)} unique links")

        return clean

    except Exception as e:
        if config.log_level <= 1:
            logger.warning(f"[WARN] Failed to extract links: {e}")
        return []


async def get_h1(page: Page) -> str:
    """
    Extract the main heading (h1) from the page.
    Tries multiple strategies to find the most relevant heading.
    """
    try:
        html = await page.content()
        soup = BeautifulSoup(html, "html.parser")

        # Strategy 1: Try specific product page selectors
        selectors = [
            "h1.product-title",
            "h1.product-name",
            "div#product-info h1",
            "div.product-details h1",
            "article h1",
            "main h1",
        ]

        for sel in selectors:
            el = soup.select_one(sel)
            if el:
                text = el.get_text(strip=True)
                # Filter out generic/navigation headings
                if text and text.lower() not in ["menu", "home", "products", "shop"]:
                    return text

        # Strategy 2: First h1 that's not generic
        all_h1s = soup.find_all("h1")
        for h1 in all_h1s:
            text = h1.get_text(strip=True)
            if text and text.lower() not in ["menu", "home", "products", "shop"]:
                return text

        # Strategy 3: Look for itemprop="name"
        el = soup.find(attrs={"itemprop": "name"})
        if el:
            text = el.get_text(strip=True)
            if text:
                return text

        # Strategy 4: Meta tags
        meta_title = (
            soup.find("meta", property="og:title") or
            soup.find("meta", attrs={"name": "title"})
        )
        if meta_title and meta_title.get("content"):
            return meta_title["content"].strip()

        # Strategy 5: Page title as last resort
        title = soup.find("title")
        if title:
            text = title.get_text(strip=True)
            # Remove site name suffix if present
            if " - " in text or " | " in text:
                text = text.split(" - ")[0].split(" | ")[0]
            return text.strip()

        return ""

    except Exception as e:
        if config.log_level <= 1:
            logger.warning(f"[WARN] Failed to extract h1: {e}")
        return ""


async def get_p(page: Page) -> str:
    """
    Extract the first paragraph text from the page.
    Used for compliance keyword detection.
    """
    try:
        html = await page.content()
        soup = BeautifulSoup(html, "html.parser")

        # Try to find product description paragraphs first
        description_selectors = [
            "div.product-description p",
            "div.description p",
            "article p",
            "main p",
        ]

        for sel in description_selectors:
            el = soup.select_one(sel)
            if el:
                text = el.get_text(strip=True)
                if text and len(text) > 20:  # Meaningful content
                    return text

        # Fallback: any p tag with substantial content
        all_p = soup.find_all("p")
        for p in all_p:
            text = p.get_text(strip=True)
            if text and len(text) > 20:
                return text

        return ""

    except Exception as e:
        if config.log_level <= 1:
            logger.warning(f"[WARN] Failed to extract paragraph: {e}")
        return ""


async def query_page(page: Page, selector: str) -> List[ElementHandle]:
    """
    Query page for elements matching selector.
    Returns list of ElementHandles for interaction.
    """
    try:
        locator = page.locator(selector)

        # Get element handles (for interaction)
        elements = await locator.element_handles()

        #if config.log_level <= 0:
        #    print(f"[DEBUG] Query '{selector}' found {len(elements)} elements")

        return elements

    except Exception as e:
        if config.log_level <= 1:
            logger.warning(f"[WARN] Failed to query selector '{selector}': {e}")
        return []


async def get_page_text(page: Page, max_length: int = 5000) -> str:
    """
    Extract visible text content from page.
    Useful for content analysis and keyword detection.
    """
    try:
        html = await page.content()
        soup = BeautifulSoup(html, "html.parser")

        # Remove script and style elements
        for script in soup(["script", "style", "nav", "header", "footer"]):
            script.decompose()

        # Get text
        text = soup.get_text("|", strip=True)

        # Clean up whitespace
        lines = (line.strip() for line in text.splitlines())
        chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
        text = ' '.join(chunk for chunk in chunks if chunk)

        # Truncate if too long
        if len(text) > max_length:
            text = text[:max_length]

        return text

    except Exception as e:
        if config.log_level <= 1:
            logger.warning(f"[WARN] Failed to extract page text: {e}")
        return ""


async def check_element_visible(page: Page, selector: str) -> bool:
    """Check if element matching selector is visible"""
    try:
        element = await page.query_selector(selector)
        if not element:
            return False

        is_visible = await element.is_visible()
        return is_visible

    except Exception:
        return False


async def get_element_text(element: ElementHandle, page: Page) -> str:
    """Safely extract text from an element"""
    try:
        text = await page.evaluate("(el) => el.textContent", element)
        return text.strip() if text else ""
    except Exception:
        return ""


async def get_element_attribute(
    element: ElementHandle,
    page: Page,
    attribute: str
) -> str:
    """Safely extract attribute from an element"""
    try:
        value = await page.evaluate(
            f"(el) => el.getAttribute('{attribute}')",
            element
        )
        return value.strip() if value else ""
    except Exception:
        return ""

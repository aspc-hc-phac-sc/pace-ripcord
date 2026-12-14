# inspector.py
import os
import asyncio
import csv
import re
from typing import Optional, Dict, Tuple
from urllib.parse import urlparse
from playwright.async_api import Page, ElementHandle

try:
    from . import config
    from . import pace_logging
    from . import heuristics
    from . import utils
    from . import scraper
    from . import dedup
except ImportError:
    import config
    import pace_logging
    import heuristics
    import utils
    import scraper
    import dedup

logger = pace_logging.get_logger(__name__)


async def identify_page_type(page: Page) -> Tuple[str, int, int]:
    """
    Identify whether page is a product page (PROD), gallery page (GAL), or inconclusive (INC).
    Returns (page_type, prod_score, gal_score) for transparency.

    Improved scoring system with better heuristics:
    - Product pages: Single item focus, add-to-cart, detailed info
    - Gallery pages: Multiple items, grid layout, filtering
    """
    try:
        PRODUCTPAGE_KEYS = heuristics.get("PROD")
        GALLERY_KEYS = heuristics.get("GAL")
        PRODUCTURL_KEYS = heuristics.get("PROD_URL")
        GALURL_KEYS = heuristics.get("GAL_URL")
        #PRODUCTPAGE_KEYS = utils.excel_column_to_list(
        #    config.heuristics_wb, "Page Type", "PROD"
        #)
        #GALLERY_KEYS = utils.excel_column_to_list(
        #    config.heuristics_wb, "Page Type", "GAL"
        #)
        #PRODUCTURL_KEYS = utils.excel_column_to_list(
        #    config.heuristics_wb, "Page Type", "PROD URL"
        #)
        #GALURL_KEYS = utils.excel_column_to_list(
        #    config.heuristics_wb, "Page Type", "GAL URL"
        #)

        prod_score = 0
        gal_score = 0

        # Heuristic 1: URL patterns (most reliable, check first)
        try:
            path = urlparse(page.url).path.lower().rstrip("/")

            # Strong product indicators in URL
            for hint in PRODUCTURL_KEYS:
                if hint in path:
                    prod_score += 3  # Increased weight for URL patterns

            # Strong gallery indicators in URL
            for hint in GALURL_KEYS:
                if hint in path:
                    gal_score += 3

        except Exception as e:
            if config.log_level <= 0:
                logger.warning(f"[WARN] Error in URL heuristic: {e}")

        # Heuristic 2: Button text (strong indicator)
        try:
            buttons = await scraper.query_page(page, "button, input[type='button'], input[type='submit'], a.button")

            add_to_cart_keywords = ["add to cart", "add to bag", "buy now", "purchase", "checkout"]
            view_more_keywords = ["view all", "show more", "load more", "see more", "view products"]

            for button in buttons[:30]:  # Check first 30 buttons
                try:
                    text = await scraper.get_element_text(button, page)
                    if text:
                        text_lower = text.lower().strip()

                        # Strong product page indicator
                        if any(keyword in text_lower for keyword in add_to_cart_keywords):
                            prod_score += 5  # Very strong signal

                        # Gallery page indicator
                        if any(keyword in text_lower for keyword in view_more_keywords):
                            gal_score += 2

                except Exception:
                    continue

        except Exception as e:
            if config.log_level <= 0:
                logger.warning(f"[WARN] Error checking buttons: {e}")

        # Heuristic 3: Form inputs (product pages have specific inputs)
        try:
            selects = await scraper.query_page(page, "select")
            inputs = await scraper.query_page(page, "input")

            # Check for product-specific controls
            quantity_found = False
            size_found = False

            for el in (selects + inputs)[:40]:
                try:
                    aria_label = await scraper.get_element_attribute(el, page, "aria-label")
                    placeholder = await scraper.get_element_attribute(el, page, "placeholder")
                    name_attr = await scraper.get_element_attribute(el, page, "name")
                    id_attr = await scraper.get_element_attribute(el, page, "id")

                    # Combine all attributes for checking
                    combined = " ".join(filter(None, [aria_label, placeholder, name_attr, id_attr])).lower()

                    # Quantity selector (strong product indicator)
                    if any(word in combined for word in ["quantity", "qty", "amount"]):
                        quantity_found = True
                        prod_score += 4

                    # Size/variant selector (product indicator)
                    if any(word in combined for word in ["size", "variant", "option", "flavor", "flavour", "color", "colour"]):
                        size_found = True
                        prod_score += 2

                    # Number input type (likely quantity)
                    el_type = await scraper.get_element_attribute(el, page, "type")
                    if el_type == "number" and not quantity_found:
                        prod_score += 2

                    # Gallery filters
                    if any(word in combined for word in ["filter", "sort", "search", "price range"]):
                        gal_score += 1

                except Exception:
                    continue

        except Exception as e:
            if config.log_level <= 0:
                logger.warning(f"[WARN] Error checking form inputs: {e}")

        # Heuristic 4: Large hero images (product pages typically have 1-3 large images)
        try:
            images = await scraper.query_page(page, "img")

            large_images = 0
            medium_images = 0

            for img in images[:30]:  # Check first 30 images
                try:
                    width = await page.evaluate("(el) => el.naturalWidth", img)
                    height = await page.evaluate("(el) => el.naturalHeight", img)

                    # Very large image (hero/product image)
                    if width >= 500 and height >= 500:
                        large_images += 1
                    # Medium images (gallery thumbnails)
                    elif width >= 200 and height >= 200:
                        medium_images += 1

                except Exception:
                    continue

            # 1-3 large images suggests product page
            if 1 <= large_images <= 3:
                prod_score += 3

            # Many medium images suggests gallery
            if medium_images >= 8:
                gal_score += 3

        except Exception as e:
            if config.log_level <= 0:
                logger.warning(f"[WARN] Error checking images: {e}")

        # Heuristic 5: Grid layout detection (gallery characteristic)
        try:
            # Look for common grid patterns
            grid_selectors = [
                "[class*='grid']",
                "[class*='product-list']",
                "[class*='product-grid']",
                "[class*='products']",
                ".grid",
                ".products",
                ".product-list"
            ]

            for selector in grid_selectors:
                try:
                    grid_elements = await page.query_selector_all(selector)
                    if len(grid_elements) > 0:
                        # Check if it contains multiple product-like items
                        first_grid = grid_elements[0]
                        children = await first_grid.query_selector_all("article, .product, .item, [class*='product-item']")

                        if len(children) >= 4:
                            gal_score += 4  # Strong gallery signal
                            break

                except Exception:
                    continue

        except Exception as e:
            if config.log_level <= 0:
                logger.warning(f"[WARN] Error checking grid layout: {e}")

        # Heuristic 6: Product schema markup
        try:
            # Check for structured data
            has_product_schema = await page.evaluate("""
                () => {
                    const scripts = document.querySelectorAll('script[type="application/ld+json"]');
                    for (let script of scripts) {
                        try {
                            const data = JSON.parse(script.textContent);
                            if (data['@type'] === 'Product' ||
                                (Array.isArray(data['@graph']) &&
                                 data['@graph'].some(item => item['@type'] === 'Product'))) {
                                return true;
                            }
                        } catch(e) {}
                    }
                    return false;
                }
            """)

            if has_product_schema:
                prod_score += 5  # Very reliable signal

        except Exception as e:
            if config.log_level <= 0:
                logger.warning(f"[WARN] Error checking schema: {e}")

        # Heuristic 7: Text content ratio (product pages have more descriptive text)
        try:
            # Get main content area
            text_content = await page.evaluate("""
                () => {
                    const main = document.querySelector('main, #main, .main, [role="main"]') || document.body;
                    return main.innerText.length;
                }
            """)

            # Product pages typically have substantial description
            if text_content > 500:
                prod_score += 1

        except Exception:
            pass

        # === Determine page type with improved logic ===

        # Default to inconclusive
        page_type = "INC"

        # Strong product signals
        if prod_score >= 12:  # Lowered threshold for better detection
            page_type = "PROD"

        # Strong gallery signals
        elif gal_score >= 6:
            page_type = "GAL"

        # Mixed signals - use difference
        elif prod_score > 0 and gal_score > 0:
            prod_ratio = prod_score / (prod_score + gal_score)
            if prod_ratio >= 0.65 and prod_score >= 6:  # Product needs to be clearly stronger
                page_type = "PROD"
            elif prod_ratio <= 0.40 and gal_score >= 5:
                page_type = "GAL"
            # else: remains INC

        # Weak product signal (better than nothing)
        elif prod_score >= 3:
            page_type = "PROD"

        # Weak gallery signal
        elif gal_score >= 3:
            page_type = "GAL"

        if config.log_level <= 0:
            logger.info(f"[INFO] Page type: {page_type} (PROD:{prod_score}, GAL:{gal_score})")

        return page_type, prod_score, gal_score

    except Exception as e:
        if config.log_level <= 1:
            logger.warning(f"[WARN] Error identifying page type: {e}")
        return "INC", 0, 0


async def is_nicotine_selector(page: Page, element: ElementHandle) -> bool:
    """Check if element is a nicotine concentration selector"""
    try:
        NICOTINE_LABELS = heuristics.get("NICOTINE_LABELS")
        NICOTINE_VALUES = heuristics.get("NICOTINE_VALUES")
        #NICOTINE_LABELS = utils.excel_column_to_list(
        #    config.heuristics_wb, "Part IV Assessments", "NICOTINE CONCENTRATION LABELS"
        #)
        #NICOTINE_VALUES = utils.excel_column_to_list(
        #    config.heuristics_wb, "Part IV Assessments", "NICOTINE CONCENTRATION"
        #)

        score = 0

        # Check option values
        options = await element.query_selector_all("option")
        if options:
            for opt in options[:20]:  # Limit check
                try:
                    text = await scraper.get_element_text(opt, page)
                    text_lower = text.lower()

                    if any(label in text_lower for label in NICOTINE_LABELS):
                        score += 1
                    elif any(str(val) in text_lower for val in NICOTINE_VALUES):
                        score += 1
                except Exception:
                    continue

        # Check label
        try:
            label = await page.evaluate(
                """
                (element) => {
                    const l = element.closest('label') ||
                              element.parentElement?.querySelector('label') ||
                              document.querySelector(`label[for="${element.id}"]`);
                    return l ? l.textContent : '';
                }
                """, element
            )

            if label:
                label_lower = label.lower()
                if any(lbl in label_lower for lbl in NICOTINE_LABELS):
                    score += 2

        except Exception:
            pass

        return score >= 2

    except Exception as e:
        if config.log_level <= 1:
            logger.warning(f"[WARN] Error checking nicotine selector: {e}")
        return False


async def flavour_assessment(page: Page) -> str:
    """Check for prohibited flavour mentions"""
    try:
        FLAVOURS = heuristics.get("FLAVOURS")

        h1 = await scraper.get_h1(page)
        text_content = await scraper.get_page_text(page)

        combined = (h1 + " " + text_content).lower()

        for flavour in FLAVOURS:
            if flavour in combined:
                return f"Possible Violation: {flavour.title()}"

        return ""

    except Exception as e:
        if config.log_level <= 1:
            logger.warning(f"[WARN] Error in flavour assessment: {e}")
        return ""


async def lifestyle_assessment(page: Page) -> str:
    """Check for lifestyle or testimonial content"""
    try:
        LIFESTYLE = heuristics.get("LIFESTYLE")

        h1 = await scraper.get_h1(page)
        text_content = await scraper.get_page_text(page)

        combined = (h1 + " " + text_content).lower()

        for lifestyle_keyword in LIFESTYLE:
            if lifestyle_keyword in combined:
                return f"Possible Violation: {lifestyle_keyword}"

        return ""

    except Exception as e:
        if config.log_level <= 1:
            logger.warning(f"[WARN] Error in lifestyle assessment: {e}")
        return ""


async def infer_flavours(page: Page) -> str:
    """Extract the flavour variants for this product from the heading or flavour selector"""
    _FLAVOURS_JS = r"""() => {
    const LABEL = /^\s*(flavou?r|saveur|go[uû]t|ar[oô]me|taste)s?\s*(:.*|\*)?\s*$/i;
    const ATTR = /flavou?r|saveur|go[uû]t|ar[oô]me|taste/i;
    const clean = s => (s || '').replace(/\s+/g, ' ')
        .replace(/\s*[-–(]?\s*(variant\s+)?(sold out|épuisé|unavailable|out of stock).*$/i, '')
        .replace(/\s*\(?[+-]?\s*\$\s*\d+(\.\d+)?\)?\s*$/, '')
        .trim();
    const isFlavourGroup = el => {
        if (ATTR.test((el.name || '') + ' ' + (el.id || ''))) return true;
        const labels = [...(el.labels || [])].map(l => l.innerText);
        labels.push(el.getAttribute('aria-label'),
                    el.closest('fieldset')?.querySelector('legend')?.innerText,
                    el.closest('tr')?.querySelector('th')?.innerText);
        for (let a = el.parentElement, i = 0; a && i < 3; a = a.parentElement, i++)
            labels.push((a.innerText || '').trim().split('\n')[0]);
        return labels.some(l => l && LABEL.test(l));
    };

    const groups = [...document.querySelectorAll('select')].map(s =>
        ({el: s, values: [...s.options].filter(o => o.value).map(o => o.text)}));
    const radios = {};
    for (const r of document.querySelectorAll('input[type=radio][name]')) (radios[r.name] ||= []).push(r);
    for (const rs of Object.values(radios))
        groups.push({el: rs[0], values: rs.map(r =>
            /^[a-z0-9_-]*$|^on$/.test(r.value) ? (r.labels?.[0]?.innerText || r.value) : r.value)});

    const group = groups.find(g => isFlavourGroup(g.el));
    if (!group) return [];
    const values = group.values.map(clean).filter(v => v && !/^(choose|select|choisir|sélectionner|please|--)/i.test(v));
    return [...new Set(values)];
    }"""

    try:
        flavours = await page.evaluate(_FLAVOURS_JS)
        if flavours:
            logger.info(f"[INFO] Extracted {len(flavours)} flavour variants")
        return flavours
    except Exception as e:
        logger.warning("[WARN] Failed to extract flavours: {e}")
        return []
    

async def infer_manufacturer(page: Page) -> str:
    """Try to infer manufacturer from page content"""
    try:
        MANUFACTURERS = heuristics.get("MANUFACTURER")

        h1 = await scraper.get_h1(page)
        h1_lower = h1.lower()

        for manufacturer in MANUFACTURERS:
            if manufacturer in h1_lower:
                return manufacturer.capitalize()

        # secondary check against manufacturer websites
        for manufacturer in MANUFACTURERS:
            if manufacturer in page.url.lower():
                return manufacturer.capitalize()

        return ""

    except Exception as e:
        if config.log_level <= 1:
            logger.warning(f"[WARN] Error inferring manufacturer: {e}")
        return ""

async def infer_concentration(page: Page) -> str:
    """Extract nicotine concentrations from page."""
    try:
        page_text = await scraper.get_page_text(page, max_length=3000)
        #h1 = await scraper.get_h1(page)

        concentrations_pattern = r"\b(\d+)\s*(mg|MG|mg/ml|mg / ml|mg / mL| mg/mL|MG/ML)\b"
        matches = re.findall(concentrations_pattern, page_text)
        #matches = re.findall(concentration_pattern, h1)

        concentrations = set()
        for value, unit in matches:
            concentrations.add(f"{value}{unit.lower()}")

        if concentrations:
            result = ", ".join(sorted(concentrations))
            if config.log_level <= 0:
                logger.info(f"[INFO] Extracted concentrations: {result}")
            return result

        return ""

    except Exception as e:
        if config.log_level <= 1:
            logger.warning(f"[WARN] failed extracting concentrations {e}")
        return ""

async def infer_volume(page: Page) -> str:
    """extract volume from page"""
    try:
        page_text = await scraper.get_page_text(page, max_length=3000)
        #h1 = await scraper.get_h1(page)

        volume_pattern = r"\b(\d+(?:\.\d+)?)\s*(ml|ML|mL)\b"
        matches = re.findall(volume_pattern, page_text)
        #matches = re.findall(volume_pattern, h1)

        volumes = set()
        for value, unit in matches:
            volumes.add(f"{value}ml")

        if volumes:
            result = ", ".join(sorted(volumes))
            if config.log_level <= 0:
                logger.info(f"[INFO] Extracted volumes: {result}")
            return result

        return ""

    except Exception as e:
        if config.log_level <= 1:
            logger.warning(f"[WARN] Failed to extract volumes {e}")
        return ""


async def write_assessment_to_file(assessment: Dict) -> None:
    """Write assessment record to inspection data file"""
    try:
        data_file = os.path.join(
            config.inspection_path, "Images", "inspection.dat"
        )

        with open(data_file, "a", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=assessment.keys())
            writer.writerow(assessment)
            logger.info(f"[INFO] Assessment written: {assessment['screenshotName']}")

    except Exception as e:
        logger.warning(f"[WARN] Error writing assessment: {e}")


async def process_product_page(page: Page, page_type: str, prod_score: int, gal_score: int) -> None:
    """
    Process a product page: extract data, run assessments, take screenshot.
    """
    try:
        # Extract product info
        h1 = await scraper.get_h1(page)
        manufacturer = await infer_manufacturer(page)

        concentrations = await infer_concentration(page)
        volumes = await infer_volume(page)

        flavours = await infer_flavours(page)

        # Remove manufacturer from brand name if present
        pattern = re.compile(manufacturer, re.IGNORECASE)
        brand_name = pattern.sub("", h1).strip()
        if concentrations:
            pattern = re.compile(concentrations.split(",")[0], re.IGNORECASE)
            brand_name = pattern.sub("", brand_name).strip()
        if volumes:
            pattern = re.compile(volumes.split(",")[0], re.IGNORECASE)
            brand_name = pattern.sub("", brand_name).strip()
        pattern = re.compile(re.escape("()"), re.IGNORECASE)
        brand_name = pattern.sub("", brand_name).strip()
        brand_name = brand_name.replace(" - ", "").strip()
        #brand_name = h1.replace(manufacturer, "").strip() if manufacturer else h1
        #brand_name = brand_name.replace(concentrations, "").strip() if concentrations else brand_name
        #brand_name = brand_name.replace(volumes, "").strip() if volumes else brand_name
        #brand_name = brand_name.replace("()", "").strip()


        # Run compliance assessments
        lifestyle_flag = await lifestyle_assessment(page)
        flavour_flag = await flavour_assessment(page)

        # Create assessment record
        safe_url = utils.url_to_path(page.url)
        screenshot_num = config._default_config.screenshot_count
        with config.screenshot_lock:
            screenshot_num = config._default_config.screenshot_count
            config._default_config.screenshot_count += 1

        screenshot_name = f"img{screenshot_num} - {page_type} - {safe_url[-20:]}.png"

        assessment = {
            "screenshotName": screenshot_name,
            "productType": "vaping",
            "manufacturer": manufacturer,
            "brandname": "; ".join(flavours) or brand_name,
            "concentrations": concentrations,
            "volume": volumes,
            "otherInfo": brand_name if flavours else "",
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

            "tvpa 30.2": 1 if lifestyle_flag else 0,
            "tvpa 30.2_label": 0,
            "tvpa 30.2_image": 0,
            "tvpa 30.2_desc": 1 if lifestyle_flag else 0,
            "tvpa 30.2_oth": 0,
            "tvpa 30.2_comment": lifestyle_flag,

            "tvpa 30.21(1)": 0,
            "tvpa 30.21_label": 0,
            "tvpa 30.21_image": 0,
            "tvpa 30.21_desc": 0,
            "tvpa 30.21_oth": 0,
            "tvpa 30.21(1)_comment": "",

            "tvpa 30.48(1)": 1 if flavour_flag else 0,
            "tvpa 30.48_label": 0,
            "tvpa 30.48_image": 0,
            "tvpa 30.48_desc": 1 if flavour_flag else 0,
            "tvpa 30.48_oth": 0,
            "tvpa 30.48(1)_comment": flavour_flag,

            "vppr 2(1)": 0,
            "vppr 2(1)_label": 0,
            "vppr 2(1)_image": 0,
            "vppr 2(1)_desc": 0,
            "vppr 2(1)_oth": 0,
            "vppr 2(1)_comment": "",

            "img_delete": 0
        }

        # Try to open nicotine selector for screenshot
        try:
            selects = await scraper.query_page(page, "select")
            for select in selects[:10]:  # Limit check
                if await is_nicotine_selector(page, select):
                    await select.click()
                    await page.wait_for_timeout(300)
                    break
        except Exception as e:
            logger.warning(f"[WARN] Could not open nicotine selector: {e}")

        # Write to data file
        await write_assessment_to_file(assessment)

        # Take screenshot
        await utils.screenshot(page, screenshot_name)

    except Exception as e:
        logger.warning(f"[WARN] Error processing product page: {e}")


async def process_non_product_page(page: Page, page_type: str) -> None:
    """
    Process gallery or inconclusive pages: minimal data, just screenshot.
    Still writes to inspection.dat for review in RIPCORD.
    """
    try:
        safe_url = utils.url_to_path(page.url)

        screenshot_num = config._default_config.screenshot_count
        with config.screenshot_lock:
            screenshot_num = config._default_config.screenshot_count
            config._default_config.screenshot_count += 1

        screenshot_name = f"img{screenshot_num} - {page_type} - {safe_url[-20:]}.png"

        # Get heading for reference (but don't try to extract manufacturer)
        h1 = await scraper.get_h1(page)

        # Create minimal assessment record
        assessment = {
            "screenshotName": screenshot_name,
            "productType": "vaping",
            "manufacturer": "",  # Don't infer for non-product pages
            "brandName": h1[:100] if h1 else "",  # Just use heading as identifier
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

        # Write to data file (so it appears in RIPCORD)
        await write_assessment_to_file(assessment)

        # Take screenshot
        await utils.screenshot(page, screenshot_name)

    except Exception as e:
        logger.warning(f"[WARN] Error processing non-product page: {e}")


async def inspect_page(page: Page) -> None:
    """
    Main inspection entry point.
    Identifies page type and processes accordingly.
    ALL pages are written to inspection.dat for review.
    """
    try:
        if await dedup.is_duplicate(page): return
        # Identify page type (returns scores for transparency)
        page_type, prod_score, gal_score = await identify_page_type(page)

        if config.log_level <= 0:
            page_heading = await scraper.get_h1(page)
            logger.info(f"[INFO] Inspecting: {page_type} - {page_heading[:50]}")

        # Process based on type
        if page_type == "PROD":
            # Product page - extract detailed info and assessments
            await asyncio.wait_for(
                process_product_page(page, page_type, prod_score, gal_score),
                timeout=90
            )

        else:
            # Gallery or inconclusive - still write to file for review
            await asyncio.wait_for(
                process_non_product_page(page, page_type),
                timeout=60
            )

    except asyncio.TimeoutError:
        if config.log_level <= 1:
            logger.warning(f"[WARN] Inspection timeout for {page.url}")

    except Exception as e:
        if config.log_level <= 1:
            logger.warning(f"[WARN] Error inspecting page {page.url}: {e}")

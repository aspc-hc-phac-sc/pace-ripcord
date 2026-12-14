#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PACE - Promotion Analysis and Collection Engine
Automated web inspection for tobacco/vaping compliance
"""
import os
import sys
import asyncio
import argparse
from datetime import datetime
from pathlib import Path
from typing import Optional
import csv
import traceback
from tldextract import extract
from playwright.async_api import async_playwright, Playwright, Browser, BrowserContext

# Import modules
try:
    from . import config
    from . import heuristics
    from . import pace_logging
    from . import postprocess
    from . import utils
    from .spider import spider
    from .agm_bypass import agm_bypass
except ImportError:
    import config
    import heuristics
    import pace_logging
    import postprocess
    import utils
    from spider import spider
    from agm_bypass import agm_bypass

logger = pace_logging.get_logger(__name__)


class PACERunner:
    """Main PACE runner with proper state management"""

    def __init__(
        self,
        base_url: str,
        inspector: str = "Inspector",
        headless: bool = True,
        testing: bool = False,
        page_cutoff: int = 500
    ):
        self.base_url = base_url
        self.inspector = inspector
        self.headless = headless
        self.testing = testing
        self.page_cutoff = page_cutoff

        # Extract domain for inspection path
        self.establishment = extract(base_url).domain
        self.date = datetime.today().strftime("%Y-%m-%d")

        # Initialize config
        self.config = config.Config(
            testing=testing,
            page_cutoff=page_cutoff,
            headless=headless,
            base_url=base_url
        )

        # IMPORTANT: Update the global config instance for other modules
        config._default_config = self.config

        # Set up inspection directory
        self._setup_inspection_directory()

    def _setup_inspection_directory(self) -> None:
        """Create inspection directory structure"""
        rootdir = Path(__file__).parent
        logger.debug("DEBUG:  %s", self.inspector)
        inspection_name = f"{self.inspector} - {self.establishment} - {self.date}"
        self.config.inspection_path = rootdir / "Inspections" / inspection_name

        # Create directories
        images_dir = self.config.inspection_path / "Images"
        images_dir.mkdir(parents=True, exist_ok=True)

        # Start the inspection log file (PACE.log) alongside the other outputs
        pace_logging.start_inspection_log(self.config.inspection_path)

        logger.info(f"[INFO] Inspection directory: {self.config.inspection_path}")

    def _initialize_output_files(self) -> None:
        """Initialize CSV files for output"""
        # Error log
        error_file = self.config.inspection_path / "PACE Errors.csv"
        with open(error_file, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["URL Error"])

        # Assessment data file
        data_file = self.config.inspection_path / "Images" / "inspection.dat"
        with open(data_file, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow([
                "screenshotName",
                "productType",
                "manufacturer",
                "brandname",
                "concentrations",
                "volume",
                "otherInfo",
                "urlFound",

                "tvpa 30.1-1",
                "tvpa 30.1-1_label",
                "tvpa 30.1-1_image",
                "tvpa 30.1-1_desc",
                "tvpa 30.1-1_oth",
                "tvpa 30.1-1_comment",

                "tvpa 30.1-2",
                "tvpa 30.1-2_label",
                "tvpa 30.1-2_image",
                "tvpa 30.1-2_desc",
                "tvpa 30.1-2_oth",
                "tvpa 30.1-2_comment",

                "tvpa 30.2",
                "tvpa 30.2_label",
                "tvpa 30.2_image",
                "tvpa 30.2_desc",
                "tvpa 30.2_oth",
                "tvpa 30.2_comment",

                "tvpa 30.21(1)",
                "tvpa 30.21(1)_label",
                "tvpa 30.21(1)_image",
                "tvpa 30.21(1)_desc",
                "tvpa 30.21(1)_oth",
                "tvpa 30.21(1)_comment",

                "tvpa 30.48(1)",
                "tvpa 30.48(1)_label",
                "tvpa 30.48(1)_image",
                "tvpa 30.48(1)_desc",
                "tvpa 30.48(1)_oth",
                "tvpa 30.48(1)_comment",

                "vppr 2(1)",
                "vppr 2(1)_label",
                "vppr 2(1)_image",
                "vppr 2(1)_desc",
                "vppr 2(1)_oth",
                "vppr 2(1)_comment",

                "img_delete"
            ])

        logger.info("[INFO] Output files initialized")

    async def run_inspection(self, playwright: Playwright) -> dict:
        """
        Run the inspection workflow with intelligent URL resolution.
        Returns dict with statistics and results
        """
        browser = None
        context = None

        try:
            # Launch browser
            logger.info(f"[INFO] Launching browser (headless={self.headless})...")
            browser = await playwright.chromium.launch(
                headless=self.headless,
                slow_mo=self.config.slowmo,
                args=[
                    #"--disable-features=AutomationControlled",
                    "--disable-blink-features=AutomationControlled",
                    #"--no-sandbox",
                    #"--disable-gpu",
                ]
            )

            # Create context
            context = await browser.new_context(bypass_csp=True)
            await context.add_init_script(path=utils.LAZY_IMAGES_JS)
            page = await context.new_page()

            # Navigate to base URL and resolve canonical URL
            logger.info(f"[INFO] Navigating to {self.base_url}...")
            response = await page.goto(self.base_url, timeout=30000, wait_until="domcontentloaded")
            await page.wait_for_timeout(500)

            # Check if we were redirected to a different URL
            final_url = page.url
            if final_url != self.base_url:
                from urllib.parse import urlparse
                input_parsed = urlparse(self.base_url)
                final_parsed = urlparse(final_url)

                # Check if it's a meaningful redirect (not just trailing slash)
                if input_parsed.netloc != final_parsed.netloc:
                    logger.info(f"[INFO] Redirected: {self.base_url} -> {final_url}")
                    logger.info(f"[INFO] Updating base_url to canonical URL: {final_url}")

                    # Update config with canonical URL
                    self.base_url = final_url
                    self.config.base_url = final_url

                    # Update establishment name if domain changed
                    from tldextract import extract
                    self.establishment = extract(final_url).domain


            # Attempt age gate bypass
            logger.info("[INFO] Attempting age gate bypass...")
            agm_type = await agm_bypass(page)
            logger.info(f"[INFO] Age gate type: {agm_type}")

            # Run spider to crawl site
            logger.info("[INFO] Starting spider...")
            await spider(context, self.base_url, playwright)

            # Collect statistics
            stats = {
                "establishment": self.establishment,
                "inspector": self.inspector,
                "date": self.date,
                "base_url": self.base_url,
                "agm_type": agm_type,
                "pages_visited": self.config.pages_visited,
                "screenshots_taken": self.config.screenshot_count,
                "inspection_path": str(self.config.inspection_path)
            }

            return stats

        except Exception as e:
            logger.error(f"[ERROR] Inspection failed: {e}", exc_info=True)
            raise

        finally:
            # Cleanup
            if context:
                await context.close()
            if browser:
                await browser.close()

    async def run(self) -> dict:
        """Main entry point for running PACE"""
        start_time = datetime.now()

        try:
            # Initialize output files
            self._initialize_output_files()

            # Run inspection with Playwright
            async with async_playwright() as playwright:
                stats = await self.run_inspection(playwright)

            # Calculate elapsed time
            end_time = datetime.now()
            elapsed_time = end_time - start_time
            stats["elapsed_time"] = str(elapsed_time)

            logger.info(f"\n{'='*60}")
            logger.info("PACE Inspection Complete")
            logger.info(f"{'='*60}")
            logger.info(f"Establishment: {stats['establishment']}")
            logger.info(f"Inspector: {stats['inspector']}")
            logger.info(f"Date: {stats['date']}")
            logger.info(f"Pages visited: {stats['pages_visited']}")
            logger.info(f"Screenshots: {stats['screenshots_taken']}")
            logger.info(f"Elapsed time: {stats['elapsed_time']}")
            logger.info(f"Results: {stats['inspection_path']}")
            logger.info(f"{'='*60}\n")

            return stats

        except KeyboardInterrupt:
            logger.info("\n[INFO] Inspection cancelled by user")
            return {"status": "cancelled"}

        except Exception as e:
            logger.error(f"\n[ERROR] Inspection failed: {e}", exc_info=True)
            return {"status": "failed", "error": str(e)}

        finally:
            # Close PACE.log so the inspection folder isn't held open after the run
            postprocess.sort_inspection_data(self.config.inspection_path / "Images" / "inspection.dat")
            pace_logging.stop_inspection_log()


def parse_arguments():
    """Parse command line arguments"""
    parser = argparse.ArgumentParser(
        description="PACE - Promotion Analysis and Collection Engine",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s https://example-vape-store.com
  %(prog)s https://example.com --inspector "John Doe" --no-headless
  %(prog)s https://example.com --testing --cutoff 50
        """
    )

    parser.add_argument(
        "url",
        help="Base URL of the website to inspect"
    )

    parser.add_argument(
        "-i", "--inspector",
        default="Inspector",
        help="Name of the inspector (default: Inspector)"
    )

    parser.add_argument(
        "--headless",
        action="store_true",
        default=True,
        help="Run browser in headless mode (default: True)"
    )

    parser.add_argument(
        "--no-headless",
        action="store_false",
        dest="headless",
        help="Show browser window during inspection"
    )

    parser.add_argument(
        "-t", "--testing",
        action="store_true",
        help="Enable testing mode with additional debugging statements"
    )

    parser.add_argument(
        "-c", "--cutoff",
        type=int,
        default=50,
        help="Maximum pages to visit (default: 50, set 0 for no cutoff)"
    )

    parser.add_argument(
        "-v", "--verbose",
        action="count",
        default=0,
        help="Increase verbosity (can be repeated: -v, -vv, -vvv)"
    )

    return parser.parse_args()


async def main(url: str | None = None,
               headless: bool | None = None,
               testing: bool | None = None,
               cutoff: int | None = None,
               inspector: str | None = None
               ):
    """Main entry point"""
    os.environ["PW_TEST_SCREENSHOT_NO_FONTS_READY"] = "1"

    args = argparse.Namespace()
    if url is None:
        args = parse_arguments()
    else:
        args.url = url
        args.headless = headless
        args.testing = testing
        args.cutoff = cutoff
        args.inspector = inspector
        args.verbose = 0

    log_level = max(0, 2 - args.verbose)  # -v=1, -vv=0, -vvv=-1

    if not args.url.startswith(("http://", "https://")):
        logger.error(f"[ERROR] Invalid URL: {args.url}")
        logger.error("URL must start with http:// or https://")
        if __name__=="__main__":
            sys.exit(1)
        else:
            return ""

    heuristics.load_heuristics(config.heuristics_wb)

    logger.debug("DEBUG:  %s", args.inspector)
    runner = PACERunner(
        base_url=args.url,
        inspector=args.inspector,
        headless=args.headless,
        testing=args.testing,
        page_cutoff=args.cutoff
    )

    stats = await runner.run()

    if __name__ == "__main__":
        if stats.get("status") == "failed":
            sys.exit(1)
        elif stats.get("status") == "cancelled":
            sys.exit(130)  # Standard exit code for SIGINT
        else:
            sys.exit(0)
    else:
        return stats["inspection_path"]


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("\n[INFO] Interrupted by user")
        sys.exit(130)
    except Exception as e:
        logger.critical(f"\n[FATAL] Unhandled exception: {e}", exc_info=True)
        sys.exit(1)

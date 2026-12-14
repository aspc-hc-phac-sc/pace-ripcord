# dedup.py
import csv
import hashlib
import os
import re
import threading
from typing import Dict, FrozenSet, List, Optional, Tuple

try:
    from . import config
    from . import pace_logging
except:
    import config
    import pace_logging

logger = pace_logging.get_logger(__name__)

# tunables
MIN_SIMILARITY = 0.9
MIN_TOKENS = 30
SHINGLE_SIZE = 3

_EXTRACT_JS = r"""
() => {
  let sku = '';
  for (const s of document.querySelectorAll('script[type="application/ld+json"]')) {
    try {
      const d = JSON.parse(s.textContent);
      const items = Array.isArray(d) ? d : (Array.isArray(d['@graph']) ? d['@graph'] : [d]);
      for (const it of items) {
        const t = it && it['@type'];
        if (t === 'Product' || (Array.isArray(t) && t.includes('Product'))) {
          sku = String(it.sku || it.gtin13 || it.gtin12 || it.gtin || it.mpn || it.productID || '');
          if (sku) break;
        }
      }
    } catch (e) {}
    if (sku) break;
  }
 
  const h1 = (document.querySelector('h1')?.textContent || '').trim();
 
  const root = (document.querySelector('main, [role="main"], #main, #MainContent, #content')
                || document.body).cloneNode(true);
  root.querySelectorAll([
    'script', 'style', 'noscript', 'template', 'svg', 'iframe',
    'nav', 'header', 'footer', 'aside', '[aria-hidden="true"]',
    '[class*="breadcrumb"]', '[id*="breadcrumb"]',
    '[class*="mini-cart"]', '[class*="cart-drawer"]', '[id*="cart-drawer"]',
    '[class*="recently"]', '[class*="related"]', '[class*="recommend"]',
    '[class*="upsell"]', '[class*="cross-sell"]',
    '[class*="newsletter"]', '[class*="cookie"]', '[class*="announcement"]'
  ].join(',')).forEach(el => el.remove());
 
  return { sku, h1, text: root.textContent || '' };
}
"""

_TOKEN_RE = re.compile(r"\w+", re.UNICODE)

# fingerprint webpage
def _tokens(text: str) -> List[str]:
    return _TOKEN_RE.findall(text.lower())

def _h64(s: str) -> int:
    return int.from_bytes(hashlib.blake2b(s.encode("utf-8"), digest_size=8).digest(), "big")

def shingles(tokens: List[str], k: int = SHINGLE_SIZE) -> FrozenSet[int]:
    """ set of hashed k-word shingles. """
    if len(tokens) < k:
        return frozenset({_h64(" ".join(tokens))})
    return frozenset(_h64(" ".join(tokens[i:i + k])) for i in range(len(tokens) - k + 1))

def jaccard(a: FrozenSet[int], b: FrozenSet[int]) -> float:
    if not a and not b:
        return 1.0
    return len(a & b) / len(a | b)

class PageFingerprint:
    __slots__ = ("sku", "h1", "exact", "shingles", "ntokens")

    def __init__(self, sku: str, h1: str, text: str):
        toks = _tokens(text)
        self.sku = sku.strip().lower()
        self.h1 = " ".join(_tokens(h1))
        self.ntokens = len(toks)
        self.exact = hashlib.sha256(" ".join(toks).encode("utf-8")).hexdigest()
        self.shingles = shingles(toks)

async def fingerprint(page) -> Optional[PageFingerprint]:
    try:
        data = await page.evaluate(_EXTRACT_JS)
        return PageFingerprint(data.get("sku", ""), data.get("h1", ""), data.get("text", ""))
    except Exception as e:
       logger.warning(f"[WARN] Could not fingerprint {page.url}: {e}")
       return None

class SeenPages:
    def __init__(self):
        self._lock = threading.Lock()
        self.reset()

    def reset(self) -> None:
        self._by_sku: Dict[Tuple[str, str], str] = {}
        self._by_exact: Dict[str, str] = {}
        self._by_h1: Dict[str, List[Tuple[FrozenSet[int], str]]] = {}

    def claim(self, fp: PageFingerprint, url: str) -> Optional[str]:
        """Automatically check and register new page. If already seen, returns the URL that it matched"""
        if fp.ntokens < MIN_TOKENS:
            return None # not enough page content to accurately determine duplication

        if fp.sku and (fp.sku, fp.h1) in self._by_sku:
            return self._by_sku[(fp.sku, fp.h1)]

        if fp.exact in self._by_exact:
            return self._by_exact[fp.exact]

        for sh, first_url in self._by_h1.get(fp.h1, []):
            if jaccard(sh, fp.shingles) >= MIN_SIMILARITY:
                return first_url

        if fp.sku:
            self._by_sku[(fp.sku, fp.h1)] = url
        self._by_exact[fp.exact] = url
        self._by_h1.setdefault(fp.h1, []).append((fp.shingles, url))
        return None

seen = SeenPages()

def reset() -> None:
    seen.reset()

def _log_duplicate(url: str, original_url: str) -> None:
    try:
        path = os.path.join(config.inspection_path, "Duplicate Pages.csv")
        with open(path, "a", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow([url, original_url])
    except Exception:
        logger.warning(f"[WARN] Unable to log duplicate pages for {url} and {original_url}")
        pass


async def is_duplicate(page) -> bool:
    fp = await fingerprint(page)
    if fp is None:
        return False

    original = seen.claim(fp, page.url)
    if original:
        logger.info(f"[INFO] Skipping {page.url} duplicate webpage {original}")
        _log_duplicate(page.url, original)
        return True
    return False

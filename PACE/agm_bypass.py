# agm_bypass.py 
import re
import time
from datetime import date
from typing import Optional
from playwright.async_api import Page, Frame, Locator

try:
    from . import config
    from . import pace_logging
    from . import heuristics
except ImportError:
    import config
    import pace_logging
    import heuristics


logger = pace_logging.get_logger(__name__)


AGM_WAIT_MS = 7500        # how long to look for a agm on the first page
CLICK_TIMEOUT_MS = 3000   # Playwright's default is 30 s
CLEAR_TIMEOUT_MS = 3000   # how long a submitted agm gets to disappear
MAX_STEPS = 10            # fill / submit rounds per agm (agms can have several stages)
BIRTH_YEAR = date.today().year - 35

AGE_RE = (r"\b(18|19|21)\s*\+|\b(18|19|21)\s*(years|ans)\b|(over|at least|plus de|au moins)\s+(18|19|21)\b|"
          r"\b(18|19|21)\s+(or|ou|and|&)\s+(older|over|plus|up)\b|age\s+of\s+(18|19|21)\b|"
          r"legal\s+(\w+\s+)?age|\bof\s+(legal\s+)?age\b|"
          r"(verify|validate|confirm)\s+(your\s+)?age|age\s+verification|date\s+of\s+birth|birth\s?date|"
          r"how\s+old|adults?\s+only|you\s+must\s+be|date\s+de\s+naissance|\bâge\b|majeur|réservé\s+aux\s+adultes")
ACCEPT_RE = (r"\byes\b|\boui\b|i\s*a?'?m\s+(over\s+)?\d|(over|older\s+than)\s+(the\s+age\s+of\s+)?(18|19|21)|legal\s+age|"
             r"(18|19|21)\s*\+|or\s+older|ou\s+plus|\benter\b|\bentrer\b|"
             r"verify|vérifier|validate|valider|confirm|i\s+agree|j'accepte|continue|continuer|accéder|"
             r"je\s+suis\s+majeur|submit|soumettre"
)
REJECT_RE = (r"^(en|fr|eng|fra)$|\b(no|non|not|pas|exit|leave|quit|quitter|sortir|under|younger|minor|mineur|"
             r"cancel|annuler|back|retour|english|fran[cç]ais|anglais)\b")
CHECKBOX_RE = re.compile(r"\b(18|19|21)\b|\bage\b|âge|confirm|certif|agree|accept|majeur|legal", re.I)
CHECKBOX_SKIP_RE = re.compile(r"newsletter|subscri|e-?mail|english|fran[cç]ais|language|langue", re.I)

# Marks the agm (the smallest container around the agm's controls that mentions age)
# with data-pace-agm. Only the agm is ever touched, so pages without one are left alone.
_FIND_AGM_JS = """([ageRe, acceptRe, rejectRe, provinces]) => {
    document.querySelectorAll('[data-pace-agm]').forEach(e => e.removeAttribute('data-pace-agm'));
    if (!document.body) return false;
    const age = new RegExp(ageRe, 'i'), accept = new RegExp(acceptRe, 'i'), reject = new RegExp(rejectRe, 'i');
    const CONTROLS = 'button, a[href], input:not([type=hidden]), select, [role=button]';
    const label = el => (el.innerText || el.value || '').trim().toLowerCase();
    const options = el => [...el.options].map(o => o.text.trim().toLowerCase());
    const isAGMControl = el => {
        if (el.tagName === 'SELECT')   // province or year dropdown
            return options(el).filter(o => provinces.includes(o)).length >= 3 ||
                   options(el).filter(o => /^(19|20)\\d\\d$/.test(o)).length >= 5;
        if (el.tagName === 'INPUT' && !/submit|button|image/.test(el.type))
             return el.type === 'date' || /(^|[^a-z])(dd|mm|yy|jj|aa)|day|month|year|jour|mois|ann[ée]e|birth|naissance/i
                   .test([el.placeholder, el.name, el.id].join(' ')) ||
                   (/^(tel|text)$/.test(el.type) && (el.maxLength === 2 || el.maxLength === 4));   // unlabelled MM / DD / YYYY box
        return accept.test(label(el)) && !reject.test(label(el));
    };
    const looseAGM = control => { // AGM not stored in a container
        const fixed = [...document.body.querySelectorAll('*')].filter(e => getComputedStyle(e).position === 'fixed' && e.checkVisibility());
        const inside = (e, x, y) => { const r = e.getBoundingClientRect(); return x >= r.left && x <= r.right && y >= r.top && y <= r.bottom; };
        const middle = e => { const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; };
        const size = e => e.getBoundingClientRect().width * e.getBoundingClientRect().height;
        const panel = fixed.filter(e => e !== control && inside(e, ...middle(control)) && age.test(e.innerText))
                           .sort((a, b) => size(a) - size(b))[0];
        return panel ? fixed.filter(e => inside(panel, ...middle(e))) : [];
    };
    const center = document.elementFromPoint(innerWidth / 2, innerHeight / 2);
    let best = null;
    for (const control of document.body.querySelectorAll(CONTROLS)) {
        if (!control.checkVisibility() || !isAGMControl(control)) continue;
        let agm = null;    // largest ancestor that still holds only a handful of controls
        for (let a = control.parentElement; a && a !== document.body && a.querySelectorAll(CONTROLS).length <= 14; a = a.parentElement) 
            agm = a;
        if (!agm && getComputedStyle(control).position === 'fixed') {
            const parts = looseAGM(control);
            if (parts.length) {
                parts.forEach(e => e.setAttribute('data-pace-agm', '1'));
                return true;
            }
        }
        if (!agm || agm.closest('footer, nav') || agm.querySelector('input[type=email]')) continue;
        if (!age.test(agm.innerText) && !agm.closest('[class*=age-gate i], [id*=age-gate i], [class*=agegate i], ' +
                                                       '[id*=agegate i], [class*=age-verif i], [id*=age-verif i]')) continue;
        const r = agm.getBoundingClientRect(), onTop = agm.contains(center);
        if (!onTop && (r.top > innerHeight || r.bottom < 0)) continue;
        if (!best || onTop > best.onTop) best = {agm, onTop};
    }
    if (best) best.agm.setAttribute('data-pace-agm', '1');
    return !!best;
}"""


def _heuristic(key: str) -> set[str]:
    return {str(v).strip().lower() for v in heuristics.get(key)}


def _accept_re() -> str:
    """Known submit labels from the workbook, matched exactly, plus accept wording."""
    return "^(" + "|".join(map(re.escape, _heuristic("SUBMIT_VALUES"))) + ")$|" + ACCEPT_RE


async def find_agm(page: Page) -> Optional[Frame]:
    """Return the frame holding an age agm(marked with data-pace-agm), or None."""
    args = [AGE_RE, _accept_re(), REJECT_RE, sorted(_heuristic("PROVINCES"))]
    for frame in page.frames:
        try:
            if await frame.evaluate(_FIND_AGM_JS, args):
                return frame
        except Exception as e:
            logger.info(f"[INFO] AGM check skipped frame {frame.url[:80]}: {e}")
            continue    # frame detached or navigating
    return None


def is_province_dropdown(options: list[str]) -> Optional[str]:
    provinces = _heuristic("PROVINCES")
    matches = [o for o in options if o.lower() in provinces]
    return matches[0] if len(matches) >= 3 else None


def is_year_dropdown(options: list[str]) -> Optional[str]:
    """Pick the adult year closest to BIRTH_YEAR (never an under-age year)."""
    years = [o for o in options if re.fullmatch(r"(19|20)\d\d", o) and int(o) <= date.today().year - 21]
    return min(years, key=lambda y: abs(int(y) - BIRTH_YEAR)) if years else None


def is_month_dropdown(options: list[str]) -> Optional[str]:
    months = _heuristic("MONTHS")
    return next((o for o in options if o.lower() in months), None) if len(options) <= 20 else None


def is_day_dropdown(options: list[str]) -> Optional[str]:
    days = _heuristic("DAYS")
    return next((o for o in options if o.lower() in days), None) if len(options) >= 28 else None


def is_dob_input(input_type: str, hint: str, max_length: int) -> Optional[str]:
    """Return the value to type into a date-of-birth field, or None if it isn't one."""
    year = str(BIRTH_YEAR)
    if input_type == "date":
        return f"{year}-01-01"
    mask = re.search(r"(dd|jj|mm|yyyy|aaaa)([/.\- ])(dd|jj|mm)\2(dd|jj|mm|yyyy|aaaa)", hint)   # e.g. mm/dd/yyyy
    if mask:
        parts = {"dd": "01", "jj": "01", "mm": "01", "yyyy": year, "aaaa": year}
        return mask.group(2).join(parts[g] for g in mask.group(1, 3, 4))
    words = set(re.findall(r"[a-zà-ÿ]+", hint))
    if words & _heuristic("YEAR_PLACEHOLDERS") or "year" in hint:
        return year[2:] if max_length == 2 else year
    if words & (_heuristic("MONTH_PLACEHOLDERS") | _heuristic("DAY_PLACEHOLDERS")) or "month" in hint:
        return "01"
    if re.search(r"birth|naissance|\bdob\b", hint):       # single unlabelled date-of-birth field
        return f"01/01/{year}"
    if input_type in ("tel", "text") and max_length in (2, 4): # unlabelled MM/DD/YYYY fields
        return year if max_length == 4 else "01"
    return None


def is_submit_button(text: str, button_type: str, offsite: bool) -> int:
    """Rank a agm button: 3 = workbook submit label, 2 = accept wording, 1 = plain submit, 0 = never click."""
    text = text.strip().lower()
    if (not text and button_type != "submit") or len(text) > 60 or offsite or re.search(REJECT_RE, text):
        return 0
    if text.rstrip("!.") in _heuristic("SUBMIT_VALUES"):
        return 3
    if re.search(ACCEPT_RE, text):
        return 2
    return 1 if button_type == "submit" else 0

def _in_agm(frame: Frame, css: str) -> Locator:
    """Elements matching css inside the marked agm, or marked themselves (a loose agm marks each of its parts)."""
    return frame.locator(f":is({css})[data-pace-agm], [data-pace-agm] :is({css})")

async def _agm_gone(frame: Frame) -> bool:
    try:
        await frame.locator("[data-pace-agm]").first.wait_for(state="hidden", timeout=CLEAR_TIMEOUT_MS)
        return True
    except Exception:
        return frame.is_detached()

async def _fill_agm(frame: Frame, state: dict) -> bool: #(agm: Locator, state: dict) -> bool:
    """Fill the agm's dropdowns, date-of-birth fields and confirmation checkbox. True if anything changed."""
    changed = False

    for select in await _in_agm(frame, "select").all(): #agm.locator("select").all():
        if not await select.is_visible():
            continue
        options, current = await select.evaluate(
            "s => [[...s.options].map(o => o.text.trim()), s.selectedIndex < 0 ? '' : s.options[s.selectedIndex].text.trim()]")
        province = is_province_dropdown(options)
        if province:
            # Only once: some agms (180smoke) redraw the province dropdown when the next stage appears
            if state["province_done"]:
                continue
            choice, state["province_done"] = province, True
        else:
            choice = is_year_dropdown(options) or is_month_dropdown(options) or is_day_dropdown(options)
            if not choice:
                continue
            state["dob"] = True
        if choice != current:
            await select.select_option(index=options.index(choice), timeout=CLICK_TIMEOUT_MS)
            changed = True
            logger.info(f"[INFO] AGM selected: {choice}")

    for field in await _in_agm(frame, "input").all(): #agm.locator("input").all():
        if not await field.is_visible() or await field.input_value():
            continue
        input_type, hint, max_length = await field.evaluate(
            "e => [e.type, [e.placeholder, e.name, e.id, e.getAttribute('aria-label')].join(' ').toLowerCase(), e.maxLength]")
        value = is_dob_input(input_type, hint, max_length)
        if not value:
            continue
        if input_type == "date":
            await field.fill(value, timeout=CLICK_TIMEOUT_MS)
        else:
            await field.click(timeout=CLICK_TIMEOUT_MS)
            await field.type(value, delay=60)
        changed = state["dob"] = True
        logger.info(f"[INFO] AGM filled date of birth field: {value}")

    for checkbox in await _in_agm(frame, "input[type=checkbox]").all(): #agm.locator("input[type=checkbox]").all():
        label = await checkbox.evaluate("c => (c.labels[0] || c.closest('label') || c.parentElement).innerText")
        if await checkbox.is_checked() or not CHECKBOX_RE.search(label) or CHECKBOX_SKIP_RE.search(label):
            continue
        await checkbox.evaluate("c => (c.labels[0] || c).click()")   # works for styled checkboxes too
        changed = True

    return changed


async def _submit(frame: Frame, tried: set[str], state: dict) -> bool:#(frame: Frame, agm: Locator, tried: set[str]) -> bool:
    """Click the best button not tried yet. True if the agm went away."""
    candidates = []
    buttons = _in_agm(frame, "button, a, input[type=submit], input[type=button], [role=button], [onclick], [class*=btn i], div, span")
    for i, button in enumerate(await buttons.all()):
        if not await button.is_visible():
            continue
        # plain div/span only count if styled as clickable (script-bound buttons have no onclick attribute)
        text, button_type, offsite, clickable = await button.evaluate(
            "b => [(b.innerText || b.value || '').trim(), (b.getAttribute('type') || '').toLowerCase(), "
            "!!b.href && new URL(b.href).host !== location.host, "
            "!/^(DIV|SPAN)$/.test(b.tagName) || b.hasAttribute('onclick') || getComputedStyle(b).cursor === 'pointer']")
        rank = is_submit_button(text, button_type, offsite) if clickable else 0
        if rank and text not in tried:
            candidates.append((-rank, i, text, button))

    if not candidates:
        if state["dob"] and not state["pressed_enter"]:   # some date-of-birth agms have no button and submit on Enter
            state["pressed_enter"] = True
            await frame.page.keyboard.press("Enter")
            return await _agm_gone(frame)
        return False

    _, _, text, button = min(candidates, key=lambda c: c[:2])
    tried.add(text)
    logger.info(f"[INFO] AGM clicking: {text or '(submit)'}")
    try:
        await button.click(timeout=CLICK_TIMEOUT_MS)
    except Exception:
        try:
            await button.evaluate("b => b.click()")     # covered by an invisible layer
        except Exception:
            pass                                         # the click navigated away

    return await _agm_gone(frame)


async def _solve_agm(page: Page, frame: Frame) -> str:
    """Fill in and submit the marked agm, stage by stage. Returns 'declAGM', 'vvaAGM' or 'failedAGM'."""
    state = {"province_done": False, "dob": False, "pressed_enter": False}
    tried: set[str] = set()
    for _ in range(MAX_STEPS):
        if await _fill_agm(frame, state):
            tried.clear()
            await page.wait_for_timeout(500)    # let the agm react (e.g. province -> DOB fields appear)
        elif await _submit(frame, tried, state):
            tried.clear()
            await page.wait_for_timeout(800)    # a second stage may follow
        else:
            await page.wait_for_timeout(500)    # next stage still loading, or try the next button

        frame = await find_agm(page)
        if not frame:
            return "vvaAGM" if state["dob"] else "declAGM"

    logger.warning(f"[WARN] Could not get past the age agm on {page.url} - manual intervention may be required")
    return "failedAGM"


async def agm_bypass(page: Page) -> str:
    """
    Wait for an age agm on the landing page and bypass it.
    Returns 'noAGM', 'declAGM' (click-through), 'vvaAGM' (date of birth) or 'failedAGM'.
    """
    logger.info("[INFO] Waiting for potential AGM overlay...")
    deadline = time.monotonic() + AGM_WAIT_MS / 1000
    frame = await find_agm(page)
    while not frame and time.monotonic() < deadline:
        await page.wait_for_timeout(500)
        frame = await find_agm(page)

    agm_screenshot = config._default_config.inspection_path / "Images" / "img0 - agm.png"
    await page.screenshot(path=str(agm_screenshot), full_page=True)
    print(f"[INFO] AGM screenshot saved: {agm_screenshot.name}")

    agm_type = await _solve_agm(page, frame) if frame else "noAGM"
    logger.info(f"[INFO] AGM bypass complete. Type: {agm_type}")
    return agm_type


async def recheck_agm(page: Page) -> bool:
    """
    Quick agm check for each crawled page. A site can have more than one agm
    (180smoke: www. and qc. keep separate cookies).
    Returns True if a agm was found and handled.
    """
    frame = await find_agm(page)
    if not frame:
        try:
            await page.wait_for_load_state("load", timeout=3000)   # agm may be drawn by a script
        except Exception:
            pass
        frame = await find_agm(page)
    if not frame:
        return False

    agm_type = await _solve_agm(page, frame)
    logger.info(f"[INFO] Another age agm on {page.url} - {agm_type}")
    return agm_type != "failedAGM" 

"""Take one job from its page to a finished application."""
import re, time
from . import config, forms
from playwright.sync_api import Error as BrowserError

THANKS = r"application (has been |was |is )?(successfully )?(submitted|received|sent)|thank(s| you) for (applying|your (application|interest))|successfully applied|you('ve| have) applied|(vielen dank|danke) für (deine|ihre) bewerbung|bewerbung.{0,30}(eingegangen|erhalten|gesendet|übermittelt)"
ALREADY = r"already applied|you('ve| have) (already )?applied|applied \d+ \w+ ago"
SUBMIT = re.compile(r"^\s*(submit( your)?( my)?( application)?|send application|bewerbung (ab)?(senden|schicken))\s*$", re.I)
NEXT = re.compile(r"^\s*(next|continue|review|review your application|save and continue|continue to next step|weiter|fortfahren)\s*$", re.I)
START = re.compile(r"easy apply|apply now|^\s*apply( for this job| to this job| on company (site|website))?\s*$|i'm interested|(jetzt|hier|online) bewerben|^\s*bewerben\s*$", re.I)

def body(page):
    try: return page.inner_text("body", timeout=5000)
    except BrowserError: return ""

def obstacle(page):
    """Things only a person should do."""
    for f in page.query_selector_all('iframe[src*="bframe"],iframe[src*="hcaptcha"][src*="challenge"],iframe[src*="challenges.cloudflare"]'):
        b = f.bounding_box()
        if f.is_visible() and b and b["width"] > 150 and b["height"] > 150 and b["y"] >= 0: return "the site wants a human check (CAPTCHA)"
    if re.search(r"verify (that )?you are (a )?human|checking your browser|security check", body(page)[:3000], re.I): return "the site wants a human check (CAPTCHA)"
    if "accounts.google.com" in page.url or page.locator("input[type=password]:visible").count(): return "the site needs you to sign in or create an account"
    return None

def root_of(page):
    d = page.locator("dialog[open]:visible,[role=dialog]:visible")
    for i in range(d.count()):
        if d.nth(i).locator("input,select,textarea,button").count() > 1 and not re.search("cookie", d.nth(i).inner_text()[:200], re.I): return d.nth(i)
    fs = page.locator("form:visible"); best, most = page.locator("body"), 1
    for i in range(fs.count()):
        n = fs.nth(i).locator("input:not([type=hidden]),select,textarea").count()
        if n > most: best, most = fs.nth(i), n
    return best

def button(root, rx):
    b = root.get_by_role("button", name=rx)
    return next((b.nth(i) for i in range(b.count()) if b.nth(i).is_visible() and b.nth(i).is_enabled()), None)

def open_form(page, url):
    """Load the posting and press Apply if the form is not already there. Returns the page holding the form."""
    page.goto(url, wait_until="domcontentloaded", timeout=45000); page.wait_for_timeout(2500)
    if re.search(ALREADY, body(page)[:4000], re.I): return page, "already applied"
    if button(root_of(page), SUBMIT): return page, None
    for role in ("button", "link"):
        b = page.get_by_role(role, name=START)
        for i in range(b.count()):
            if not b.nth(i).is_visible(): continue
            before = len(page.context.pages); b.nth(i).click(); page.wait_for_timeout(3000)
            if len(page.context.pages) > before:
                page = page.context.pages[-1]; page.wait_for_load_state("domcontentloaded"); page.wait_for_timeout(2000)
            return page, None
    return page, None

def walk(page, j, p, saved, docs, store):
    """Fill each step until the final button shows. Never presses it. Returns (page, answers, problem, questions)."""
    used, last = {}, None
    page, note = open_form(page, j["apply_url"])
    if note: return page, used, note, []
    for _ in range(12):
        why = obstacle(page)
        if why: return page, used, why, []
        root = root_of(page)
        got, missing = forms.fill(page, root, j, p, saved, docs, store)
        used.update(got)
        if missing: return page, used, "questions to answer", missing
        root = root_of(page)
        if button(root, SUBMIT): return page, used, None, []
        nxt = button(root, NEXT)
        if not nxt: return page, used, "could not find the application form" if not used else "could not find the next button", []
        state = root.inner_text()
        if state == last: return page, used, "the form did not accept an answer", []
        last = state; nxt.click(); page.wait_for_timeout(1500)
    return page, used, "the form has too many steps", []

def thanks(page): return len(re.findall(THANKS, body(page), re.I))

def confirmed(page, before):
    """before = thanks(page) at the time of sending: postings themselves may say 'thank you for your interest'."""
    try:
        n = thanks(page)
        return n > before or (n > 0 or bool(re.search(r"/(thanks|thank-you|confirmation|submitted)\b", page.url))) and not button(root_of(page), SUBMIT)
    except BrowserError: return False

def submit(page, j, store):
    """Press the final button once and wait for the site's own confirmation."""
    b, before = button(root_of(page), SUBMIT), thanks(page)
    store.set(j["id"], status="submitting", applied_at=time.time())  # written first: a crash can never cause a second send
    b.click()
    for _ in range(25):
        page.wait_for_timeout(1000)
        if confirmed(page, before): return "applied", ""
        why = obstacle(page)
        if why: return "needs_you", why
    if button(root_of(page), SUBMIT) and page.locator('[aria-invalid=true]:visible,[role=alert]:visible').count(): return "needs_you", "the form showed an error"
    return "unconfirmed", "sent, but the site showed no confirmation"

BANNER = """(t)=>{document.getElementById('jobpilot')?.remove();const d=document.createElement('div');d.id='jobpilot';d.textContent=t;
d.style.cssText='position:fixed;z-index:2147483647;left:50%;bottom:16px;transform:translateX(-50%);background:#123;color:#fff;font:15px sans-serif;padding:10px 18px;border-radius:8px;pointer-events:none';(document.querySelector('dialog[open]')||document.body).append(d)}"""

def highlight(page, text):
    b = button(root_of(page), SUBMIT)
    if b: b.scroll_into_view_if_needed(); b.evaluate("e=>{e.style.outline='4px solid #f90';e.style.outlineOffset='3px'}")
    page.evaluate(BANNER, text)

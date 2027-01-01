"""Take one job from its page to a finished application."""
import re, time
from . import config, forms
from playwright.sync_api import Error as BrowserError

THANKS = r"application (has been |was |is )?(successfully )?(submitted|received|sent)|thank(s| you) for (applying|your (application|interest))|successfully applied|you('ve| have) applied|(vielen dank|danke) für (deine|ihre) bewerbung|bewerbung.{0,30}(eingegangen|erhalten|gesendet|übermittelt)"
ALREADY = r"already applied|you('ve| have) (already )?applied|applied \d+ \w+ ago"
SUBMIT = re.compile(r"^\s*(submit( your)?( my)?( application)?|send application|bewerbung (ab)?(senden|schicken))\s*$", re.I)
NEXT = re.compile(r"^\s*(next|continue|review|review your application|save and continue|continue to next step|weiter|fortfahren)\s*$", re.I)
START = re.compile(r"easy apply|^\s*(continue|resume|finish)( your| my)? application\s*$|apply now|^\s*apply( for this job| to this job| on company (site|website))?\s*$|i'm interested|(jetzt|hier|online) bewerben|^\s*bewerben\s*$", re.I)

def body(page):
    try: return page.inner_text("body", timeout=5000)
    except BrowserError: return ""

def captcha(page):
    for f in page.query_selector_all('iframe[src*="bframe"],iframe[src*="hcaptcha"][src*="challenge"],iframe[src*="challenges.cloudflare"]'):
        b = f.bounding_box()
        if f.is_visible() and b and b["width"] > 150 and b["height"] > 150 and b["y"] >= 0: return "the site wants a human check (CAPTCHA)"
    if re.search(r"verify (that )?you are (a )?human|checking your browser|security check", body(page)[:3000], re.I): return "the site wants a human check (CAPTCHA)"
    return None

ACCOUNT = "the site needs you to sign in or create an account"
def obstacle(page):
    """Things that stop a form from being filled in."""
    if captcha(page): return captcha(page)
    if "accounts.google.com" in page.url or page.locator("input[type=password]:visible").count(): return ACCOUNT
    return None

def root_of(page):
    d = page.locator("dialog[open]:visible,[role=dialog]:visible")
    for i in range(d.count()):
        x = d.nth(i); chat = x.locator("input:visible,select:visible,textarea:visible").count() < 2 and not button(x, NEXT) and not button(x, SUBMIT)
        if x.locator("input,select,textarea,button").count() > 1 and not chat and not re.search("cookie", d.nth(i).inner_text()[:200], re.I): return d.nth(i)
    fs = page.locator("form:visible"); best, most = page.locator("body"), 1
    for i in range(fs.count()):
        n = fs.nth(i).locator("input:not([type=hidden]),select,textarea").count()
        if n > most: best, most = fs.nth(i), n
    return best

def button(root, rx):
    b = root.get_by_role("button", name=rx)
    found = [b.nth(i) for i in range(b.count()) if b.nth(i).is_visible() and b.nth(i).is_enabled()]
    # Real buttons first: progress bars also draw their step names as "buttons".
    return next((x for x in found if x.evaluate("e => /^(BUTTON|INPUT)$/.test(e.tagName)")), found[0] if found else None)

DECLINE = re.compile(r"^\s*(?:click to )?(reject( all)?( cookies)?|decline( all)?( cookies)?|refuse( all)?|(only|use|accept)? ?(strictly )?necessary( cookies)?( only)?|alle ablehnen|ablehnen|nur notwendige.*)\s*$", re.I)
MANUAL = re.compile(r"^\s*(apply manually|manually apply|manuell bewerben)\s*$", re.I)

def press(b):
    """A chat window or banner may lie over the Apply button."""
    try: b.click(timeout=5000)
    except Exception as e:
        if "Timeout" not in str(e): raise
        b.evaluate("e => e.click()")

def has_form(page):
    r = root_of(page)
    if button(r, SUBMIT) or page.locator("dialog[open]:visible").count(): return True
    if button(page.locator("body"), START): return False
    labels = " | ".join(f["label"] for f in r.evaluate(forms.SCAN))
    if re.search(r"first name|last name|full name|vorname|resume|lebenslauf", labels, re.I): return True
    # An email box alone, next to an Apply link or without a Next button, is a job-alert or newsletter sign-up, not the application.
    apply_link = page.get_by_role("link", name=START)
    return bool(re.search("e-?mail", labels, re.I) and button(r, NEXT)) and not any(apply_link.nth(i).is_visible() for i in range(apply_link.count()))

def open_form(page, url):
    """Load the posting and press Apply, on through the employer's own job page, until a form or sign-in appears."""
    page.goto(url, wait_until="domcontentloaded", timeout=45000); page.wait_for_timeout(2500); tried, waits = set(), 0
    for hop in range(9):
        if re.search(ALREADY, body(page)[:4000], re.I): return page, "already applied"
        no = button(page.locator("body"), DECLINE)
        if no and re.search("cookie", body(page), re.I): no.click(); page.wait_for_timeout(600)
        if obstacle(page) or has_form(page): return page, None
        pick = None
        for rx in (MANUAL, START):
            for role in ("button", "link"):
                b = page.get_by_role(role, name=rx)
                for i in range(min(b.count(), 12)):
                    x = b.nth(i); mark = (page.url.split("#")[0], rx.pattern, role, i)
                    if not pick and mark not in tried and x.is_visible() and x.is_enabled(): pick = x; tried.add(mark)
            if pick: break
        if not pick:
            if waits == 4: return page, None
            waits += 1; page.wait_for_timeout(3000); continue  # still loading
        before = len(page.context.pages); press(pick); page.wait_for_timeout(3500)
        if len(page.context.pages) > before:
            page = page.context.pages[-1]; page.wait_for_load_state("domcontentloaded"); page.wait_for_timeout(2500)
    return page, None

STEP = "[data-automation-id=progressBarActiveStep]"  # Workday: the title of a step shows seconds before its questions
CONTENT = "[data-automation-id^=formField], [data-automation-id=file-upload-drop-zone], [data-automation-id=pageFooterNextButton]:text-is('Submit')"
CODE = r"verification code|one.?time (code|password|passcode)|\botp\b|security code"
def settle(page):
    """Wait until a step has finished drawing, so none of it is skipped."""
    steady = 3
    if page.locator(STEP).count():
        steady = 9; page.wait_for_timeout(1200)  # the step before it stays on the page for a moment
        try: page.locator(CONTENT).first.wait_for(state="attached", timeout=15000)
        except BrowserError: pass
    last, same = None, 0
    for _ in range(40):
        try: now = page.evaluate("() => [document.body.innerText.length, document.querySelectorAll('input,select,textarea,button').length].join()")
        except BrowserError: now = None
        same = same + 1 if now and now == last else 0; last = now
        if same >= steady: return
        page.wait_for_timeout(200)

def walk(page, j, p, saved, docs, store):
    """Fill each step until the final button shows. Never presses it. Returns (page, answers, problem, questions)."""
    used, last = {}, None
    page, note = open_form(page, j["apply_url"])
    if note: return page, used, note, []
    entered = sent_cv = again = False
    for _ in range(15):
        no = button(page.locator("body"), DECLINE)  # a cookie notice may arrive late and cover the buttons
        if no and re.search("cookie", body(page), re.I):
            try: no.click(timeout=4000); page.wait_for_timeout(600)
            except BrowserError: pass
        why = obstacle(page)
        if why == ACCOUNT and entered: why = f"signed up, but still not signed in. Open any email from {j['company']} and confirm your address"
        elif why == ACCOUNT and not entered:
            from . import accounts
            entered = True; why = accounts.enter(page, j, p, store)
            if not why:
                page.wait_for_timeout(2000)
                if not has_form(page): page, note = open_form(page, page.url)
                continue
        if why: return page, used, why, []
        if not sent_cv and docs["resume"]:  # some sites keep "Upload CV" outside the form and fill fields from it
            for f in page.locator("input[type=file]").all():
                near = f.evaluate("e => (e.parentElement.innerText || '').trim()")
                if re.fullmatch(r"(upload|attach|add|select)( your)? (cv|resume|résumé)|lebenslauf hochladen", near, re.I) and not f.evaluate("e => e.files.length"):
                    f.set_input_files(docs["resume"]); used[near] = docs["resume"]; page.wait_for_timeout(7000); break
            sent_cv = True
        settle(page); root = root_of(page)
        got, missing = forms.fill(page, root, j, p, saved, docs, store)
        used.update(got)
        if any(re.search(CODE, m, re.I) for m in missing):  # a one-time code is the person's own to enter
            for m in missing: store.answered(m)
            return page, used, "the site emailed you a one-time code, which only you should enter", []
        if missing: return page, used, "questions to answer", missing
        for _ in range(20):  # the page may be busy reading the resume
            root = root_of(page)
            if button(root, SUBMIT) or button(root, NEXT): break
            page.wait_for_timeout(1000)
        if button(root, SUBMIT):
            mine = docs["resume"] and docs["resume"] != p.get("resume_file")  # made for this job: never send without it
            return page, used, "the resume made for this job could not be attached" if mine and docs["resume"] not in used.values() else None, []
        nxt = button(root, NEXT)
        if not nxt and not used and "naukri.com" in page.url and page.get_by_role("link", name=re.compile(r"^\s*login\s*$", re.I)).count(): return page, used, "sign in to Naukri first. Run: jobpilot login", []
        if not nxt: return page, used, "could not find the application form" if not used else "could not find the next button", []
        state = root.inner_text()
        if state == last and again: return page, used, "the form did not accept an answer", []
        again = state == last  # some pages ignore the first click
        last = state; nxt.click(); page.wait_for_timeout(1500)
        for _ in range(10):  # a slow site may still be saving this step
            try:
                if root_of(page).inner_text(timeout=3000) != state: break
            except Exception: pass
            page.wait_for_timeout(1000)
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
    b, before = button(root_of(page), SUBMIT), thanks(page); codes = lambda: len(re.findall(r"(security|verification|confirmation) code", body(page), re.I)); had = codes()
    store.set(j["id"], status="submitting", applied_at=time.time())  # written first: a crash can never cause a second send
    b.click()
    for _ in range(25):
        page.wait_for_timeout(1000)
        if confirmed(page, before): return "applied", ""
        why = obstacle(page)
        if why: return "needs_you", why
        if codes() > had: return "needs_you", "not sent: the site emailed you a code, which only you should enter"
    if button(root_of(page), SUBMIT) and page.locator('[aria-invalid=true]:visible,[role=alert]:visible').count(): return "needs_you", "the form showed an error"
    return "unconfirmed", "sent, but the site showed no confirmation"

BANNER = """(t)=>{document.getElementById('jobpilot')?.remove();const d=document.createElement('div');d.id='jobpilot';d.textContent=t;
d.style.cssText='position:fixed;z-index:2147483647;left:50%;bottom:16px;transform:translateX(-50%);background:#123;color:#fff;font:15px sans-serif;padding:10px 18px;border-radius:8px;pointer-events:none';(document.querySelector('dialog[open]')||document.body).append(d)}"""

def highlight(page, text):
    b = button(root_of(page), SUBMIT)
    if b: b.scroll_into_view_if_needed(); b.evaluate("e=>{e.style.outline='4px solid #f90';e.style.outlineOffset='3px'}")
    page.evaluate(BANNER, text)

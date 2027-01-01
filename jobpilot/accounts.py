"""Sign in to an employer's career site, making the account first if there is none. Passwords come from the user's vault."""
import re
from urllib.parse import urlsplit
from . import apply, forms, vault

CREATE = re.compile(r"^\s*(create( an| new| your)? account|sign ?up|register( now)?|new user.*|konto erstellen|registrieren)\s*$", re.I)
SIGN_IN = re.compile(r"^\s*(sign ?in|log ?in|already have an account.*|anmelden|einloggen)\s*$", re.I)
VERIFY = r"verify your (e-?mail|account)|verification (e-?mail|link|code)|check your (e-?mail|inbox)|confirm your e-?mail address|one[- ]time (code|password)"
# Accounts that reach far beyond one job application are never made or entered here.
GENERAL = ("google.com", "linkedin.com", "microsoftonline.com", "live.com", "apple.com", "facebook.com", "github.com", "indeed.com", "naukri.com", "xing.com")

def control(page, rx):
    for role in ("button", "link", "tab"):
        b = page.get_by_role(role, name=rx)
        for i in range(b.count()):
            if b.nth(i).is_visible() and b.nth(i).is_enabled(): return b.nth(i)
    return None

def passwords(page): return page.locator("input[type=password]:visible")
def own_form(page):
    f = page.locator("form:visible", has=page.locator("input[type=password]")); return f.first if f.count() else page.locator("body")

def type_login(page, email, password):
    root = own_form(page)
    for f in root.evaluate(forms.SCAN):
        if f["kind"] == "text" and re.search(r"e-?mail|user ?name|login", f["label"] + f["name"], re.I): page.locator(f'[data-jp="{f["id"]}"]').fill(email)
    for i in range(passwords(page).count()): passwords(page).nth(i).fill(password)
    return root

def press(page, root, rx):
    b = apply.button(root, rx) or control(page, rx)
    if not b: return False
    b.click(); page.wait_for_timeout(5000); return True

def enter(page, j, p, store):
    """Returns None once signed in, otherwise the reason it needs the person."""
    host = urlsplit(page.url).hostname or ""
    if any(host == g or host.endswith("." + g) for g in GENERAL): return f"{host} wants your own personal sign-in"
    if p.get("make_accounts", "").lower() != "yes": return "the site needs you to sign in or create an account"
    try: password = vault.find(host, p["email"]); return sign_in(page, p, password, host) if password else sign_up(page, j, p, store, host)
    except vault.Locked as e: return str(e)

def sign_up(page, j, p, store, host):
    if p.get("accept_terms", "").lower() != "yes": return "the site needs an account, and setup does not allow accepting its terms"
    if passwords(page).count() < 2 and not apply.button(own_form(page), CREATE):
        b = control(page, CREATE)
        if not b: return "could not find where to create an account"
        b.click(); page.wait_for_timeout(3000)
    if not passwords(page).count() or not (passwords(page).count() > 1 or apply.button(own_form(page), CREATE)): return "could not find the sign-up form"
    root = own_form(page)
    for f in root.evaluate(forms.SCAN):  # required terms, never marketing
        if f["kind"] == "check" and not f["filled"] and re.search(r"terms|privacy|agree|consent|conditions|datenschutz|nutzungsbedingungen", f["label"], re.I) \
           and not re.search(r"marketing|newsletter|job alert|sms|whatsapp|promotion|talent (community|network|pool)", f["label"], re.I): forms.tick(page, f["id"])
    boxes = {f["label"] for f in root.evaluate(forms.SCAN) if f["kind"] == "check"}
    _, missing = forms.fill(page, root, j, p, {}, dict(resume="", letter="", text=""), store, ignore=boxes)
    if missing: return "the sign-up form asks: " + "; ".join(missing)[:200]
    password = vault.new(host, p["email"], j["company"])
    if not press(page, type_login(page, p["email"], password), CREATE): return "could not find the create account button"
    why = after(page, host, "account created, ")
    return sign_in(page, p, password, host) if not why and passwords(page).count() else why

def sign_in(page, p, password, host):
    if passwords(page).count() > 1 or not passwords(page).count():
        b = control(page, SIGN_IN)
        if not b: return "could not find where to sign in"
        b.click(); page.wait_for_timeout(3000)
    if not passwords(page).count(): return "could not find the sign-in form"
    if not press(page, type_login(page, p["email"], password), SIGN_IN): return "could not find the sign-in button"
    return after(page, host, "") or ("the site did not accept the sign-in" if passwords(page).count() else None)

def after(page, host, done):
    why = apply.captcha(page)
    if why: return done + why
    if re.search(VERIFY, apply.body(page), re.I): return f"{done}open the email from {host} and confirm your address"
    if re.search(r"already (exists|registered|in use|have an account with)", apply.body(page), re.I): return f"an account with your email already exists on {host}; sign in to it yourself once"
    return None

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
    """The last match: the first is often a link in the page header that opens something else."""
    for role in ("button", "link", "tab"):
        b = page.get_by_role(role, name=rx)
        for i in reversed(range(b.count())):
            if b.nth(i).is_visible() and b.nth(i).is_enabled(): return b.nth(i)
    return None

def passwords(page): return page.locator("input[type=password]:visible")

# The smallest box around a password field, not covered by anything, that also holds the button we need.
FORM = r"""([rx, most]) => {
  const re = new RegExp(rx, 'i'), name = b => (b.getAttribute('aria-label') || b.innerText || b.value || '').trim();
  document.querySelectorAll('[data-jpf]').forEach(e => e.removeAttribute('data-jpf'));
  for (const e of document.querySelectorAll('input[type=password]')) {
    if (!e.offsetParent && !e.getClientRects().length) continue;
    e.scrollIntoView({block: 'center'}); const r = e.getBoundingClientRect(), top = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
    if (!top || !(top === e || e.contains(top) || top.contains(e) && top.contains(e.closest('form,div')))) continue;
    for (let n = e.parentElement; n && n !== document.documentElement; n = n.parentElement) {
      if ([...n.querySelectorAll('input[type=password]')].filter(x => x.getClientRects().length).length > most) break;
      if ([...n.querySelectorAll('button,[role=button],input[type=submit]')].some(b => b.getClientRects().length && re.test(name(b)))) { n.setAttribute('data-jpf', '1'); return true; }
    }
  }
  return false; }"""

def login_form(page, rx, most):
    return page.locator("[data-jpf]").first if page.evaluate(FORM, [rx.pattern, most]) else None

def type_login(root, email, password):
    boxes = root.locator("input:visible")
    for i in range(boxes.count()):
        b = boxes.nth(i)
        kind, about = b.evaluate("e => [e.type, [e.type, e.name, e.id, e.autocomplete, e.placeholder, e.getAttribute('aria-label'), e.dataset.automationId, ...[...(e.labels || [])].map(l => l.innerText)].join(' ')]")
        if kind == "password": b.fill(password)
        elif kind in ("text", "email") and re.search(r"e-?mail|user ?name|login", about, re.I) and not re.search("robot", about, re.I): b.fill(email)

def press(page, root, rx):
    b = root.get_by_role("button", name=rx); b = [b.nth(i) for i in range(b.count()) if b.nth(i).is_visible()]
    if not b: return False
    apply.press(b[-1]); page.wait_for_timeout(5000); return True

def enter(page, j, p, store):
    """Returns None once signed in, otherwise the reason it needs the person."""
    host = urlsplit(page.url).hostname or ""
    if any(host == g or host.endswith("." + g) for g in GENERAL): return f"{host} wants your own personal sign-in"
    if p.get("make_accounts", "").lower() != "yes": return "the site needs you to sign in or create an account"
    try: password = vault.find(host, p["email"]); return sign_in(page, p, password, host) if password else sign_up(page, j, p, store, host)
    except vault.Locked as e: return str(e)

def sign_up(page, j, p, store, host):
    if p.get("accept_terms", "").lower() != "yes": return "the site needs an account, and setup does not allow accepting its terms"
    root = login_form(page, CREATE, 2)
    if passwords(page).count() < 2 or not root:
        b = control(page, CREATE)
        if not b: return "could not find where to create an account"
        b.click(); page.wait_for_timeout(3000)
        root = login_form(page, CREATE, 2)
    if not root: return "could not find the sign-up form"
    for f in root.evaluate(forms.SCAN):  # required terms, never marketing
        if f["kind"] == "check" and not f["filled"] and re.search(r"terms|privacy|agree|consent|conditions|datenschutz|nutzungsbedingungen", f["label"], re.I) \
           and not re.search(r"marketing|newsletter|job alert|sms|whatsapp|promotion|talent (community|network|pool)", f["label"], re.I): forms.tick(page, f["id"])
    boxes = {f["label"] for f in root.evaluate(forms.SCAN) if f["kind"] == "check"}
    _, missing = forms.fill(page, root, j, p, {}, dict(resume="", letter="", text=""), store, ignore=boxes)
    if missing: return "the sign-up form asks: " + "; ".join(missing)[:200]
    password = vault.new(host, p["email"], j["company"])
    type_login(root, p["email"], password)
    if not press(page, root, CREATE): return "could not find the create account button"
    why = after(page, host, "account created, ")
    return sign_in(page, p, password, host) if not why and passwords(page).count() else why

def sign_in(page, p, password, host):
    root = login_form(page, SIGN_IN, 1)
    if not root:
        b = control(page, SIGN_IN)
        if not b: return "could not find where to sign in"
        b.click(); page.wait_for_timeout(3000)
        root = login_form(page, SIGN_IN, 1)
    if not root: return "could not find the sign-in form"
    type_login(root, p["email"], password)
    if not press(page, root, SIGN_IN): return "could not find the sign-in button"
    return after(page, host, "") or ("the site did not accept the sign-in" if passwords(page).count() else None)

def after(page, host, done):
    why = apply.captcha(page)
    if why: return done + why
    if re.search(VERIFY, apply.body(page), re.I): return f"{done}open the email from {host} and confirm your address"
    if re.search(r"already (exists|registered|in use|have an account with)", apply.body(page), re.I): return f"an account with your email already exists on {host}; sign in to it yourself once"
    return None

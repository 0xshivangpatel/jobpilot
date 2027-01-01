"""Settings, the setup questions, and resume import."""
import json, os, re, unicodedata, zipfile
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("JOBPILOT_DATA", ROOT / "data"))
PLATFORMS = yaml.safe_load((Path(__file__).parent / "platforms.yaml").read_text(encoding="utf8"))

# Sites where nothing is ever sent without the user approving that one application,
# by clicking send on the page or by tapping Send on the phone.
ALWAYS_ONE_CLICK = {"linkedin"}
DEFAULT_MODES = {"greenhouse": "auto", "lever": "auto", "ashby": "auto", "personio": "one_click", "smartrecruiters": "one_click",
                 "indeed": "one_click", "naukri": "one_click", "arbeitnow": "one_click", "linkedin": "one_click"}

QUESTIONS = [  # key, question, default
    ("full_name", "Full name", ""), ("email", "Email", ""), ("phone", "Phone with country code", ""),
    ("address", "Street address (used only where a form asks)", ""), ("state", "State or region", ""), ("postal_code", "Postal code", ""),
    ("city", "City you live in", ""), ("country", "Country to search in", "India"),
    ("locations", "Preferred cities or states, comma separated (or 'any')", "any"),
    ("roles", "Target job titles, comma separated", ""),
    ("level", "Level: intern, junior, mid or senior", "junior"),
    ("years_experience", "Total years of experience", "0"),
    ("workplace", "Workplace: remote, hybrid, onsite, comma separated (or 'any')", "any"),
    ("employment", "Type: full-time, part-time, internship, contract, comma separated", "full-time"),
    ("max_age_days", "How old may a job posting be? In days, or like '2 weeks' (newest always come first; older ones often have hundreds of applicants)", "14"),
    ("linkedin", "LinkedIn profile URL", ""), ("github", "GitHub URL (optional)", ""),
    ("portfolio", "Portfolio URL (optional)", ""),
    ("notice_period", "Notice period (e.g. Immediate, 30 days)", ""),
    ("current_salary", "Current salary, as forms should show it (optional)", ""),
    ("expected_salary", "Expected salary, as forms should show it", ""),
    ("work_authorized", "Legally allowed to work in that country? yes/no", ""),
    ("needs_sponsorship", "Need visa sponsorship there? yes/no", ""),
    ("relocate", "Willing to relocate? yes/no", ""),
    ("onsite_ok", "Willing to work from the employer's office? yes/no (blank = ask each time)", ""),
    ("shifts_ok", "Willing to work night, rotating or weekend shifts? yes/no (blank = ask each time)", ""),
    ("languages", "Languages you can work in, comma separated", "English"),
    ("current_company", "Current or last company (or 'None')", ""),
    ("past_employers", "Every company you have worked for, comma separated (or 'none'); used for 'have you worked here before?'", ""),
    ("relatives", "Companies where a relative works, comma separated (or 'none')", ""),
    ("heard_from", "How did you hear about us? Usual answer", "Job board"),
    ("background_check", "Agree to background and reference checks when a form requires it? yes/no (blank = ask each time)", ""),
    ("gender", "Gender, as forms should show it (blank = ask each time, or 'Prefer not to say')", ""),
    ("make_accounts", "Create accounts on employer sites when needed, with passwords made by your Bitwarden or Vaultwarden? yes/no", "no"),
    ("accept_terms", "Accept an employer site's terms for you when creating that account? yes/no", "no"),
    ("tailor", "Apply only when the resume could be tailored to the job? always = wait if it cannot / when possible", "when possible"),
    ("phone_questions", "Ask unanswered form questions on Telegram too? yes/no (no = only applications go there; answer with: jobpilot answer)", "no"),
    ("accept_privacy", "Tick required privacy/data-processing boxes for you? yes/no", "no"),
]
LISTS = {"locations", "roles", "workplace", "employment", "languages"}

def load(name, default):
    p = DATA / name
    return (yaml.safe_load(p.read_text(encoding="utf8")) or default) if p.exists() else default

def save(name, obj):
    DATA.mkdir(parents=True, exist_ok=True)
    (DATA / name).write_text(yaml.safe_dump(obj, allow_unicode=True, sort_keys=False), encoding="utf8")

def profile():
    p = load("profile.yaml", None)
    if not p: raise SystemExit("No profile yet. Run: jobpilot setup")
    return p

def mode(p, site):
    if site in ALWAYS_ONE_CLICK: return "one_click"
    return (p.get("modes") or {}).get(site, DEFAULT_MODES.get(site, "one_click"))

def read_document(path):
    path = Path(path.strip().strip('"'))
    if path.suffix.lower() == ".pdf":
        from pypdf import PdfReader
        # NFKC splits joined letters, so "certi\ufb01ed" becomes "certified"
        return unicodedata.normalize("NFKC", "\n".join(pg.extract_text() or "" for pg in PdfReader(path).pages))
    if path.suffix.lower() == ".docx":
        xml = zipfile.ZipFile(path).read("word/document.xml").decode("utf8")
        import html
        return html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"</w:p>", "\n", xml)))
    return path.read_text(encoding="utf8")

def days(text):
    """'10', '10 days', '2 weeks' or '1 month' as a number of days, or None."""
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(d|days?|w|weeks?|m|months?)?\s*", str(text), re.I)
    n = float(m[1]) * {"d": 1, "w": 7, "m": 30}[(m[2] or "d")[0].lower()] if m else 0
    return int(n) if n >= 1 else None

def setup(ask=input):
    old = load("profile.yaml", {})
    p = dict(old)
    print("Press Enter to keep the value in brackets.\n")
    for key, q, default in QUESTIONS:
        cur = old.get(key, default)
        shown = ", ".join(cur) if isinstance(cur, list) else cur
        val = ask(f"{q} [{shown}]: ").strip() or shown
        if key == "max_age_days":
            while not days(val): val = ask("Please type a number of days, like 7, or '2 weeks': ").strip() or default
            p[key] = days(val); continue
        p[key] = [x.strip() for x in str(val).split(",") if x.strip()] if key in LISTS else str(val)
    if p["country"].lower() not in PLATFORMS["countries"]:
        print(f"No local job sites are listed for {p['country']} yet; using LinkedIn and company boards. "
              "You can add it in jobpilot/platforms.yaml.")
    resume = ask(f"Path to resume, PDF or DOCX [{old.get('resume_file','')}]: ").strip().strip('"') or old.get("resume_file", "")
    letter = ask(f"Path to sample cover letter [{old.get('letter_file','')}]: ").strip().strip('"') or old.get("letter_file", "")
    p["resume_file"], p["letter_file"] = resume, letter
    p.setdefault("live", False); p.setdefault("daily_limit", 25); p.setdefault("linkedin_daily_limit", 10)
    p.setdefault("modes", dict(DEFAULT_MODES))
    save("profile.yaml", p)
    if resume: (DATA / "resume.txt").write_text(read_document(resume), encoding="utf8")
    if letter: (DATA / "letter.txt").write_text(read_document(letter), encoding="utf8")
    from . import tailor
    if resume and tailor.structure_resume():
        print("Resume imported. Please check data/resume.json for mistakes; tailored resumes are built only from it.")
    print("\nSaved. Next: jobpilot login")

"""Does a job fit, and how soon should it be applied to?"""
import re, time
from . import config

SENIOR = r"\b(senior|sr|staff|principal|lead|head|director|manager|vp|vice president|chief|architect|expert|leiter|leiterin|teamleiter|teamleitung|abteilungsleiter|distinguished|iii|iv|l[5-9]|(?:sde|engineer|developer) ?-?[3-9])\b"
MID = r"\b(mid|mid-level|intermediate|medior|ii|l[234]|level ?[23]|tier ?[23]|sde ?-?2|engineer ?-?2|developer ?-?2)\b"
JUNIOR = r"\b(junior|jr|entry|entry-level|graduate|grad|fresher|trainee|berufseinsteiger|berufseinstieg|absolvent|absolventin|associate|apprentice|new grad|sde ?-?1|l1|level ?1|tier ?1|t1|i)\b"
INTERN = r"\b(intern|internship|werkstudent|working student|praktikum|praktikant|praktikantin|werkstudentin|abschlussarbeit|ausbildung)\b"
RANK = {"intern": 0, "junior": 1, "mid": 2, "senior": 3}
MAX_YEARS = {"intern": 1, "junior": 2, "mid": 5, "senior": 99}
STOP = {"and", "of", "the", "a", "in", "for", "junior", "jr", "senior", "intern", "entry", "level", "trainee"}
SAME = {"developer": "engineer", "dev": "engineer", "programmer": "engineer", "sde": "software engineer", "frontend": "front end", "backend": "back end",
        "fullstack": "full stack", "ml": "machine learning", "ai": "artificial intelligence", "entwickler": "engineer", "softwareentwickler": "software engineer", "softwareentwicklerin": "software engineer",
        "entwicklerin": "engineer", "ingenieur": "engineer", "ingenieurin": "engineer", "softwareingenieur": "software engineer", "webentwickler": "web engineer", "datenanalyst": "data analyst",
        "cybersecurity": "cyber security", "infosec": "information security", "pentester": "penetration tester", "pentest": "penetration tester", "testing": "tester"}

def words(s):
    out = []
    for w in re.findall(r"[a-zäöüß+#.]+", s.lower()):
        out += SAME.get(w.strip("."), w.strip(".")).split()
    return {w for w in out if w and w not in STOP}

GERMAN = {"und", "der", "die", "das", "mit", "wir", "für", "ist", "sie", "eine", "auf", "bei", "deine", "ihre", "von", "zu"}
def is_german(t):
    w = re.findall(r"[a-zäöüß]+", t.lower()); return len(w) > 40 and sum(x in GERMAN for x in w) / len(w) > 0.08
def needs_german(t):
    return bool(re.search(r"(fluent|fluency|proficient|business|native|excellent|very good|c1|c2|b2)[^.\n]{0,25}\bgerman\b(?![^.\n]{0,40}(plus|advantage|nice|bonus|optional|not required))|\bgerman\b[^.\n]{0,20}(c1|c2|b2|fluent|native|required)", t, re.I))

def title_level(title):
    t = title.lower()
    if re.search(r"\b(junior|jr)\b.{0,8}\b(mid|senior|sr|professional)\b", t) and re.search(r"/|\bor\b|\boder\b|\bbis\b|\bto\b|&|-", t): return None  # open to several levels
    for lv, rx in (("intern", INTERN), ("senior", SENIOR), ("mid", MID), ("junior", JUNIOR)):
        if re.search(rx, t): return lv
    return None

def wrong_level(title, p):
    """True when a title alone rules the job out, so its page need not be opened."""
    return (title_level(title) or p["level"].lower()) != p["level"].lower()

def years_needed(desc):
    """Lowest number of years the posting asks for, or None."""
    found = []
    for n, w in enumerate("one two three four five six seven eight nine ten".split(), 1): desc = re.sub(rf"\b{w}\b(?=[\s+-]*(plus|or more|to|years?|yrs?)\b)", str(n), desc, flags=re.I)
    desc = re.sub(r"(\d) (?:plus|or more) (?=years?|yrs?)", r"\1+ ", desc, flags=re.I)
    for m in re.finditer(r"(\d{1,2})\s*(?:\+|(?:-|–|to)\s*\d{1,2}\+?)?\s*(?:years?|yrs?|jahren?|-?\s?jährige[rn]?)\b(.{0,60})", desc.lower()):
        before = desc.lower()[max(0, m.start() - 60):m.start()]
        if int(m[1]) <= 20 and re.search(r"experience|erfahrung|exp\b|working|hands-on", before + m[2]): found.append(int(m[1]))
    if not found and re.search(r"mehrjährige\w* (berufs|praktische )?\w*erfahrung|several years of", desc.lower()): return 3
    return max(found) if found else None  # the headline requirement is usually the largest

def in_place(loc, names): return any(re.search(r"(?<!\w)" + re.escape(n) + r"(?!\w)", loc) for n in names)

CYBER = r"cyber|information security|infosec|network security|application security|cloud security|\bsiem\b|\bsoc\b|vulnerabilit|malware|firewall|penetration test"
def rules(p):
    """Changes when the wishes change, so jobs turned down before are looked at again."""
    import hashlib, json
    keys = ("country", "locations", "roles", "level", "workplace", "employment", "languages", "max_age_days", "also_titles", "exclude")
    return hashlib.sha1((json.dumps([p.get(k) for k in keys], default=str) + "2").encode()).hexdigest()[:12]

def off_topic(title, p):
    role = max((len(words(r) & words(title)) / max(1, len(words(r))) for r in p["roles"]), default=0)
    return role < 0.99 and not in_place(title.lower(), [t.lower() for t in p.get("also_titles") or []])

def check(j, p):
    """Returns (score, None) when it fits or (None, reason) when it does not. Unclear details are allowed through."""
    title, desc, loc = j["title"], j["description"] or "", (j["location"] or "").lower()
    want = p["level"].lower()
    if off_topic(title, p): return None, "different role"
    # A title found only through a loose word may be about guards; one of the wished-for titles is taken at its word.
    if off_topic(title, dict(p, also_titles=[])) and re.search(r"\bsecurity\b", title, re.I) and len(desc) > 400 and not re.search(CYBER, title + " " + desc, re.I): return None, "not computer security"
    for x in p.get("exclude") or []:  # a word in the title, or the theme of a posting that never mentions computer security
        if in_place(title.lower(), [x.lower()]) or len(re.findall(rf"\b{re.escape(x)}\b", desc, re.I)) > 1 and not re.search(CYBER, desc, re.I): return None, f"about {x}"

    lv = title_level(title)
    if lv and lv != want and not (want == "junior" and lv == "intern" and "internship" in p["employment"]):
        return None, f"{lv} level"
    yrs = years_needed(desc)
    named = re.search(r"(\d{1,2})\s*(?:\+|(?:-|–|to)\s*\d{1,2})?\s*(?:years?|yrs?)\b", title, re.I)
    if named: yrs = max(yrs or 0, int(named[1]))
    if yrs is not None and yrs > MAX_YEARS.get(want, 2): return None, f"asks for {yrs} years"
    if want == "senior" and lv is None and (yrs or 0) < 4: return None, "not senior"

    langs = [x.lower() for x in p.get("languages") or []]
    if langs and not {"german", "deutsch"} & set(langs):
        if is_german(desc): return None, "written in German"
        if needs_german(desc): return None, "needs German"

    names = config.PLATFORMS["countries"].get(p["country"].lower(), {}).get("names", [p["country"].lower()])
    others = [n for c, v in config.PLATFORMS["countries"].items() if c != p["country"].lower() for n in v["names"]]
    remote = "remote" in (j.get("workplace") or "").lower() or "remote" in loc
    here = in_place(loc, names)
    worldwide = remote and bool(re.search(r"worldwide|anywhere|global", loc)) or (remote and loc.strip(" ,") in ("remote", ""))
    if not here and (not worldwide or in_place(loc, others)): return None, "other country"
    cities = [l.lower() for l in p["locations"] if l.lower() != "any"]
    if cities and not remote and not in_place(loc, cities) and loc.strip(" ,") != p["country"].lower(): return None, "other city"

    wp = (j.get("workplace") or "").lower().replace("-", "").replace(" ", "")
    wanted = [w.lower().replace("-", "") for w in p["workplace"]]
    if "any" not in wanted and wp in ("remote", "hybrid", "onsite") and wp not in wanted: return None, f"{wp} job"
    emp = re.sub(r"[^a-z]", "", (j.get("employment") or "").lower()).replace("berufserfahren", "")
    kinds = {"fulltime": "full-time", "parttime": "part-time", "intern": "internship", "contract": "contract"}
    got = {v for k, v in kinds.items() if k in emp} | ({"internship"} if lv == "intern" else set())
    if got and not got & {e.lower() for e in p["employment"]}: return None, "/".join(sorted(got))

    age = (time.time() - j["posted"]) / 3600 if j["posted"] else 72
    if age > float(p.get("max_age_days", 14)) * 24: return None, "too old"
    if j.get("worn"): return None, "reposted, and over 100 people have applied"
    # Freshness decides the group; fit only orders jobs inside a group.
    tier = next(s for h, s in ((6, 600), (24, 500), (72, 400), (168, 300), (720, 200), (1e9, 100)) if age <= h)
    fit = 40 * (lv == want) + 20 * (yrs is not None) + 20 * here + 10 * bool(cities and in_place(loc, cities))
    return tier + fit, None

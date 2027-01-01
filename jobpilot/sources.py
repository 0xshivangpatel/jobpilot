"""Find jobs: public company boards over HTTP, job sites through the signed-in browser."""
import datetime as dt, html, json, re, time, urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote_plus, urlsplit
from . import config

def text(h): return re.sub(r"\n\s*\n+", "\n", re.sub(r"<[^>]+>", " ", re.sub(r"(?i)</(p|li|div|h\d)>|<br\s*/?>", "\n", html.unescape(h or "")))).strip()
def iso(s):
    try: return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
    except (ValueError, AttributeError): return None
def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "jobpilot/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r: return json.load(r)
def job(site, id, company, title, location, url, desc, posted, **kw):
    return dict(id=f"{site}:{id}", site=site, company=company, title=(title or "").strip(), location=location or "", url=url,
                apply_url=kw.pop("apply_url", url), description=desc, posted=posted, workplace=kw.get("workplace") or "", employment=kw.get("employment") or "")

def greenhouse(b):
    for j in fetch(f"https://boards-api.greenhouse.io/v1/boards/{b}/jobs?content=true")["jobs"]:
        yield job("greenhouse", f"{b}:{j['id']}", re.sub(r" (job board|careers)$", "", j.get("company_name") or b, flags=re.I).strip(), j["title"], j["location"]["name"], j["absolute_url"],
                  text(html.unescape(j.get("content") or "")), iso(j.get("first_published") or j.get("updated_at")),
                  # the hosted form works even where the company embeds it in its own site
                  apply_url=f"https://job-boards.greenhouse.io/embed/job_app?for={b}&token={j['id']}" if "greenhouse.io" not in j["absolute_url"] else j["absolute_url"])
def lever(b):
    for j in fetch(f"https://api.lever.co/v0/postings/{b}?mode=json"):
        c = j.get("categories", {}); loc = ", ".join(c.get("allLocations") or [c.get("location") or ""])
        if j.get("country") == "IN" and "india" not in loc.lower(): loc += ", India"
        if j.get("country") == "DE" and "germany" not in loc.lower(): loc += ", Germany"
        desc = "\n".join([j.get("descriptionPlain") or ""] + [x["text"] + "\n" + text(x["content"]) for x in j.get("lists", [])] + [j.get("additionalPlain") or ""])
        yield job("lever", j["id"], b.title(), j["text"], loc, j["hostedUrl"], desc, j["createdAt"] / 1000, apply_url=j["applyUrl"],
                  workplace=j.get("workplaceType"), employment=c.get("commitment"))
def ashby(b):
    for j in fetch(f"https://api.ashbyhq.com/posting-api/job-board/{b}")["jobs"]:
        if not j.get("isListed", True): continue
        ctry = ((j.get("address") or {}).get("postalAddress") or {}).get("addressCountry") or ""
        loc = ", ".join([j.get("location") or "", ctry] + [x.get("location") or "" for x in j.get("secondaryLocations") or []])
        yield job("ashby", j["id"], b.title(), j["title"], loc, j["jobUrl"], j.get("descriptionPlain") or "", iso(j.get("publishedAt")),
                  apply_url=j["applyUrl"], workplace=j.get("workplaceType") or ("remote" if j.get("isRemote") else ""), employment=j.get("employmentType"))
def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "jobpilot/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r: return r.read().decode("utf8", "replace")
CODES = {"DE": "Germany", "IN": "India", "US": "United States", "GB": "United Kingdom", "CA": "Canada"}
def personio(b):
    data = get(f"https://{b}.jobs.personio.de/xml")
    if "<!ENTITY" in data: raise ValueError("unexpected feed")
    for x in ET.fromstring(data.encode()).iter("position"):
        t = lambda k: (x.findtext(k) or "").strip()
        offices = [t("office")] + [o.text or "" for o in x.iterfind("additionalOffices/office")]
        desc = "\n".join(text(d.findtext("name") or "") + "\n" + text(d.findtext("value") or "") for d in x.iter("jobDescription"))
        kind = {"intern": "internship", "trainee": "trainee"}.get(t("employmentType"), t("schedule"))
        url = f"https://{b}.jobs.personio.de/job/{t('id')}"
        yield job("personio", f"{b}:{t('id')}", t("subcompany") or b.title(), t("name"), ", ".join(offices), url, desc, iso(t("createdAt")), employment=kind, apply_url=url + "/apply")
def smartrecruiters(b):
    """The list has no description; details() fetches it for the few jobs that otherwise fit."""
    base, at, total = f"https://api.smartrecruiters.com/v1/companies/{b}/postings", 0, 1
    while at < min(total, 1000):
        d = fetch(f"{base}?limit=100&offset={at}"); total = d["totalFound"]; at += 100
        for j in d["content"]:
            l = j.get("location") or {}; country = CODES.get((l.get("country") or "").upper(), l.get("country") or "")
            yield dict(job("smartrecruiters", j["id"], j["company"]["name"], j["name"], f"{l.get('city') or ''}, {country}", f"https://jobs.smartrecruiters.com/{b}/{j['id']}", "", iso(j.get("releasedDate")),
                           workplace="remote" if l.get("remote") else "hybrid" if l.get("hybrid") else "", employment=(j.get("typeOfEmployment") or {}).get("label")), detail=f"{base}/{j['id']}")
def details(j):
    if not j["description"] and j.get("detail"):
        s = ((fetch(j["detail"]).get("jobAd") or {}).get("sections") or {}).values()
        j["description"] = "\n".join(text(x.get("text")) for x in s if isinstance(x, dict))
    return j
def arbeitnow(_):
    for j in fetch("https://www.arbeitnow.com/api/job-board-api")["data"]:
        yield job("arbeitnow", j["slug"], j["company_name"], j["title"], j["location"], j["url"], text(j["description"]), j["created_at"],
                  workplace="remote" if j["remote"] else "", employment=" ".join(j.get("job_types") or []))

def boards(country):
    c = config.PLATFORMS["countries"].get(country.lower(), {})
    tasks = [(f, b) for f in (greenhouse, lever, ashby, personio, smartrecruiters) for b in config.PLATFORMS["boards"][f.__name__]]
    if "arbeitnow" in c.get("sites", []): tasks.append((arbeitnow, ""))
    def run(t):
        try: return list(t[0](t[1])), None
        except Exception as e: return [], f"{t[0].__name__} {t[1]}: {e}"
    jobs, errors = [], []
    with ThreadPoolExecutor(8) as ex:
        for got, err in ex.map(run, tasks):
            jobs += got
            if err: errors.append(err)
    return jobs, errors

# ---- job sites that need the user's own signed-in browser ----
# LinkedIn's current search reads plain words; its old level and location filters are ignored.
LEVEL = {"intern": "internship ", "junior": "entry level ", "mid": "", "senior": "senior "}
GEO = {"india": 102713980, "germany": 101282230, "united states": 103644278, "united kingdom": 101165590, "canada": 101174742}
LINKS = {"linkedin": '[role=button][componentkey^="job-card-component-ref-"], a[href*="/jobs/view/"]', "indeed": 'a[data-jk], a[href*="jk="]', "naukri": 'a[href*="job-listings"]'}

OTHER = config.PLATFORMS["browser_sites"]
def browser_sites(country):
    c = config.PLATFORMS["countries"].get(country.lower(), {"sites": ["linkedin"]})
    return [s for s in c["sites"] if s in LINKS or s in OTHER]

# Address and title of each result. LinkedIn's cards are not links: the id sits in componentkey, the title on the dismiss button.
READ_LINKS = r"""els=>els.map(e=>{const k=(e.getAttribute('componentkey')||'').match(/ref-(\d+)/);
  if(k) return ['https://www.linkedin.com/jobs/view/'+k[1]+'/',(e.querySelector('button[aria-label^="Dismiss"]')?.getAttribute('aria-label')||'').replace(/^Dismiss | job$/g,'')];
  return [e.dataset.jk?location.origin+'/viewjob?jk='+e.dataset.jk:e.href,(e.innerText||'').slice(0,150)]})"""

def search_url(site, p, role, hours, broad=False):
    where = p["locations"][0] if p["locations"] and p["locations"][0].lower() != "any" else p["country"]
    if site in OTHER:
        if where.lower() == "germany": where = "Deutschland"
        return OTHER[site]["search"].format(role=quote_plus(role), where=quote_plus(where), role_slug=re.sub(r"[^a-z0-9]+", "-", role.lower()).strip("-"))
    if site == "linkedin":
        words = ("" if broad else LEVEL.get(p["level"], "")) + role + ("" if where == p["country"] else f" in {where}")
        geo = GEO.get(p["country"].lower()); place = f"&geoId={geo}" if geo else f"&location={quote_plus(p['country'])}"
        return f"https://www.linkedin.com/jobs/search-results/?keywords={quote_plus(words)}{place}&f_TPR=r{hours*3600}&sortBy=DD"
    if site == "indeed":
        base = config.PLATFORMS["countries"][p["country"].lower()]["indeed"]
        return f"{base}/jobs?q={quote_plus(role)}&l={quote_plus('' if where == p['country'] else where)}&sort=date&fromage={max(1, hours//24)}"
    slug = lambda s: re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    tail = "" if where == p["country"] else "-in-" + slug(where)
    return f"https://www.naukri.com/{slug(role)}-jobs{tail}?experience={int(float(p['years_experience'] or 0))}&jobAge={max(1, hours//24)}"

def job_key(site, url):
    m = re.search(OTHER[site]["id"], url) if site in OTHER else re.search({"linkedin": r"/jobs/view/(?:[^/?]*-)?(\d+)", "indeed": r"[?&]jk=([0-9a-f]+)", "naukri": r"-(\d{6,})(?:\?|$)"}[site], url)
    return m and m.group(1)

def posted_from(t, now=None):
    now = now or time.time()
    m = re.search(r"(\d+)\+?\s*(minute|hour|day|week|month)s?\s+ago", t, re.I)
    if m: return now - int(m[1]) * {"minute": 60, "hour": 3600, "day": 86400, "week": 604800, "month": 2592000}[m[2].lower()]
    if re.search(r"just (now|posted)|few hours ago|\btoday\b", t, re.I): return now
    return None

def signed_out(page):
    u = urlsplit(page.url)
    return bool(re.search(r"login|signin|authwall|checkpoint|uas/", u.path)) or (u.netloc.endswith("linkedin.com") and u.path in ("", "/"))

def next_page(site, url, n):
    """Address of results page n, counted from 0, or None where paging is not known."""
    if n == 0: return url
    if site == "linkedin": return f"{url}&start={25 * n}"
    if site == "indeed": return f"{url}&start={10 * n}"
    if site == "naukri": return url.replace("?", f"-{n + 1}?", 1)
    return None

def turns(p, per=8):
    """This run's searches: the broad ones always, and a share of the job titles when there are many."""
    titles = p["roles"]; n = len(titles); turn = int(p.get("_turn", 0)) * per
    if n > per: titles = [titles[(turn + i) % n] for i in range(per)]
    return [(w, True) for w in p.get("searches") or []] + [(t, False) for t in titles], 24 * -(-n // per) if n > per else 0

# "More jobs" at the foot of a LinkedIn posting: recent ones that the searches did not turn up.
SIMILAR = """() => [...document.querySelectorAll('a[href*="JOB_DETAILS_SIMILAR"]')].map(a => [a.href, a.innerText || ''])"""
SIMILAR_DAYS = 7  # only recent ones are worth the visit
def similar(page, p):
    """[(job id, title, True if LinkedIn limited the list to the person's country)], leaving out what is a week old or more."""
    for _ in range(3): page.mouse.move(600, 500); page.mouse.wheel(0, 3000); page.wait_for_timeout(500)  # drawn only when scrolled to
    try: page.wait_for_function("() => document.querySelector('a[href*=JOB_DETAILS_SIMILAR]')", timeout=3000)
    except Exception: return []
    out, geo = [], GEO.get(p["country"].lower())
    for href, label in page.evaluate(SIMILAR):
        m = re.search(r"[?&]currentJobId=(\d+)", href); when = posted_from(label)
        if not m or when and time.time() - when > min(SIMILAR_DAYS, float(p.get("max_age_days", 14))) * 86400 - 60: continue
        out.append((m[1], re.sub(r"\s*\(Verified job\)", "", label.strip().split("\n")[0]), bool(geo and f"geoId={geo}" in href)))
    return out

def browse(ctx, p, site, hours=24, limit=None, known=lambda id: False, wrong_level=lambda title: False, between=lambda: None, fits=lambda j: False, seeds=(), extra=(), more=15):
    """List results at a normal pace, then open the new ones. Stops if the site asks for a login or a check.
    On LinkedIn it then opens up to `more` of the similar jobs shown under postings that fit, under `seeds` (jobs found earlier), and those in `extra`."""
    limit = limit if limit is not None else (40 if site == "linkedin" else 20)
    page, out, found, seen, unread = ctx.new_page(), [], {}, set(), 0
    try:
        searches, least = turns(p); hours = max(hours, least)
        for words, broad in searches:
            # Reading a results page costs one visit for about 25 titles, so broad searches go several pages deep.
            for n in range(4 if broad else 1):
                url = next_page(site, search_url(site, p, words, hours, broad), n)
                if not url: break
                between(); page.goto(url, wait_until="domcontentloaded"); page.wait_for_timeout(4000)
                if signed_out(page): return out, f"{site}: not signed in. Run: jobpilot login"
                links = page.eval_on_selector_all(OTHER[site]["links"] if site in OTHER else LINKS[site], READ_LINKS)
                if not links and re.search(r"verify you are human|security check|unusual activity|verification required|you have been blocked|access denied", page.inner_text("body"), re.I):
                    return out, f"{site}: blocked automated browsing, so it was skipped"
                fresh = 0
                for href, label in links:
                    k = job_key(site, href)
                    if not k or k in seen: continue
                    seen.add(k); fresh += 1
                    if not known(f"{site}:{k}") and not wrong_level(label): found[k] = href
                if not fresh: break
        if not seen: return out, f"{site}: no results could be read"
        todo, alike, here = list(found.items())[:limit], [], set()
        def look():
            for k, title, home in similar(page, p):
                if k in seen: continue
                seen.add(k)
                if not known(f"{site}:{k}") and not wrong_level(title): alike.append(k); home and here.add(k)
        if site == "linkedin":
            alike += [k for k in extra if k not in seen and not known(f"{site}:{k}")]; seen.update(extra)
            for k in seeds:
                between(); page.goto(f"https://www.linkedin.com/jobs/view/{k}/", wait_until="domcontentloaded"); page.wait_for_timeout(2500)
                if signed_out(page): return out, f"{site}: signed out part way"
                look()
        opened = 0
        while todo or alike and opened < more:
            k, href = todo.pop(0) if todo else (alike.pop(0), None); opened += href is None
            url = f"https://www.linkedin.com/jobs/view/{k}/" if site == "linkedin" else href
            between(); page.goto(url, wait_until="domcontentloaded"); page.wait_for_timeout(2500)
            if signed_out(page): return out, f"{site}: signed out part way"
            if site == "linkedin":
                try: page.wait_for_function("() => /About the job\\n[\\s\\S]{200}/.test(document.body.innerText)", timeout=6000)
                except Exception: pass
            j = read_posting(page, site, k, url)
            unread += not j
            if not j: continue
            if not href and (not j.get("posted") or time.time() - j["posted"] > SIMILAR_DAYS * 86400 - 60): continue
            if href or k in here: j["location"] = at_home(j["location"], p["country"])
            out.append(j)
            if site == "linkedin" and fits(j): look()
        print(f"  {site}: {len(seen)} listed, {len(found)} new, {min(len(found), limit)} opened" + (f", {opened} similar ones too" if opened else ""))
        return out, f"{site}: {unread} job pages could not be read, possibly blocked" if unread else None
    except Exception as e: return out, f"{site}: {str(e).splitlines()[0]}"
    finally: page.close()

def at_home(loc, country):
    """The search was limited to this country, so a town that is not in our list still counts as being there."""
    from .match import in_place
    if not loc.strip(" -,"): return country
    names = [n for c, v in config.PLATFORMS["countries"].items() for n in [c] + v["names"]]
    return loc if in_place(loc.lower(), names) or re.search(r"remote|worldwide|anywhere|global", loc, re.I) else f"{loc}, {country}"

def reread(ctx, j):
    """Fetch the description again when it was missed the first time."""
    page = ctx.new_page()
    try:
        page.goto(j["url"], wait_until="domcontentloaded"); page.wait_for_timeout(7000)
        new = None if signed_out(page) else read_posting(page, j["site"], j["id"].split(":", 1)[1], j["url"])
        return (new or {}).get("description") or ""
    except Exception: return ""
    finally: page.close()

def read_posting(page, site, k, url):
    for raw in page.eval_on_selector_all('script[type="application/ld+json"]', "e=>e.map(x=>x.textContent)"):
        try: d = json.loads(raw)
        except ValueError: continue
        for x in d if isinstance(d, list) else [d]:
            if isinstance(x, dict) and x.get("@type") == "JobPosting":
                loc = x.get("jobLocation") or {}
                locs = loc if isinstance(loc, list) else [loc]
                flat = lambda v: [s for x in v for s in flat(x)] if isinstance(v, list) else [v["name"]] if isinstance(v, dict) and v.get("name") else [v] if isinstance(v, str) and v.strip(" -") else []
                where = ", ".join(s for l in locs if isinstance(l, dict) for a in [l.get("address") or {}] if isinstance(a, dict) for s in flat(a.get("addressLocality")) + [CODES.get(c.upper(), c) for c in flat(a.get("addressCountry"))])
                where = ", ".join(dict.fromkeys(where.split(", ")))
                return job(site, k, (x.get("hiringOrganization") or {}).get("name", ""), html.unescape(x.get("title") or "").split(" // ")[0], where, url, text(x.get("description")), iso(x.get("datePosted")),
                           workplace="remote" if x.get("jobLocationType") == "TELECOMMUTE" else "", employment=str(x.get("employmentType") or ""))
    if site in OTHER: return None
    body = page.inner_text("main" if page.locator("main").count() else "body")
    title = re.sub(r"^\(\d+\)\s*", "", page.title())
    parts = [s.strip() for s in re.split(r"\s[|]\s", title)]
    if site == "linkedin" and len(parts) >= 3: name, company = parts[0], parts[1]
    else:
        h = page.locator("h1").first
        if not h.count(): return None
        name = h.inner_text().split("\n")[0]
        c = page.locator('[data-company-name], [class*="comp-name"], a[href*="/company/"]').first
        company = c.inner_text().split("\n")[0] if c.count() else ""
    if not company: return None
    top = body[:1500]
    m = re.search(r"([^\n·]+?)\s*·[^\n]*\bago\b", top)
    desc = re.split(r"\n(?:Set alert for similar jobs|About the company|More jobs)\b", body.split("About the job\n", 1)[-1])[0]
    # LinkedIn never counts past "Over 100". With "Reposted" it means a job that has been open, and filling up, for longer than its date says.
    worn = site == "linkedin" and bool(re.search(r"\bReposted\b[^\n]*\bago\b[^\n]*\bOver 100\b", top))
    return dict(worn=worn, **job(site, k, company, name, m[1] if m else "", url, desc[:15000], posted_from(top), workplace=" ".join(re.findall(r"\b(Remote|Hybrid|On-site)\b", top)[:1]),
               employment=" ".join(re.findall(r"\b(Full-time|Part-time|Internship|Contract)\b", top)[:1])))

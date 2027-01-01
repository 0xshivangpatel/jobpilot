import json, re, time, unittest
from tests.base import P
from jobpilot import config, forms, match, sources, tailor
from jobpilot.store import Store
def J(title="Software Engineer", desc="", loc="Pune, India", age=1, **k): return dict(dict(id="x:1", site="lever", company="Acme", title=title, description=desc, location=loc, url="u", apply_url="u", posted=time.time() - age * 3600, workplace="", employment=""), **k)
class Match(unittest.TestCase):
    def ok(self, *a, **k): self.assertIsNotNone(match.check(J(*a, **k), P)[0], match.check(J(*a, **k), P))
    def no(self, *a, **k): self.assertIsNone(match.check(J(*a, **k), P)[0], (a, k))
    def test_level(self):
        for t in ("Software Engineer", "Junior Software Developer", "SDE-1", "Associate Software Engineer", "Software Engineer I", "Software Engineer L1"): self.ok(t)
        for t in ("Senior Software Engineer", "Software Engineer II", "Software Development Engineer 2", "Staff Software Engineer", "Lead Software Engineer", "SDE 3", "Software Engineer L2", "Software Engineer Intern", "Medior Software Engineer"): self.no(t)
    def test_years(self):
        self.ok(desc="0-2 years of experience"); self.no(desc="5+ years of experience in Java"); self.ok(desc="We were founded 12 years ago.")
    def test_place(self):
        self.ok(loc="Remote"); self.no(loc="Remote, United States"); self.no(loc="Berlin, Germany"); self.ok(loc="Bengaluru"); self.no(loc="Remote - EMEA")
        self.no(loc="Indianapolis, IN")
    def test_fresh_beats_fit(self):
        new = match.check(J(age=2), P)[0]; old = match.check(J("Junior Software Engineer", "0-1 years experience", age=40), P)[0]
        self.assertGreater(new, old); self.no(age=24 * 45)
    def test_german(self):
        de = dict(P, country="Germany", languages=["English"]); ok = lambda t, d="", p=de: match.check(J(t, d, "Berlin"), p)[1]
        self.assertIsNone(ok("Softwareentwickler:in (m/w/d)")); self.assertIsNone(ok("Junior/Senior Software Engineer")); self.assertEqual(ok("Werkstudent Software Engineer"), "intern level")
        self.assertEqual(ok("Software Engineer", "Mindestens 5 Jahre Berufserfahrung"), "asks for 5 years"); self.assertEqual(ok("Software Engineer", "Fluent in German and English"), "needs German")
        self.assertIsNone(ok("Software Engineer", "Fluent German is a plus")); self.assertIsNone(ok("Software Engineer", "Fluent in German", dict(de, languages=["German"])))
        self.assertEqual(ok("Software Engineer", "Wir sind ein Team und die Arbeit mit der Technik ist für uns eine Freude. " * 5), "written in German")
    def test_german_form(self):
        a = lambda q, o=None: forms.resolve(dict(label=q, kind="radio" if o else "text", options=o, required=True), J(), P, {}, "")[0]
        self.assertEqual((a("Vorname *"), a("Nachname"), a("Kündigungsfrist"), a("E-Mail-Adresse")), ("Asha", "Rao", "30 days", "asha@example.com")); self.assertEqual(a("Umzugsbereit?", ["Ja", "Nein"]), "Ja"); self.assertIsNone(a("Geschlecht"))
    def test_posted(self):
        self.assertEqual(sources.posted_from("Posted 3 hours ago", 10800), 0); self.assertIsNone(sources.posted_from("soon"))
    def test_duplicates(self):
        s = Store(":memory:"); self.assertTrue(s.add(J())); self.assertFalse(s.add(J(id="linkedin:9", company="Acme Pvt Ltd")))
class Answers(unittest.TestCase):
    def a(self, label, **k): return forms.resolve(dict(dict(label=label, kind="text", required=True), **k), J(), P, {}, "")[0]
    def test_known(self):
        self.assertEqual(self.a("First Name *"), "Asha"); self.assertEqual(self.a("Work authorization in India", options=["Yes", "No"]), "Yes")
    def test_never_guesses(self):
        for q in ("Are you authorized to work in the US?", "Will you need sponsorship in Germany?", "What is your gender?", "Have you been convicted of a crime?", "Years of experience with Kubernetes", "Referrer full name", "Do you consent to background verification?", "Current CTC"): self.assertIsNone(self.a(q, options=None), q)
    def test_number_wording(self):
        self.assertEqual(self.a("Please enter your notice period in days"), "30"); self.assertEqual(self.a("Expected yearly salary (CTC) in INR, as a full amount"), "800000"); self.assertEqual(self.a("Please select your total years of professional experience:"), "1")
    def test_employer_lists(self):
        ask = lambda q, **k: forms.resolve(dict(label=q, kind="radio", options=["Yes", "No"], required=True), J(), dict(P, **k), {}, "")[0]
        q = "Have you previously been employed by Acme in any capacity?"
        self.assertIsNone(ask(q)); self.assertEqual(ask(q, past_employers="none"), "No"); self.assertEqual(ask(q, past_employers="Foo, Acme Ltd"), "Yes")
        self.assertEqual(ask("Do you have a relative working currently in Acme?", relatives="none"), "No"); self.assertIsNone(ask("Have you ever worked for a government agency before?", past_employers="none"))
    def test_consent_box(self):
        self.assertEqual(self.a("I accept the privacy policy", kind="check"), "yes"); self.assertIsNone(self.a("I certify that all the above is true", kind="check"))
class Tailor(unittest.TestCase):
    def setUp(self):
        self.old = tailor.ask_model; (config.DATA / "resume.json").write_text(json.dumps(dict(name="Asha", skills=["Python", "SQL", "Go"], experience=[dict(title="Dev", company="B", bullets=["one", "two"])], projects=[])))
        (config.DATA / "letter.txt").write_text("Dear [Company], I want the [Role] job.")
    def tearDown(self):
        tailor.ask_model = self.old
        for f in ("resume.json", "letter.txt"): (config.DATA / f).unlink()
    def test_cannot_add_or_drop(self):
        tailor.ask_model = lambda p: dict(skills=[2, 99, "Rust", 2], bullets=[[1]], projects=None, letter="I led 40 people")
        r, letter, _ = tailor.tailor(J(), P)
        self.assertEqual(r["skills"], ["Go", "Python", "SQL"]); self.assertEqual(r["experience"][0]["bullets"], ["two", "one"]); self.assertEqual(letter, "Dear Acme, I want the Software Engineer job.")
    def test_invented_number_in_answer(self):
        tailor.ask_model = lambda p: dict(answer="I have 7 years"); self.assertIsNone(tailor.draft_answer("Why you?", None, J(), P))
class Address(unittest.TestCase):
    def test_accents(self):
        from jobpilot import forms
        self.assertEqual(forms.pick("Rajasthan", ["Goa", "Rajasthān"]), "Rajasthān"); self.assertIsNone(forms.pick("Rajasthan", ["Goa", "Kerala"]))
    def test_parts(self):
        from jobpilot import forms
        q = dict(P, address="1 Main St", state="Goa", postal_code="403001", past_employers="Foo")
        self.assertEqual([forms.from_profile(x, q) for x in ("Address Line 1", "State", "Postal Code", "Address Line 2")], ["1 Main St", "Goa", "403001", None])
        self.assertEqual(forms.employer_question("Have you worked at Acme as an Employee, Consultant or Contractor?", q, "Acme"), "No")
class Layout(unittest.TestCase):
    def test_skill_groups_and_place(self):
        h = tailor.resume_html(dict(name="A", skills=["Tools: Nmap", "Code: Python"])); self.assertIn("<b>Tools:</b> Nmap</div>", h)
        self.assertIn("Nmap, Python", tailor.resume_html(dict(name="A", skills=["Nmap", "Python"])))
        self.assertEqual(tailor.where(dict(city="Pune", country="India", relocate="yes")), "Pune, India – Open to relocate"); self.assertEqual(tailor.where(dict(city="", country="India")), "")
class Short(unittest.TestCase):
    def test_same_thing_written_short(self):
        r = "Bachelor of Technology in Computer Science. CVSS scoring."
        self.assertTrue(tailor.supported("I hold a B.Tech in Computer Science and wrote CVSS-scored reports.", r)); self.assertFalse(tailor.supported("I hold a B.Tech.", "Diploma in Design"))
        self.assertFalse(tailor.supported("I hold an M.Tech.", r)); self.assertFalse(tailor.supported("I wrote CVSS/CWE reports.", r))
class FakePage:
    """A job site with 3 result pages of 25 and no fourth."""
    def __init__(self): self.url = ""; self.went = []
    def goto(self, url, **k): self.url = url; self.went.append(url)
    def wait_for_timeout(self, n): pass
    def wait_for_function(self, *a, **k): pass
    def close(self): pass
    def eval_on_selector_all(self, sel, js):
        n = int((re.search(r"start=(\d+)", self.url) or [0, 0])[1]); return [] if n >= 75 else [(f"https://www.linkedin.com/jobs/view/{1000 + n + i}/", "Senior X" if i == 0 else "Cyber Analyst") for i in range(25)]
    def inner_text(self, sel): return ""

class Projects(unittest.TestCase):
    def test_own_projects_reach_the_letter_only(self):
        import io, urllib.request
        repos = [dict(name=n, full_name=f"asha/{n}", fork=n == "forked", private=False, description=None) for n in ("NightOwl", "jobpilot", "forked", "toy")]; asked = []
        def web(req, timeout): asked.append(req.full_url); return io.BytesIO(json.dumps(repos).encode() if "/users/" in req.full_url else b"# NightOwl\n![x](y)\nA forensics tool that parses Windows event logs.\n```\nrun --fast\n```")
        real = urllib.request.urlopen; self.addCleanup(setattr, urllib.request, "urlopen", real); urllib.request.urlopen = web
        self.addCleanup(lambda: [(config.DATA / f).unlink(missing_ok=True) for f in ("projects.json", "resume.json", "resume.txt")]); p = dict(P, github="https://github.com/asha/", projects_leave_out=["Toy"])
        got = tailor.projects(p); self.assertEqual([x["name"] for x in got], ["NightOwl"]); self.assertEqual(got[0]["about"], "NightOwl A forensics tool that parses Windows event logs."); self.assertFalse([u for u in asked if "forked" in u]); n = len(asked)
        tailor.projects(p); self.assertEqual(len(asked), n, "once a week is enough"); self.assertEqual(tailor.projects(dict(P, github="")), [])
        (config.DATA / "resume.json").write_text(json.dumps(dict(summary="I watch alerts.", experience=[dict(title="A", bullets=["Watched alerts"])], skills=["SQL"])), encoding="utf8"); seen = []
        old = tailor.ask_model; self.addCleanup(setattr, tailor, "ask_model", old); text = "I built NightOwl, which parses Windows event logs (github.com/asha/NightOwl)."
        def model(q): seen.append(q); return dict(fail=[]) if "<lines>" in q else dict(summary="I watch alerts with NightOwl.", bullets=[[dict(i=0, text="Watched Windows alerts")]], letter=text)
        tailor.ask_model = model; r, letter, note = tailor.tailor(J(), p)
        self.assertEqual((letter, note, r["summary"], r["experience"][0]["bullets"]), (text, "tailored", "I watch alerts.", ["Watched alerts"])); self.assertIn("<projects>", seen[0]); self.assertIn("count for nothing", seen[1])
        base = dict(summary="I watch alerts.", projects=[dict(title="Scripts", bullets=["x"]), dict(title="NightOwl (GitHub)", bullets=["y"])], skills=["SQL"]); (config.DATA / "resume.json").write_text(json.dumps(base), encoding="utf8")
        r = tailor.tailor(J(), dict(p, projects_first=["nightowl"]))[0]; self.assertEqual(r["projects"][0]["title"], "NightOwl (GitHub)"); self.assertIn('<a href="https://github.com/asha/NightOwl">GitHub</a>', tailor.resume_html(r, {"project nightowl": "github.com/asha/NightOwl"}))
        text = "I built NightOwl, which stops Ransomware."; self.assertNotEqual(tailor.tailor(J(), p)[1], text)
class Setup(unittest.TestCase):
    def test_asks_how_old_a_posting_may_be(self):
        self.assertEqual([config.days(x) for x in ("10", 14, "3 days", "2 weeks", "1 month", "recent", "0", "")], [10, 14, 3, 14, 30, None, None, None])
        import contextlib, io, tempfile, pathlib
        old = config.DATA; self.addCleanup(setattr, config, "DATA", old); config.DATA = pathlib.Path(tempfile.mkdtemp())
        def run(*ages): left = list(ages); config.setup(lambda q: (left.pop(0) if left else "") if "posting be" in q or "number of days" in q else ""); return config.load("profile.yaml", {})["max_age_days"]
        with contextlib.redirect_stdout(io.StringIO()): self.assertEqual([run(""), run("soon", "1 week"), run("")], [14, 7, 7], "asked, asked again when unclear, and kept")
class Deep(unittest.TestCase):
    def test_reads_pages_and_skips_known(self):
        pg = FakePage(); ctx = type("C", (), {"new_page": lambda s: pg})(); old = sources.read_posting; self.addCleanup(lambda: setattr(sources, "read_posting", old))
        sources.read_posting = lambda page, site, k, url: {"id": f"linkedin:{k}", "location": "Vadodara"}
        got, err = sources.browse(ctx, dict(P, roles=["SOC Analyst"], searches=["cyber"], locations=["any"], country="India"), "linkedin", 24, known=lambda id: id == "linkedin:1001", wrong_level=lambda t: "Senior" in t)
        self.assertIsNone(err); self.assertEqual(len(got), 40); self.assertNotIn("linkedin:1001", [j["id"] for j in got]); self.assertEqual(got[0]["location"], "Vadodara, India")
        self.assertEqual(len([u for u in pg.went if "start=" in u]), 3); self.assertIn("keywords=cyber&", pg.went[0])
    def test_similar_jobs_under_the_same_rules(self):
        pg = FakePage(); ctx = type("C", (), {"new_page": lambda s: pg})(); old = sources.read_posting; self.addCleanup(lambda: setattr(sources, "read_posting", old))
        pg.mouse = type("M", (), {"move": lambda *a: None, "wheel": lambda *a: None})(); base = "https://www.linkedin.com/jobs/search-results/?origin=JOB_DETAILS_SIMILAR_JOBS&currentJobId="; n = [5000]; old_one = []
        def cards(js):
            if "/view/77/" in pg.url: return [(base + "1&geoId=102713980", "SOC Analyst (Verified job)\nAcme\nPosted 3 days ago"), (base + "2", "Senior SOC Analyst\nAcme"), (base + "3", "SOC Analyst\nAcme\n1 week ago"), (base + "1000", "Cyber Analyst")]
            n[0] += 1; return [(f"{base}{n[0]}", "Cyber Analyst\nAcme\n2 days ago")]
        pg.evaluate = cards; sources.read_posting = lambda page, site, k, url: {"id": f"linkedin:{k}", "location": "Vadodara", "posted": None if k == "5001" and old_one else time.time() - 86400}
        go = lambda **k: sources.browse(ctx, dict(P, roles=[], searches=["cyber"], locations=["any"], country="India"), "linkedin", 24, limit=3, known=lambda id: id == "linkedin:9", wrong_level=lambda t: "Senior" in t, **k)[0]
        got = go(seeds=["77"], extra=["8", "9"], more=2); self.assertEqual([j["id"] for j in got], [f"linkedin:{i}" for i in (1001, 1002, 1003, 8, 1)])
        self.assertEqual([j["location"] for j in got][-2:], ["Vadodara", "Vadodara, India"], "only lists limited to the country count as being there")
        got = go(fits=lambda j: j["id"] == "linkedin:1002", more=5); self.assertEqual([j["id"] for j in got][3:], ["linkedin:5001"])
        n[0] = 5000; old_one.append(1); self.assertEqual(len(go(fits=lambda j: j["id"] == "linkedin:1002", more=5)), 3, "no date, no visit wasted on it")
    def test_reposted_and_crowded(self):
        class Pg:
            def __init__(self, line): self.line = line
            def eval_on_selector_all(self, *a): return []
            def locator(self, *a): return type("L", (), {"count": lambda s: 1})()
            def inner_text(self, *a): return f"Acme\nSOC Analyst\n{self.line}\nAbout the job\nWatch alerts."
            def title(self): return "SOC Analyst | Acme | LinkedIn"
        read = lambda line: match.check(sources.read_posting(Pg(line), "linkedin", "1", "u"), dict(P, roles=["SOC Analyst"], locations=["any"], max_age_days=14))[1]
        self.assertIn("reposted", read("Pune, India · Reposted 2 days ago · Over 100 applicants")); self.assertIsNone(read("Pune, India · Reposted 2 days ago · 14 applicants")); self.assertIsNone(read("Pune, India · 2 days ago · Over 100 people clicked apply"))
        self.assertEqual(read("Pune, India · 2 weeks ago · 14 applicants"), "too old"); self.assertIsNone(read("Pune, India · 1 week ago · 14 applicants"))
    def test_turned_down_jobs_are_remembered(self):
        import tempfile, pathlib
        s = Store(pathlib.Path(tempfile.mkdtemp()) / "x.db"); self.addCleanup(s.db.close); s.passed_over(J(id="a:1"), "senior", "r1")
        self.assertTrue(s.knows("a:1", "r1")); self.assertFalse(s.knows("a:1", "r2")); self.assertFalse(s.knows("a:2", "r1")); self.assertNotEqual(match.rules(P), match.rules(dict(P, also_titles=["x"])))
class Refused(unittest.TestCase):
    def test_other_ways_to_write_it(self):
        from jobpilot.forms import shorter
        self.assertEqual([shorter(*x) for x in (("What is the expected CTC?", "12LPA"), ("Expected CTC", "1200000"), ("Expected CTC", "12"), ("Do you know Splunk?", "No, but I have used ELK"), ("Notice period", "Immediately"), ("Why us?", "Because"), ("Do you?", "No"), ("Any experience with Splunk?", "No"))],
                         ["1200000", "12", None, "No", "0", None, None, "0"])
    def test_linkedin_choices_and_bare_agreement(self):
        from playwright.sync_api import sync_playwright
        from jobpilot import forms
        one = lambda w: f'<div role=radio aria-label="Night shift?"><input type=radio name=n><label></label><p>{w}</p></div>'
        page = f"""<form><div><p>Night shift?*</p><fieldset role=radiogroup>{one('Yes')}{one('No')}</fieldset></div>
          <div><label for=c>Expected CTC*</label><input id=c value="12LPA"><div>Invalid input</div><div>5/20</div></div>
          <div><div>Acme Privacy Policy*</div><label><input type=checkbox required>I Agree</label></div></form>"""
        with sync_playwright() as pw:
            b = pw.chromium.launch(channel="chrome", headless=True); g = b.new_page(); g.set_content(page)
            f = {x["label"].strip("*"): x for x in g.locator("form").evaluate(forms.SCAN)}; b.close()
        self.assertEqual((f["Night shift?"]["options"], f["Night shift?"]["required"]), (["Yes", "No"], True)); self.assertEqual((f["Expected CTC"]["bad"], f["Expected CTC"]["max"]), (True, 20)); self.assertIn("Acme Privacy Policy", f)
class LinkedInStep(unittest.TestCase):
    def test_uploads_the_made_resume_and_clicks_drawn_choices(self):
        import pathlib, tempfile
        from playwright.sync_api import sync_playwright
        from jobpilot import forms
        made = pathlib.Path(tempfile.mkdtemp()) / "Asha_Resume_Acme.pdf"; made.write_bytes(b"%PDF-1.4")
        page = """<div id=r><div id=l><div><input type=radio name=cv checked><p>old.pdf</p></div></div><button onclick="const i=document.createElement('input');i.type='file';i.onchange=()=>{const d=document.createElement('div');d.innerHTML='<input type=radio name=cv checked><p>'+i.files[0].name+'</p>';l.prepend(d)};i.click()">Upload resume</button>
          <p>Night shift?*</p><div role=radiogroup>""" + "".join(f"""<div role=radio aria-label="Comfortable with night shift?" aria-checked=false onclick="this.setAttribute('aria-checked','true')"><input type=radio name=n onclick="event.preventDefault()"><label></label><p>{w}</p></div>""" for w in ("Yes", "No")) + "</div></div>"
        with sync_playwright() as pw:
            b = pw.chromium.launch(channel="chrome", headless=True); g = b.new_page(); g.set_content(page); s = Store()
            used, missing = forms.fill(g, g.locator("#r"), J(), dict(P, shifts_ok="yes"), {}, dict(resume=str(made), letter="", text=""), s); on = g.locator("[role=radio]").first.get_attribute("aria-checked"); b.close(); s.db.close()
        self.assertEqual((used.get("resume"), missing, on), (str(made), [], "true")); self.assertEqual(used["Comfortable with night shift?"][0], "Yes")
class LinkedInOther(unittest.TestCase):
    def test_second_version_of_the_same_question(self):
        from playwright.sync_api import sync_playwright
        from jobpilot import forms
        page = "<div id=r><p>Night shift?*</p><fieldset role=radiogroup>" + "".join(f'<div><div><input type=radio name=n id=n{w} aria-label="Comfortable with night shift?"><label for=n{w}></label></div><div><p>{w}</p></div></div>' for w in ("Yes", "No")) + "</fieldset><p>Cloud?</p><label><input type=radio name=c>AWS</label><label><input type=radio name=c>Azure</label></div>"
        with sync_playwright() as pw:
            b = pw.chromium.launch(channel="chrome", headless=True); g = b.new_page(); g.set_content(page); s = Store()
            plain = [f for f in g.locator("#r").evaluate(forms.SCAN) if f["options"] == ["AWS", "Azure"]]
            used, missing = forms.fill(g, g.locator("#r"), J(), dict(P, shifts_ok="yes"), {}, dict(resume="", letter="", text=""), s); on = g.locator("#nYes").is_checked(); b.close(); s.db.close()
        self.assertEqual((used.get("Comfortable with night shift?"), missing, on, len(plain)), (["Yes", "setup"], [], True, 1))
class Draft(unittest.TestCase):
    def test_answers_kept_in_a_draft_are_shown(self):
        from playwright.sync_api import sync_playwright
        from jobpilot import forms
        q = "Will you consent to a background check? " + "Long text. " * 50 + "*"
        with sync_playwright() as pw:
            b = pw.chromium.launch(channel="chrome", headless=True); g = b.new_page(); g.set_content(f"<div id=r><div><p>{q}</p><button aria-haspopup=listbox>Yes</button></div></div>"); s = Store()
            used, missing = forms.fill(g, g.locator("#r"), J(), P, {}, dict(resume="", letter="", text=""), s); b.close(); s.db.close()
        self.assertEqual(([v for k, v in used.items() if "background check" in k], missing), ([["Yes", "site"]], []))
class Gaps(unittest.TestCase):
    def test_years_in_title_and_guards(self):
        q = dict(P, also_titles=["security"])
        self.assertEqual(match.check(J("Cyber Security Specialist (6- 10 Years)"), q)[1], "asks for 6 years"); self.assertIsNotNone(match.check(J("Security Analyst (0-2 Years)"), q)[0])
        self.assertEqual(match.check(J("Security Professional", "Guard the gate and check visitors. " * 20), q)[1], "not computer security")
    def test_needing_a_permit_is_not_having_one(self):
        from jobpilot import forms
        q = dict(P, work_authorized="yes", needs_sponsorship="no", city="Pune", state="Maharashtra")
        need = "Do you, now or in the future, require a work permit, visa, or additional right to work support for the country where you are applying to work?"
        self.assertEqual([forms.from_profile(x, q) for x in (need, "Do you have the legal right to work in the country where you are applying to work?", "Do you need a visa?", "Will you require sponsorship?", "Are you authorized to work in India?")], ["no", "yes", "no", "no", "yes"])
        self.assertEqual(forms.from_profile("In what city and state is your primary residence? (e.g. San Jose, CA)", q), "Pune, Maharashtra")
    def test_years_never_exceed_the_total(self):
        from jobpilot import forms
        f = dict(label="How many years of hands-on experience do you have with Splunk?", kind="text", required=True); old = tailor.years_of; self.addCleanup(setattr, tailor, "years_of", old); tailor.years_of = lambda *a: 5
        self.assertEqual([forms.resolve(f, J(), dict(P, years_experience=y), {}, "")[0] for y in ("0", "2")], ["0", "2"])
    def test_office_and_shifts(self):
        from jobpilot import forms
        ask = ("Are you comfortable working in Night Shift?", "Are you willing to work in shift 1230-2130 Hrs?", "Are you comfortable working from our Pune office (Work From Office)?", "Are you willing to work from office? Our office is located in Gurgaon")
        self.assertEqual([forms.from_profile(x, dict(P, onsite_ok="yes", shifts_ok="no")) for x in ask], ["no", "no", "yes", "yes"]); self.assertEqual([forms.from_profile(x, P) for x in ask], [None] * 4)
    def test_current_employee(self):
        from jobpilot import forms
        self.assertEqual(forms.employer_question("Are you a current employee of Acme Trials (if so, please apply through our internal site)?", dict(P, past_employers="Foo"), "Acme Trials"), "No")
    def test_wished_title_with_an_empty_posting(self): self.assertIsNotNone(match.check(J("Security Analyst", "We are originals. " * 40), dict(P, roles=["Security Analyst"], also_titles=["security"]))[0])
    def test_pay_and_moving(self):
        from jobpilot import forms
        q = dict(P, current_salary="0", expected_salary="9 LPA", relocate="yes")
        self.assertEqual([forms.from_profile(x, q) for x in ("What's your current fixed CTC? Add bonus", "What's your expected fixed CTC?", "Ready to relocate to Bangalore in the next 2-3 months?")], ["0", "9 LPA", "yes"])
class Wide(unittest.TestCase):
    def test_years_in_words(self): self.assertEqual(match.years_needed("Three plus years of experience in security"), 3); self.assertEqual(match.years_needed("one to two years of experience"), 1)
    def test_also_and_exclude(self):
        q = dict(P, also_titles=["cyber"], exclude=["cctv"])
        self.assertIsNotNone(match.check(J(title="Cyber Risk Associate"), q)[0]); self.assertEqual(match.check(J(title="Cyber Risk Associate"), P)[1], "different role")
        self.assertIn("cctv", match.check(J(title="Cyber Associate", description="Watch CCTV. CCTV monitoring"), q)[1])
class Reword(unittest.TestCase):
    RAW = "Asha GIAC GCIH Dev Python SQL. Monitored logs with Splunk. Wrote 3 reports"
    def go(self, text, fail=(), summary="Security analyst skilled in Python."):
        old = tailor.ask_model; self.addCleanup(setattr, tailor, "ask_model", old); self.addCleanup((config.DATA / "resume.json").unlink, missing_ok=True)
        (config.DATA / "resume.json").write_text(json.dumps(dict(name="Asha", summary="Old", skills=["Python", "SQL"], certifications=["GIAC GCIH"], experience=[dict(title="Dev", company="B", bullets=["Monitored logs with Splunk", "Wrote 3 reports"])], projects=[])))
        tailor.ask_model = lambda q: dict(fail=list(fail)) if "<lines>" in q else dict(summary=summary, bullets=[[dict(i=1, text="Wrote 3 reports"), dict(i=0, text=text)]], letter="")
        return tailor.tailor(J(), P)[0]
    def test_rewording_is_kept(self): r = self.go("Performed log monitoring in Splunk"); self.assertEqual(r["experience"][0]["bullets"], ["Wrote 3 reports", "Performed log monitoring in Splunk"]); self.assertIn("Python", r["summary"])
    def test_new_tool_or_number_is_refused(self):
        for bad in ("Monitored logs with Splunk and QRadar", "Monitored 500 logs with Splunk"): self.assertIn("Monitored logs with Splunk", self.go(bad)["experience"][0]["bullets"])
    def test_second_reading_can_refuse(self): self.assertIn("Monitored logs with Splunk", self.go("Led a team monitoring logs with Splunk", fail=[0])["experience"][0]["bullets"])
    def test_files_go_after_sending_and_original_stays(self):
        from jobpilot import __main__ as app; from jobpilot.store import Store
        s = Store(); own = config.DATA / "own.pdf"; own.write_text("x")
        for i, st in (("sent-0001", "applied"), ("wait-0002", "unconfirmed")):
            s.add(dict(id=i, site="lever", company="C" + i, title="t", location="", url="u", apply_url="u", description="", posted=0, score=1, status="queued", reason="")); s.set(i, status=st)
            d = tailor.folder_of(s.get(i)); d.mkdir(parents=True, exist_ok=True); (d / "Resume.pdf").write_text("x")
        app.tidy(s); self.assertFalse(tailor.folder_of(s.get("sent-0001")).exists()); self.assertTrue(tailor.folder_of(s.get("wait-0002")).exists()); self.assertTrue(own.exists()); s.db.close()
class Schools(unittest.TestCase):
    O = ["Associates", "Bachelors", "Certification", "High School Certificate", "Masters", "Postgraduate Diploma", "Undergraduate"]
    def test_degree_follows_the_school_and_is_never_raised(self):
        from jobpilot import forms
        p = {"education": [dict(school="Example Institute", degree="Undergraduate Certificate in Security", field="Security"), dict(school="Example University", degree="Bachelor of Technology", field="Computer Science")]}
        self.assertEqual([forms.education("Degree", x, self.O, p) for x in ("Example Institute (EI)", "Example University", "Other")], ["Certification", "Bachelors", None])
    def test_source_and_device(self):
        from jobpilot import forms
        self.assertEqual(forms.heard("How Did You Hear About Us?", ["Job Board or Online Posting", "Social Media"], {"heard_from": "LinkedIn"}), "Job Board or Online Posting")
        self.assertEqual(forms.pick("Mobile", ["Cell / Mobile", "Fax"]), "Cell / Mobile"); self.assertIsNone(forms.pick("Male", ["Female"]))
if __name__ == "__main__": unittest.main()

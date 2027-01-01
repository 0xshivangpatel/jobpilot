import json, time, unittest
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

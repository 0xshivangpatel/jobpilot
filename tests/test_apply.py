"""Full runs in a real Chrome against the practice sites."""
import json, time, unittest
from tests.base import P
from tests import site
from jobpilot import __main__ as app, config, sources
from jobpilot.store import Store
URL = site.start()
def job(path, where="lever"): return dict(id=f"{where}:{path}", site=where, company=path, title="Software Engineer", location="Pune, India", url=URL + path, apply_url=URL + path, description="", posted=time.time() - 3600, workplace="", employment="")
class Apply(unittest.TestCase):
    def go(self, jobs, **over):
        if getattr(self, "store", None): self.store.db.close()
        for f in config.DATA.glob("jobs.db*"): f.unlink()
        site.SENT.clear(); p = dict(P, **over); store = Store(); self.addCleanup(store.db.close); sources.boards = lambda c: (jobs, []); app.sites = lambda p: []
        app.run(p, store); r = {j["id"]: (store.get(j["id"])["status"], store.get(j["id"])["reason"]) for j in jobs}; self.p, self.store = p, store
        return r
    def sent(self, path): return next(dict(s, data=dict(map(tuple, s["data"]))) for s in site.SENT if s["path"] == path)
class Auto(Apply):
    def test_company_forms(self):
        r = self.go([job("/gh"), job("/lever"), job("/ashby")]); self.assertEqual({v[0] for v in r.values()}, {"applied"}, r); self.assertEqual(len(site.SENT), 3)
        g = self.sent("/gh"); self.assertEqual(g["data"]["first_name"], "Asha"); self.assertEqual(g["data"]["resume"], "cv.pdf"); self.assertEqual(g["combo"], ["30 days", "Yes"])
        l = self.sent("/lever")["data"]; self.assertEqual((l["name"], l["resume"], l["us"], l["gdpr"]), ("Asha Rao", "cv.pdf", "", True))
        a = self.sent("/ashby"); self.assertEqual((a["data"]["_systemfield_resume"], a["pressed"]), ("cv.pdf", ["No"]))
        app.run(self.p, self.store); self.assertEqual(len(site.SENT), 3, "must never apply twice")
class Stops(Apply):
    def test_hands_over(self):
        r = self.go([job("/captcha"), job("/account"), job("/already"), job("/noconfirm"), job("/code")])
        self.assertIn("CAPTCHA", r["lever:/captcha"][1]); self.assertIn("account", r["lever:/account"][1]); self.assertEqual(r["lever:/already"][0], "skipped"); self.assertEqual(r["lever:/noconfirm"][0], "unconfirmed"); self.assertEqual([s["path"] for s in site.SENT], ["/noconfirm"]); self.assertEqual(r["lever:/code"][0], "needs_you"); self.assertIn("emailed you a code", r["lever:/code"][1])
class Modes(Apply):
    def test_practice_sends_nothing(self):
        r = self.go([job("/gh")], live=False); self.assertEqual(r["lever:/gh"][0], "practiced"); self.assertEqual(site.SENT, [])
    def test_question_then_resume(self):
        r = self.go([job("/gh-question")]); self.assertEqual(r["lever:/gh-question"][0], "needs_you"); self.assertEqual(site.SENT, [])
        app.answer(self.store, ask=lambda _: "2"); app.run(self.p, self.store)
        self.assertEqual(self.store.get("lever:/gh-question")["status"], "applied"); self.assertEqual(self.sent("/gh-question")["combo"], ["30 days", "Yes", "No"])
    def test_daily_limit(self):
        r = self.go([job("/gh"), job("/lever")], daily_limit=1); self.assertEqual(len(site.SENT), 1)
class OneClick(Apply):
    def test_linkedin_waits_for_the_click(self):
        seen = {}; real = app.watch
        def user(page, j, store, text):
            page.wait_for_timeout(1500); self.assertFalse(app.apply.confirmed(page, app.apply.thanks(page))); seen.update(before=len(site.SENT), status=store.get(j["id"])["status"], phone=page.locator("#m").input_value(), pay=page.locator("#y").input_value())
            page.evaluate("setTimeout(()=>go.click(),1500)"); real(page, j, store, text)
        app.watch = user; self.addCleanup(setattr, app, "watch", real)
        r = self.go([job("/easy", "linkedin")], modes={"linkedin": "auto"})  # even if the setting is changed
        self.assertEqual(seen, dict(before=0, status="ready", phone="0000000000", pay="800000")); self.assertEqual(r["linkedin:/easy"][0], "applied"); self.assertEqual((self.sent("/easy")["data"]["file"], self.sent("/easy")["data"]["fo"]), ("cv.pdf", False))
if __name__ == "__main__": unittest.main()

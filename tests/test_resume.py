"""Runs cut short by sleep, sign-out or a crash."""
import time, unittest
from tests.base import P
from jobpilot import __main__ as app, config, phone
from jobpilot.store import Store
class Resume(unittest.TestCase):
    def setUp(self):
        for n in ("away.yaml", "state.yaml", "jobs.db"): (config.DATA / n).unlink(missing_ok=True)
        config.save("profile.yaml", P); self.runs, self.notes = [], []
        for n in ("run", "online", "awake_seconds"): self.addCleanup(setattr, app, n, getattr(app, n))
        app.online = lambda: True; app.run = lambda p, s, away: self.runs.append(1)
    def go(self): app.due_run(4, self.notes.append)
    def add(self, id, **k):
        s = Store(); s.add(dict(id=id, site="linkedin", company=id, title="t", location="", url="u", apply_url="u", description="", posted=0, score=1, status="queued", reason="")); k and s.set(id, **k); s.db.close()
    def status(self, id): s = Store(); r = s.get(id)["status"]; s.db.close(); return r
    def test_finished_run_waits_for_the_next_slot(self): self.go(); self.go(); self.assertEqual(len(self.runs), 1)
    def test_overdue_after_sleep(self): config.save("away.yaml", {"last": time.time() - 5 * 3600}); self.go(); self.assertEqual(len(self.runs), 1)
    def test_cut_short_runs_again_but_not_forever(self):
        def crash(p, s, away): self.runs.append(1); raise RuntimeError
        app.run = crash
        for _ in range(6):
            try: self.go()
            except RuntimeError: pass
        self.assertEqual(len(self.runs), 3)
    def test_sleep_during_run(self):
        slept = [0]; app.awake_seconds = lambda: time.time() - slept[0]; config.save("state.yaml", {"last_search": 5})
        self.add("old", status="needs_you", reason="page problem: x"); self.add("new")
        def nap(p, s, away): self.runs.append(1); slept[0] += 3600; config.save("state.yaml", {"last_search": 9}); s.set("new", status="needs_you", reason="page problem: net")
        app.run = nap; self.go(); self.assertEqual(config.load("state.yaml", {})["last_search"], 5); self.assertEqual((self.status("new"), self.status("old")), ("queued", "needs_you"))
        app.run = lambda p, s, away: self.runs.append(1); self.go(); self.go(); self.assertEqual(len(self.runs), 2)
    def test_waits_for_network(self): app.online = lambda: False; self.go(); self.assertEqual(self.runs, []); app.online = lambda: True; self.go(); self.assertEqual(len(self.runs), 1)
    def test_recover(self):
        w = "waiting for your approval on the phone"; self.add("lost", status="ready", reason=w); self.add("open", status="ready", reason=w); self.add("sent", status="submitting", applied_at=time.time() - 999)
        s = Store(); phone.remember(s, "job", "open", 1, {}, "k"); self.assertTrue(app.recover(s)); s.db.close()
        self.assertEqual([self.status(x) for x in ("lost", "open", "sent")], ["queued", "ready", "unconfirmed"])
class Held(Resume):
    def test_starts_when_claude_signs_in(self):
        from jobpilot import tailor
        old = tailor.signed_in, app._looked; self.addCleanup(lambda: (setattr(tailor, "signed_in", old[0]), setattr(app, "_looked", old[1])))
        config.save("away.yaml", {"last": time.time(), "held": True}); app._looked = 0; tailor.signed_in = lambda: False; self.go(); self.assertEqual(self.runs, [])
        app._looked = 0; tailor.signed_in = lambda: True; self.go(); self.assertEqual(len(self.runs), 1)
if __name__ == "__main__": unittest.main()

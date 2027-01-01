"""Phone approval against a pretend Telegram on this computer."""
import json, os, threading, unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from tests.test_apply import Apply, job, site
from jobpilot import __main__ as app, config, phone
OUT, IN, BUSY = [], [], []
class T(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        b = json.loads(self.rfile.read(int(self.headers["Content-Length"]))); m = self.path.split("/")[-1]; r = True
        if m == "getMe": r = {"username": "practice_bot"}
        if m == "sendMessage": OUT.append(b); r = {"message_id": len(OUT)}
        if m == "getUpdates": r = [u for u in IN if u["update_id"] >= b["offset"]]
        if m == "getUpdates" and BUSY: BUSY.pop(); self.send_response(409); self.send_header("Content-Length", "0"); self.end_headers(); return
        d = json.dumps({"ok": True, "result": r}).encode(); self.send_response(200); self.send_header("Content-Length", str(len(d))); self.end_headers(); self.wfile.write(d)
S = ThreadingHTTPServer(("127.0.0.1", 0), T); threading.Thread(target=S.serve_forever, daemon=True).start()
phone.API = f"http://127.0.0.1:{S.server_port}"
N = [0]
def came(**k): N[0] += 1; IN.append(dict(update_id=N[0], **k))
def tap(msg, i, who=7): came(callback_query=dict(id="1", data=msg["reply_markup"]["inline_keyboard"][i // 2 if len(msg["reply_markup"]["inline_keyboard"]) > 1 else 0][i if len(msg["reply_markup"]["inline_keyboard"]) == 1 else 0]["callback_data"], message=dict(chat=dict(id=who)), **{"from": dict(id=who)}))
def listen(s): phone.listen(s, app.send_approved, wait=0)
class Phone(Apply):
    def setUp(self):
        OUT.clear(); IN.clear(); N[0] = 0
        for f in config.DATA.glob("answers.yaml"): f.unlink()
        config.save("phone.yaml", dict(token="t", chat=7, offset=0)); real = app.run
        app.run = lambda p, s: real(p, s, away=True); self.addCleanup(setattr, app, "run", real)
        self.addCleanup(lambda: (config.DATA / "phone.yaml").unlink())
    def start(self, path, where="linkedin"):
        r = self.go([job(path, where)]); config.save("profile.yaml", self.p); return r[f"{where}:{path}"]
    def offers(self): return [m for m in OUT if "Send application" in json.dumps(m)]
    def test_send_only_after_tap(self):
        self.assertEqual(self.start("/easy")[0], "ready"); self.assertEqual(site.SENT, []); o = self.offers()[0]; self.assertIn("800000", o["text"])
        tap(o, 0, who=99); listen(self.store); self.assertEqual(site.SENT, [], "a stranger must not be able to approve")
        tap(o, 0); listen(self.store); self.assertEqual(len(site.SENT), 1); self.assertEqual(self.store.get("linkedin:/easy")["status"], "applied"); self.assertIn("Sent:", OUT[-1]["text"])
        tap(o, 0); listen(self.store); self.assertEqual(len(site.SENT), 1, "a second tap must not send again")
    def test_changed_form_is_not_sent(self):
        self.start("/easy"); self.p["expected_salary"] = "900000"; config.save("profile.yaml", self.p); tap(self.offers()[0], 0); listen(self.store)
        self.assertEqual(site.SENT, []); self.assertIn("changed", OUT[-1]["text"])
class PhoneMore(Phone):
    test_send_only_after_tap = test_changed_form_is_not_sent = None
    def test_skip(self):
        self.start("/easy"); tap(self.offers()[0], 1); listen(self.store); self.assertEqual((site.SENT, self.store.get("linkedin:/easy")["status"]), ([], "skipped"))
    def test_question_answered_by_phone(self):
        self.assertEqual(self.start("/gh-question", "lever")[0], "needs_you"); self.assertFalse([m for m in OUT if "relative" in m["text"] and "reply_markup" in m], "off unless asked for")
        self.p["phone_questions"] = "yes"; config.save("profile.yaml", self.p); app.run(self.p, self.store); q = next(m for m in OUT if "relative" in m["text"] and "reply_markup" in m)
        tap(q, 2); listen(self.store); app.run(self.p, self.store); self.assertEqual(self.store.get("lever:/gh-question")["status"], "applied"); self.assertEqual(self.sent("/gh-question")["combo"][-1], "No")
    def test_pairing_needs_the_code(self):
        (config.DATA / "phone.yaml").write_text(""); came(message=dict(text="hello", chat=dict(id=5, type="private"))); phone.pair(ask=lambda _: "t", tries=1); self.assertFalse(phone.ready())
    def test_pairing_survives_a_busy_bot(self):
        (config.DATA / "phone.yaml").write_text(""); BUSY.append(1); real = phone.secrets.randbelow; self.addCleanup(setattr, phone.secrets, "randbelow", real); phone.secrets.randbelow = lambda n: 123456
        came(message=dict(text="123456", chat=dict(id=5, type="private"))); self.assertTrue(phone.pair(ask=lambda _: "t", tries=2, pause=0)); self.assertEqual(phone.settings()["chat"], 5)
if __name__ == "__main__": unittest.main()

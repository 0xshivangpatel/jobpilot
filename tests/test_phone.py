"""Phone approval against a pretend Telegram on this computer."""
import json, os, threading, time, unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from tests.test_apply import Apply, job, site
from jobpilot import __main__ as app, config, phone
OUT, IN, BUSY, EDITS, SAID, DOWN = [], [], [], [], [], set()
class T(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        b = json.loads(self.rfile.read(int(self.headers["Content-Length"]))); m = self.path.split("/")[-1]; r = True
        if m == "editMessageReplyMarkup": EDITS.append(b["reply_markup"]["inline_keyboard"][0][0]["text"])
        if m == "answerCallbackQuery": SAID.append(b["text"])
        if m in DOWN: self.send_response(502); self.send_header("Content-Length", "0"); self.end_headers(); return
        if m == "getMe": r = {"username": "practice_bot"}
        if m == "sendMessage": OUT.append(b); r = {"message_id": len(OUT)}
        if m == "getUpdates": r = [u for u in IN if u["update_id"] >= b["offset"]]
        if m == "getUpdates" and BUSY: BUSY.pop(); self.send_response(409); self.send_header("Content-Length", "0"); self.end_headers(); return
        d = json.dumps({"ok": True, "result": r}).encode(); self.send_response(200); self.send_header("Content-Length", str(len(d))); self.end_headers(); self.wfile.write(d)
S = ThreadingHTTPServer(("127.0.0.1", 0), T); threading.Thread(target=S.serve_forever, daemon=True).start()
phone.PAUSES = (0,)
phone.API = f"http://127.0.0.1:{S.server_port}"
N = [0]
def came(**k): N[0] += 1; IN.append(dict(update_id=N[0], **k))
def tap(msg, i, who=7): came(callback_query=dict(id="1", data=msg["reply_markup"]["inline_keyboard"][i // 2 if len(msg["reply_markup"]["inline_keyboard"]) > 1 else 0][i if len(msg["reply_markup"]["inline_keyboard"]) == 1 else 0]["callback_data"], message=dict(chat=dict(id=who)), **{"from": dict(id=who)}))
def listen(s): phone.listen(s, app.send_approved, wait=0)
class Phone(Apply):
    def setUp(self):
        OUT.clear(); IN.clear(); EDITS.clear(); SAID.clear(); DOWN.clear(); N[0] = 0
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
        tap(o, 0); listen(self.store); self.assertEqual(len(site.SENT), 1, OUT[-1]["text"]); self.assertEqual(self.store.get("linkedin:/easy")["status"], "applied"); self.assertIn("Sent:", OUT[-1]["text"])
        tap(o, 0); listen(self.store); self.assertEqual(len(site.SENT), 1, "a second tap must not send again")
    def test_changed_form_is_not_sent(self):
        self.start("/easy"); self.p["expected_salary"] = "900000"; config.save("profile.yaml", self.p); tap(self.offers()[0], 0); listen(self.store)
        self.assertEqual(site.SENT, []); self.assertIn("changed", OUT[-1]["text"]); self.assertIn("900000", OUT[-1]["text"]); self.assertEqual(len(self.offers()), 2)
        tap(self.offers()[1], 0); listen(self.store); self.assertEqual(len(site.SENT), 1)
class PhoneMore(Phone):
    test_send_only_after_tap = test_changed_form_is_not_sent = None
    def test_tap_during_a_run_is_answered_and_kept(self):
        self.start("/easy"); o = self.offers()[0]; tap(o, 0); phone.listen(self.store, wait=0)  # the listener, while the browser is busy
        self.assertEqual((site.SENT, len(phone.approved(self.store)), EDITS[-1]), ([], 1, "Approved, sending soon")); self.assertIn("Got it", SAID[-1]); app.recover(self.store)
        tap(o, 0); phone.listen(self.store, wait=0); self.assertIn("waiting its turn", SAID[-1]); self.assertEqual(self.store.get("linkedin:/easy")["status"], "ready")
        app.send_waiting(self.store); app.send_waiting(self.store); self.assertEqual((len(site.SENT), EDITS[-1]), (1, "Sent")); tap(o, 0); phone.listen(self.store, wait=0); self.assertEqual(SAID[-1], "Already sent.")
    def test_browser_trouble_keeps_the_approval(self):
        self.start("/easy"); tap(self.offers()[0], 0); phone.listen(self.store, wait=0); tries = []
        def broken(*a): tries.append(1); raise SystemExit("Could not open Chrome")
        for _ in range(2):
            with self.assertRaises(SystemExit): phone.send_all(self.store, broken)
        self.assertEqual((len(phone.approved(self.store)), site.SENT), (1, [])); phone.send_all(self.store, broken); phone.send_all(self.store, broken)
        self.assertEqual((len(tries), self.store.get("linkedin:/easy")["status"]), (3, "queued")); self.assertIn("offer it again", OUT[-1]["text"])
class PhoneLost(Phone):
    test_send_only_after_tap = test_changed_form_is_not_sent = None
    def test_offer_that_cannot_be_delivered_is_kept(self):
        DOWN.add("sendMessage"); self.assertEqual(self.start("/easy")[0], "queued"); self.assertEqual(phone.waiting(self.store, "job"), [])
    def test_lost_connection_does_not_lose_the_tap(self):
        self.start("/easy"); tap(self.offers()[0], 0); DOWN.update(("sendMessage", "answerCallbackQuery", "editMessageReplyMarkup")); listen(self.store); self.assertEqual(len(site.SENT), 1)
class PhoneRest(Phone):
    test_send_only_after_tap = test_changed_form_is_not_sent = None
    def test_practice_mode_offers_every_site(self):
        over = self.go([job("/gh", "greenhouse")], live=False); self.assertEqual((over["greenhouse:/gh"][0], site.SENT, len(self.offers())), ("ready", [], 1))
    def test_linkedin_limit_leaves_room_for_other_sites(self):
        jobs = [dict(job("/easy", "linkedin"), id=f"linkedin:{i}", company=f"C{i}", title=f"Junior Software Engineer {'abcdefghijklmnopqrst'[i]}") for i in range(20)] + [job("/gh", "greenhouse")]
        r = self.go(jobs, live=False, linkedin_daily_limit=0); self.assertEqual(r["greenhouse:/gh"][0], "ready"); self.assertEqual(len(self.offers()), 1)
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
class PhoneCode(Phone):
    test_send_only_after_tap = test_changed_form_is_not_sent = None
    def reply(self, *texts):
        """A person who answers each request for a code."""
        def watch():
            seen = 0
            for text in texts:
                for _ in range(900):
                    asks = [i for i, m in enumerate(OUT) if "emailed you a code" in m["text"]]
                    if len(asks) > seen: break
                    time.sleep(0.1)
                seen += 1; came(message=dict(text=text, chat=dict(id=7, type="private")))
        threading.Thread(target=watch, daemon=True).start()
    def test_code_after_sending(self):
        self.start("/code", "linkedin"); self.reply("1111", "48 21"); tap(self.offers()[0], 0); listen(self.store)
        self.assertEqual(([s["path"] for s in site.SENT], self.store.get("linkedin:/code")["status"]), (["/code"], "applied")); self.assertTrue([m for m in OUT if "not accepted" in m["text"]])
        self.assertNotIn("4821", "".join(map(str, map(tuple, self.store.db.execute("SELECT * FROM jobs").fetchall() + self.store.db.execute("SELECT * FROM phone").fetchall()))) + (config.DATA / "phone.yaml").read_text())
class PhoneCodeMore(PhoneCode):
    test_code_after_sending = None
    def test_code_before_the_form(self):
        self.reply("77AB12"); self.assertEqual(self.start("/codefirst")[0], "ready"); self.assertNotIn("77AB12", self.store.get("linkedin:/codefirst")["answers"])
    def test_no_code_is_offered_again(self):
        real = phone.ask_code; self.addCleanup(setattr, phone, "ask_code", real); phone.ask_code = lambda *a, **k: real(*a, **k, wait=1)
        self.start("/code"); tap(self.offers()[0], 0); listen(self.store); self.assertEqual((site.SENT, self.store.get("linkedin:/code")["status"]), ([], "queued")); self.assertIn("offer it again", OUT[-1]["text"])
    def test_page_that_hangs_is_tried_again(self):
        real = app.apply.walk; self.addCleanup(setattr, app.apply, "walk", real); n = []
        def walk(*a): n.append(1); raise app.BrowserError("Locator.click: Timeout 30000ms exceeded.")
        app.apply.walk = walk; self.assertEqual(self.start("/easy")[0], "queued"); app.run(self.p, self.store); self.assertEqual(OUT, [], "no technical errors on the phone")
        app.run(self.p, self.store); r = self.store.get("linkedin:/easy"); self.assertEqual((r["status"], len(n)), ("needs_you", 6)); self.assertNotIn("Timeout", OUT[-1]["text"])
class PhoneAll(Phone):
    test_send_only_after_tap = test_changed_form_is_not_sent = None
    def test_send_all_covers_only_what_it_lists(self):
        self.go([]); config.save("profile.yaml", self.p); s = self.store; hear = lambda: phone.listen(s, wait=0); going = lambda: [r["ref"] for r in phone.approved(s)]
        def offer(i): s.add(dict(job("/easy", "linkedin"), id=f"j{i}", company=f"C{i}", title=f"Engineer {'abcd'[i]}", score=1, status="queued", reason="")); s.set(f"j{i}", status="ready"); phone.offer(s, s.get(f"j{i}"), {}, "", "1 h ago")
        for i in range(3): offer(i)
        tap(self.offers()[2], 1); hear(); OUT.clear(); app.run(self.p, s); note = OUT[-1]; self.assertEqual(note["reply_markup"]["inline_keyboard"][0][0]["text"], "Send all 2"); self.assertNotIn("C2", note["text"])
        offer(3)  # after the list was made
        def press(who): came(callback_query=dict(id="1", data=note["reply_markup"]["inline_keyboard"][0][0]["callback_data"], message=dict(chat=dict(id=who)), **{"from": dict(id=who)})); hear()
        press(99); self.assertEqual(going(), [], "a stranger must not be able to approve"); press(7); self.assertEqual(going(), ["j0", "j1"]); press(7); self.assertEqual(SAID[-1], "Already done.")
        came(message=dict(text="Send all", chat=dict(id=7, type="private"))); hear(); self.assertIn("C3", OUT[-1]["text"]); self.assertEqual(going(), ["j0", "j1"], "writing it only shows the list")
        phone.close(s, phone.waiting(s, "job")[0]["key"]); came(message=dict(text="send all", chat=dict(id=7, type="private"))); hear(); self.assertIn("Nothing is waiting", OUT[-1]["text"])
if __name__ == "__main__": unittest.main()

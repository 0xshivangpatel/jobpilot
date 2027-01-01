"""Approve applications and answer questions from Telegram. Only the one paired chat is ever listened to."""
import getpass, json, os, re, secrets, time, urllib.request
from . import config
from .store import norm

API = os.environ.get("JOBPILOT_TELEGRAM", "https://api.telegram.org")
class Offline(Exception): pass
PAUSES = (3, 10, 30)

def settings(): return config.load("phone.yaml", {})
def ready(): return bool(settings().get("chat"))

def call(method, token=None, wait=0, **body):
    token = token or settings()["token"]
    req = urllib.request.Request(f"{API}/bot{token}/{method}", json.dumps(body).encode(), {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20 + wait) as r: return json.load(r)["result"]
    except (OSError, ValueError, KeyError) as e: raise Offline(f"{method}: {type(e).__name__} {getattr(e, 'code', '')}") from None  # never print the address: it holds the token

def say(text, buttons=None, reply=False):
    body = dict(chat_id=settings()["chat"], text=text[:4000], link_preview_options={"is_disabled": True})
    if buttons: body["reply_markup"] = {"inline_keyboard": buttons}
    elif reply: body["reply_markup"] = {"force_reply": True}
    for pause in (*PAUSES, None):  # ride out a short loss of connection
        try: return call("sendMessage", **body)["message_id"]
        except Offline:
            if pause is None: raise
            time.sleep(pause)

def pair(ask=getpass.getpass, tries=60, pause=5):
    print("1. In Telegram, open @BotFather and send /newbot. It gives you a token.\n2. Paste the token here. It stays in the data folder on this computer and is not shown.")
    token = ask("Token: ").strip()
    try: me = call("getMe", token)
    except Offline: return print("Telegram did not accept that token.")
    code = f"{secrets.randbelow(10**6):06}"; offset, busy = 0, False
    print(f"3. Open @{me['username']} in Telegram and send it this code: {code}")
    for _ in range(tries):
        try: updates = call("getUpdates", token, wait=10, offset=offset, timeout=10)
        except Offline as e:
            if "409" in str(e) and not busy: print("Another program is listening to this bot. Close any other Jobpilot phone window. Still trying..."); busy = True
            time.sleep(pause); continue
        for u in updates:
            offset = u["update_id"] + 1; m = u.get("message") or {}
            if (m.get("text") or "").strip() == code and m["chat"]["type"] == "private":
                config.save("phone.yaml", dict(token=token, chat=m["chat"]["id"], offset=offset))
                say("Connected. I will send applications here for you to approve."); print("Connected."); return True
    print("The bot is still in use by another program. Make a new bot just for Jobpilot with /newbot, then run this again." if busy else "No code arrived. Run this again to retry.")

def table(store): store.db.execute("CREATE TABLE IF NOT EXISTS phone(key TEXT PRIMARY KEY, kind TEXT, ref TEXT, msg INTEGER, data TEXT, state TEXT)"); return store.db
def remember(store, kind, ref, msg, data, key): table(store).execute("INSERT INTO phone VALUES(?,?,?,?,?,'open')", (key, kind, ref, msg, json.dumps(data))); store.db.commit()
def close(store, key): table(store).execute("UPDATE phone SET state='done' WHERE key=?", (key,)); store.db.commit()
def waiting(store, kind): return table(store).execute("SELECT * FROM phone WHERE kind=? AND state='open'", (kind,)).fetchall()

def shown(used):
    """What the person approves: every answer that goes out."""
    return {("Resume on file" if k.lower().count(".pdf") > 1 else k): (os.path.basename(v) if isinstance(v, str) else v[0]) for k, v in used.items() if not k.startswith("_")}

def offer(store, j, used, letter, ago):
    key = secrets.token_hex(6); a = shown(used)
    lines = "\n".join(f"- {k[:90]}: {str(v)[:160]}" for k, v in a.items())
    text = f"{j['title']}\n{j['company']}, {j['location']}\nPosted {ago} on {j['site']}\n{j['url']}\n\nAnswers:\n{lines}"
    if letter: say(f"Cover letter for {j['company']}:\n\n{letter}")
    msg = say(text, [[{"text": "Send application", "callback_data": f"y:{key}"}, {"text": "Skip", "callback_data": f"n:{key}"}]])
    remember(store, "job", j["id"], msg, a, key)

def ask_questions(store):
    asked = {r["ref"] for r in waiting(store, "question")}
    for q in store.questions():
        if q["question"] in asked: continue
        key = secrets.token_hex(6); opts = json.loads(q["options"])
        if 0 < len(opts) <= 8: msg = say(q["question"], [[{"text": o[:60], "callback_data": f"{i}:{key}"}] for i, o in enumerate(opts)])
        else: msg = say(q["question"] + "\n\nReply to this message with your answer. I will reuse it." + ("\nOptions: " + ", ".join(opts)[:1500] if opts else ""), reply=True)
        remember(store, "question", q["question"], msg, opts, key)

def save_answer(store, row, text):
    saved = config.load("answers.yaml", {}); saved[norm(row["ref"])] = text; config.save("answers.yaml", saved)
    store.answered(row["ref"]); close(store, row["key"])

def remind(store):
    """Everything still waiting for a tap, in one message. "Send all" covers exactly the jobs listed in it, never later ones."""
    rows = [(r, store.get(r["ref"])) for r in waiting(store, "job")]; rows = [(r, j) for r, j in rows if j and j["status"] == "ready"][:20]
    old = waiting(store, "all")
    if rows:
        key = secrets.token_hex(6); names = "\n".join(f"{i}. {j['title']}, {j['company']}" for i, (_, j) in enumerate(rows, 1))
        buttons = [[{"text": f"Send {i}. {j['company']}"[:40], "callback_data": f"y:{r['key']}"}, {"text": f"Skip {i}", "callback_data": f"n:{r['key']}"}] for i, (r, j) in enumerate(rows, 1)]
        if len(rows) > 1: buttons.insert(0, [{"text": f"Send all {len(rows)}", "callback_data": f"a:{key}"}])
        msg = say(f"Waiting for your tap:\n\n{names}\n\nThe answers and letter for each are in its own message above.", buttons)
        remember(store, "all", "", msg, [r["key"] for r, _ in rows], key)
    for r in old: close(store, r["key"]); quietly(call, "deleteMessage", chat_id=settings()["chat"], message_id=r["msg"])  # one list at a time
    return bool(rows)

def approved(store): return table(store).execute("SELECT * FROM phone WHERE kind='job' AND state='approved' ORDER BY rowid").fetchall()

def quietly(what, *a, **k):
    """A message that fails to arrive must never undo or hold up what was decided."""
    try: return what(*a, **k)
    except Offline: return None

def label(row, text):
    """Replace the buttons under an offer with what became of it."""
    quietly(call, "editMessageReplyMarkup", chat_id=settings()["chat"], message_id=row["msg"], reply_markup={"inline_keyboard": [[{"text": text[:60], "callback_data": f"s:{row['key']}"}]]})

def so_far(store, row):
    j = store.get(row["ref"]); st = j["status"] if j else ""
    if row["state"] == "approved": return "Approved. It is waiting its turn and goes out within a few minutes."
    return {"applied": "Already sent.", "skipped": "Skipped.", "submitting": "Sending now.", "ready": "Sending now.", "unconfirmed": "Sent, but the site showed no confirmation."}.get(st, f"Not sent. {(j['reason'] if j else '') or 'I will offer it again.'}")[:190]

def listen(store, send_job=None, wait=25):
    """Handle taps and replies once. An approval is written down at once; sending follows when the browser is free."""
    s = settings()
    for u in call("getUpdates", wait=wait, offset=s.get("offset", 0), timeout=wait, allowed_updates=["message", "callback_query"]):
        try: handle(store, s, u)
        finally: s["offset"] = u["update_id"] + 1; config.save("phone.yaml", s)  # after it is written down; seeing it twice does nothing
    if send_job: send_all(store, send_job)

CODES = {}  # codes being waited for right now; kept in memory only, never saved or logged
hearing = False  # True while a listener runs beside the browser
def ask_code(store, company, again=False, wait=600):
    """The site emailed the person a code. They read it and send it here; the form stays open meanwhile. None if nothing came."""
    if not ready(): return None
    key = secrets.token_hex(6)
    try: msg = say(("That code was not accepted. " if again else "") + f"{company} emailed you a code to finish your application. Send me that code here within {wait // 60} minutes. I type it into the form and do not keep it.", reply=True)
    except Offline: return None
    remember(store, "code", company, msg, {}, key); CODES[key] = None; end = time.time() + wait
    try:
        while time.time() < end and not CODES[key]:
            if hearing: time.sleep(0.5)
            else:
                try: listen(store, wait=5)
                except Offline: time.sleep(3)
        if not CODES[key]: quietly(say, f"No code arrived, so I closed the form for {company}.")
        return CODES[key]
    finally: CODES.pop(key, None); close(store, key)

def take_code(store, text, to):
    """True if this message was a code, or meant as one."""
    row = table(store).execute("SELECT * FROM phone WHERE kind='code' AND msg=?", (to,)).fetchone() if to else None
    key = next((k for k, v in CODES.items() if v is None), None); code = re.sub(r"[\s-]", "", text); fits = re.fullmatch(r"[A-Za-z0-9]{4,12}", code)
    if key and fits and (row or re.search(r"\d", code)): CODES[key] = code; quietly(say, "Got it. Entering it now."); return True
    if row: quietly(say, "That does not look like a code. Send only the code itself." if key else "That form has closed, so the code cannot be used any more."); return True
    return False

_failed = {}
def send_all(store, send_job):
    """Send everything approved so far. send_job(job id, approved answers) returns a sentence for the person."""
    for row in approved(store):
        close(store, row["key"])  # first, so a crash can never send twice; the job is then offered again
        label(row, "Sending..."); 
        try: text = send_job(row["ref"], json.loads(row["data"]))
        except (Exception, SystemExit) as e:
            # Stopped before the send button was pressed: keep the approval and try again, three times at most.
            j = store.get(row["ref"]); _failed[row["key"]] = _failed.get(row["key"], 0) + 1
            if j["status"] == "ready" and _failed[row["key"]] < 3:
                table(store).execute("UPDATE phone SET state='approved' WHERE key=?", (row["key"],)); store.db.commit(); label(row, "Approved, sending soon"); raise
            if j["status"] == "ready": store.set(row["ref"], status="queued", reason="")
            text = f"Not sent: {str(e).splitlines()[0][:150] if str(e) else type(e).__name__}. " + ("I will offer it again." if j["status"] == "ready" else "Please check it by hand.")
        label(row, "Sent" if text.startswith("Sent") else "Not sent, see below"); quietly(say, text)

def handle(store, s, u):
    c, m = u.get("callback_query"), u.get("message")
    chat = ((c or {}).get("message") or m or {}).get("chat", {}).get("id")
    if chat != s["chat"] or (c and c["from"]["id"] != s["chat"]): return
    if c:
        what, _, key = (c.get("data") or "").partition(":")
        row = table(store).execute("SELECT * FROM phone WHERE key=?", (key,)).fetchone()
        answer = lambda text: quietly(call, "answerCallbackQuery", callback_query_id=c["id"], text=text)
        if not row: return answer("This one is no longer known.")
        if row["state"] != "open": return answer(so_far(store, row) if row["kind"] == "job" else "Already done.")
        if row["kind"] == "all":
            if what != "a": return
            rows = [r for r in waiting(store, "job") if r["key"] in json.loads(row["data"])]; close(store, key)
            for r in rows: store.db.execute("UPDATE phone SET state='approved' WHERE key=? AND state='open'", (r["key"],))
            store.db.commit(); answer(f"Got it. Sending {len(rows)}, one after another."); label(row, f"Approved {len(rows)}, sending soon")
            for r in rows: label(r, "Approved, sending soon")
        elif row["kind"] == "question":
            opts = json.loads(row["data"]); i = int(what) if what.isdigit() else -1
            if 0 <= i < len(opts): save_answer(store, row, opts[i]); answer("Saved"); label(row, f"Saved: {opts[i]}")
        elif what == "n": close(store, key); store.set(row["ref"], status="skipped", reason="skipped from phone"); answer("Skipped"); label(row, "Skipped")
        elif what == "y":
            store.db.execute("UPDATE phone SET state='approved' WHERE key=? AND state='open'", (key,)); store.db.commit()
            answer("Got it. Sending within a few minutes."); label(row, "Approved, sending soon")
    elif m and m.get("text"):
        to = (m.get("reply_to_message") or {}).get("message_id")
        row = table(store).execute("SELECT * FROM phone WHERE kind='question' AND msg=? AND state='open'", (to,)).fetchone()
        if row: save_answer(store, row, m["text"].strip()); quietly(say, "Saved.")
        elif m["text"].strip().lower() in ("send all", "/send", "/sendall", "waiting", "/waiting"): quietly(remind, store) or quietly(say, "Nothing is waiting for your tap.")
        elif m["text"].strip().lower() in ("status", "/status"):
            from . import dashboard
            quietly(say, dashboard.for_phone(dashboard.counts(store))); quietly(remind, store)
        else: take_code(store, m["text"], to)

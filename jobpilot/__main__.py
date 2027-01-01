"""jobpilot setup | login | find | run | send | answer | status | live | practice | phone | vault | schedule | unschedule"""
import json, os, re, socket, subprocess, sys, threading, time, traceback, webbrowser
from urllib.parse import urlsplit
from contextlib import contextmanager, nullcontext
from playwright.sync_api import sync_playwright, Error as BrowserError
from . import apply, config, dashboard, match, phone, sources, tailor, vault
from .store import Store, norm

HOME = {"linkedin": "https://www.linkedin.com/login", "naukri": "https://www.naukri.com/nlogin/login",
        **{k: v["login"] for k, v in config.PLATFORMS["browser_sites"].items() if v.get("login")}}

@contextmanager
def browser(visible=True):
    """Ordinary Chrome with its own profile folder, so sign-ins last between runs.
    Background runs use the same Chrome with its window placed off the screen."""
    with sync_playwright() as pw:
        try: ctx = pw.chromium.launch_persistent_context(str(config.DATA / "browser"), channel="chrome", headless=bool(os.environ.get("JOBPILOT_HEADLESS")), no_viewport=True,
                args=["--start-maximized"] if visible else ["--window-position=-32000,-32000", "--window-size=1400,1000"])
        except BrowserError as e: raise SystemExit(f"Could not open Chrome. Is another jobpilot window still open?\n{str(e).splitlines()[0]}")
        ctx.jobpilot_pw = pw
        try: yield ctx
        finally:
            try: ctx.close()
            except BrowserError: pass

def printer(ctx):
    """PDFs need a hidden browser; the visible one cannot print to a file."""
    b = ctx.jobpilot_pw.chromium.launch(channel="chrome", headless=True)
    def pdf(html, path):
        pg = b.new_page(); pg.set_content(html); pg.pdf(path=path, prefer_css_page_size=True); pg.close()
    return b, pdf

def sites(p): return sources.browser_sites(p["country"])

def login(p):
    with browser() as ctx:
        for s in sites(p):
            if s not in HOME and s != "indeed": continue  # no account needed
            pg = ctx.new_page(); pg.goto(HOME.get(s) or config.PLATFORMS["countries"][p["country"].lower()]["indeed"], wait_until="domcontentloaded")
        input("Sign in to each tab yourself. Your passwords are not read or stored by this program.\nPress Enter here when you are done... ")

def find(p, store, ctx, between=lambda: None):
    state = config.load("state.yaml", {}); p = dict(p, _turn=state.get("turn", 0))
    jobs, errors = sources.boards(p["country"])
    last = state.get("last_search", 0)
    hours = min(720, max(6, round((time.time() - last) / 3600) + 1)) if last else 168
    rules = match.rules(p); opened = set()
    fits = lambda j: match.check(j, p)[0] is not None
    # Jobs similar to the best ones found so far: a few of those are looked at on every run, each only once.
    used = state.get("seeds", []); best = sorted(store.by_status("applied", "ready", "queued"), key=lambda r: (r["status"] == "queued", -(r["score"] or 0)))
    seeds = [k for k in (r["id"].split(":", 1)[-1] for r in best if r["site"] == "linkedin") if k.isdigit() and k not in used][:5]
    more = config.DATA / "more_jobs.txt"; extra = list(dict.fromkeys(re.findall(r"/jobs/view/(?:[^/?\s]*-)?(\d+)", more.read_text(encoding="utf8"))))[:30] if more.exists() else []
    for s in sites(p):
        got, err = sources.browse(ctx, p, s, hours, known=lambda id: store.knows(id, rules), wrong_level=lambda t: bool(t.strip()) and (match.wrong_level(t, p) or match.off_topic(t, p)), between=between, **(dict(fits=fits, seeds=seeds, extra=extra) if s == "linkedin" else {}))
        if s == "linkedin" and (not err or "could not be read" in err): used = (used + seeds)[-500:]; more.unlink(missing_ok=True)
        jobs += got; opened |= {j["id"] for j in got}
        if err: errors.append(err)
    new = 0
    for j in jobs:
        score, why = match.check(j, p)
        if score is not None and j.get("detail") and store.get(j["id"]) is None:
            try: score, why = match.check(sources.details(j), p)
            except (OSError, ValueError) as e: errors.append(f"{j['company']}: {e}"); continue
        if score is None and j["id"] in opened: store.passed_over(j, why, rules)
        if score is not None: new += store.add(dict(j, score=score, status="queued", reason=""))
    config.save("state.yaml", {"last_search": time.time(), "turn": p["_turn"] + 1, "seeds": used})
    for e in errors: print("  note:", e)
    print(f"Checked {len(jobs)} postings, {new} new ones fit."); return new

def queue(p, store):
    """Newest group first. Recomputed each run, so a job that has aged moves down."""
    out = []
    for r in store.by_status("queued"):
        j = dict(r); h = (time.time() - j["posted"]) / 3600 if j["posted"] else 72
        if h > float(p["max_age_days"]) * 24: store.set(j["id"], status="skipped", reason="too old"); continue
        out.append((next(s for lim, s in ((6, 6), (24, 5), (72, 4), (168, 3), (1e9, 2)) if h <= lim), (j["score"] or 0) % 100, j))
    return [j for *_, j in sorted(out, key=lambda x: (-x[0], -x[1]))]

def employer_text(ctx, j):
    """The posting as the employer's own site shows it, for when the job site's copy could not be read."""
    page = ctx.new_page()
    try:
        page, note = apply.open_form(page, j["apply_url"]); own = re.sub(r"/apply(/[^?]*)?(\?.*)?$", "", page.url)
        if note and "account" not in note or urlsplit(own).netloc == urlsplit(j["url"]).netloc: return ""
        page.goto(own, wait_until="domcontentloaded"); page.wait_for_timeout(5000)
        return (sources.read_posting(page, j["site"], j["id"].split(":", 1)[1], own) or {}).get("description") or ""
    except (BrowserError, ValueError): return ""
    finally: page.close()

def documents(j, p, store, pdf, ctx=None):
    always = p.get("tailor", "").lower() == "always"
    if j.get("resume") and os.path.exists(j["resume"]) and j.get("answers") and not (always and j["resume"] == p.get("resume_file")):
        return dict(resume=j["resume"], letter=j["letter"], text=json.loads(j["answers"]).get("_letter", ""))
    if len(j["description"] or "") < 400 and ctx:
        more = sources.reread(ctx, j)
        if len(more) < 400: more = employer_text(ctx, j) or more
        if len(more) > len(j["description"] or ""): j["description"] = more; store.set(j["id"], description=more)
    if always and len(j["description"] or "") < 400: return None  # nothing to tailor to
    r, l, text, note = tailor.prepare(j, p, pdf)
    if always and r == (p.get("resume_file") or ""): return None  # wait rather than send a general resume
    store.set(j["id"], resume=r, letter=l, answers={"_letter": text, "_note": note})
    return dict(resume=r, letter=l, text=text)

def tidy(store):
    """Once a job is sent or skipped, its tailored files have done their work. The user's own resume is never touched."""
    import shutil
    for r in store.by_status("applied") + store.by_status("skipped"):
        f = tailor.folder_of(r)
        if f.exists(): shutil.rmtree(f, ignore_errors=True); store.set(r["id"], resume="", letter="")

SLOW = "the site's page was not responding; it will be tried again"
def attempt(page, j, p, store, docs, agreed=None):
    """Fill one application. Returns (page, True if it is waiting at the final button)."""
    if docs is None: return page, False  # not tailored yet: stays in the queue
    stuck = json.loads(store.get(j["id"])["answers"] or "{}").get("_stuck", 0) + 1; error = None
    for second in (False, True):  # a page that hangs once usually works when opened afresh
        try:
            if second: old, page = page, page.context.new_page(); old.close()
            page, used, why, missing = apply.walk(page, j, p, {**config.load("answers.yaml", {}), **(agreed or {})}, docs, store); error = None; break
        except (BrowserError, ValueError) as e: used, why, missing, error = {}, "", [], str(e).splitlines()[0][:120]
    store.set(j["id"], answers={"_letter": docs["text"], "_missing": missing, **({"_stuck": stuck, "_error": error} if error else {}), **used})
    if error:  # tried again on the next runs; only after three of them is it the person's turn
        store.set(j["id"], **(dict(status="queued", reason=SLOW) if stuck < 3 else dict(status="needs_you", reason="the site's page kept hanging"))); return page, False
    if why == "already applied": store.set(j["id"], status="skipped", reason=why); return page, False
    if why: store.set(j["id"], status="needs_you", reason=why + (": " + "; ".join(missing)[:300] if missing else "")); return page, False
    return page, True

def run(p, store, away=False):
    tidy(store); tailor._down = None  # the user may have signed in since the last run
    if p.get("tailor", "").lower() == "always" and not tailor.ready(): print("Resumes cannot be tailored now, so nothing will be applied to. Jobs are still collected.")
    if vault.ready() and p.get("make_accounts", "").lower() == "yes":  # jobs that were waiting for the vault or a confirmed email
        for r in store.by_status("needs_you"):
            if re.search(r"password vault|Bitwarden command line|confirm your address|" + apply.ACCOUNT, r["reason"] or ""): store.set(r["id"], status="queued", reason="")
    open_questions = {q["question"] for q in store.questions()}
    for r in store.by_status("needs_you"):  # jobs that were only waiting for answers
        if r["reason"].startswith("questions") and not open_questions & set(json.loads(r["answers"]).get("_missing", [])): store.set(r["id"], status="queued", reason="")
    with browser(visible=False) as ctx:
        between = (lambda: send_waiting(store, ctx)) if away and phone.ready() else lambda: None  # taps made during a run are not kept waiting for its end
        missed = {r["key"] for r in phone.waiting(store, "job")} if away and phone.ready() else set()
        by_phone = away and phone.ready()  # until sending by itself is switched on, every job is offered on the phone instead of only practised
        by_itself = lambda j: config.mode(p, j["site"]) == "auto" and (p["live"] or not by_phone)
        find(p, store, ctx, between); pdf_browser, pdf = printer(ctx)
        try:
            for j in queue(p, store):
                between()
                if store.sent_today() >= int(p["daily_limit"]): print("Daily limit reached; the rest stay in the queue."); break
                if not by_itself(j): continue
                print(f"  {j['company']}: {j['title']}")
                docs = documents(j, p, store, pdf, ctx)
                if docs is None: continue
                page, ok = attempt(ctx.new_page(), j, p, store, docs)
                if ok and not p["live"]: store.set(j["id"], status="practiced", reason="filled in, not sent")
                elif ok:
                    st, why = apply.submit(page, j, store); store.set(j["id"], status=st, reason=why, **({} if st in ("applied", "unconfirmed") else {"applied_at": None}))
                print("    ", store.get(j["id"])["status"], store.get(j["id"])["reason"]); page.close(); dashboard.build(store)
                time.sleep(float(os.environ.get("JOBPILOT_PAUSE", 20)))
            waiting = [j for j in queue(p, store) if not by_itself(j)]
            if away and phone.ready(): offer_by_phone(p, store, ctx, pdf, waiting)
            else:
                for j in waiting[:int(p["daily_limit"])]: documents(j, p, store, pdf)  # so that sending later is instant
        finally: pdf_browser.close()
        c = dashboard.counts(store); dashboard.build(store)
        text = f"{c['today']} sent today, {len(waiting)} waiting for your click, {c['needs_you']} need you."
        if store.questions() and not (away and phone.ready() and p.get("phone_questions", "no").lower() != "yes"): text += f" {len(store.questions())} questions to answer."
        if away and phone.ready():
            tell(store, dashboard.for_phone(c))
            if missed & {r["key"] for r in phone.waiting(store, "job")}: phone.quietly(phone.remind, store)  # offered on an earlier run and not answered
        else: dashboard.notify("Job applications", text)
    if waiting and not away:  # someone is here: now open a window
        with browser() as ctx: send(p, store, ctx)

def offer_by_phone(p, store, ctx, pdf, jobs, most=5):
    """Fill each one in as far as the send button to be sure it works, then ask on the phone."""
    left = {"linkedin": int(p["linkedin_daily_limit"]) - store.sent_today("linkedin") - sum(r["site"] == "linkedin" for r in store.by_status("ready"))}
    want = max(0, min(most, 10 - len(store.by_status("ready"))))
    tried, closed = 0, set()
    for j in jobs:
        if want <= 0 or tried >= most * 3: break  # some will turn out to need an answer first, so look further down the list
        if j["site"] in closed: continue
        send_waiting(store, ctx)
        if left.get(j["site"], 99) <= 0: continue  # over the limit for today: takes no place from the other sites
        tried += 1
        left[j["site"]] = left.get(j["site"], 99) - 1
        docs = documents(j, p, store, pdf, ctx); page, ok = attempt(ctx.new_page(), j, p, store, docs); page.close()
        if ok:
            store.set(j["id"], status="ready", reason="waiting for your approval on the phone")
            try: phone.offer(store, j, json.loads(store.get(j["id"])["answers"]), docs["text"], dashboard.ago(j["posted"])); want -= 1
            except phone.Offline: store.set(j["id"], status="queued", reason="")  # offered again on the next run; the rest go on
        else:
            if j["site"] in left: left[j["site"]] += 1
            if (store.get(j["id"])["reason"] or "").startswith("sign in to"): closed.add(j["site"])  # the same for every job there

def tell(store, text):
    if tailor._down: text += f"\n\nApplications are waiting because resumes cannot be tailored: {tailor._down}"
    ask = config.load("profile.yaml", {}).get("phone_questions", "no").lower() == "yes"
    if ask: phone.ask_questions(store)
    hand = [r for r in store.by_status("needs_you") if not r["reason"].startswith("questions") and not (r["reason"] or "").endswith("(told)")]
    for r in hand: store.set(r["id"], reason=r["reason"] + " (told)")
    if hand: text += "\n\nThese need to be finished by hand:\n" + "\n".join(f"{r['title']}, {r['company']}: {r['reason']}\n{r['url']}" for r in hand[:8])
    if hand or ask and store.questions() or tailor._down: phone.say(text)

def send_waiting(store, ctx=None):
    """Send what was approved on the phone, in the browser that is already open if there is one."""
    if phone.approved(store): phone.send_all(store, lambda job_id, approved: deliver(config.profile(), store, dict(store.get(job_id)), approved, ctx))

def listener(note):
    """Runs beside everything else, so a tap is answered at once whatever the browser is doing."""
    last = ""; phone.hearing = True
    while True:
        try:
            if not phone.ready(): time.sleep(20); continue
            store = Store()
            try: phone.listen(store)
            finally: store.db.close()
            last = ""
        except Exception as e:
            text = str(e) if isinstance(e, phone.Offline) else traceback.format_exc()
            if text != last: note("phone: " + text); last = text
            time.sleep(5)

def send_approved(job_id, approved):
    """One approved application: fill it in again and send only if it still says exactly what was approved."""
    p, store = config.profile(), Store()
    try: return deliver(p, store, dict(store.get(job_id)), approved)
    finally: store.db.close()

def not_sent(store, j):
    """What to tell the person. Without the code, or with a page that hung, it is simply offered again later."""
    now = store.get(j["id"]); why = (now["reason"] or "").removeprefix("not sent: ")
    if why == apply.NO_CODE: store.set(j["id"], status="queued", reason="")
    again = store.get(j["id"])["status"] == "queued"
    if now["status"] == "skipped": return f"Not sent: {j['title']} at {j['company']}. {why.capitalize()}."
    if not again: store.set(j["id"], reason=why + " (told)")
    return f"Not sent: {j['title']} at {j['company']}. {why[:1].upper() + why[1:]}." + (" I will offer it again on a later run." if again else f" Please finish it by hand:\n{j['url']}")

def deliver(p, store, j, approved, ctx=None):
    job_id = j["id"]
    if j["status"] != "ready": return "That one was already handled."
    if store.sent_today() >= int(p["daily_limit"]) or j["site"] == "linkedin" and store.sent_today("linkedin") >= int(p["linkedin_daily_limit"]):
        store.set(job_id, status="queued", reason=""); return "Today's limit is reached. I will offer it again tomorrow."
    with (nullcontext(ctx) if ctx else browser(visible=False)) as ctx:
        docs = dict(resume=j["resume"], letter=j["letter"], text=json.loads(j["answers"]).get("_letter", ""))
        # Use the very words that were approved: a second draft would differ.
        agreed = {norm(k): v[0] for k, v in json.loads(j["answers"]).items() if isinstance(v, list) and len(v) == 2 and re.match(r"drafted|counted|written", str(v[1]))}
        page, ok = attempt(ctx.new_page(), j, p, store, docs, agreed)
        if not ok: page.close(); return not_sent(store, j)
        if phone.shown(json.loads(store.get(job_id)["answers"])) != approved:
            page.close(); now = json.loads(store.get(job_id)["answers"]); new = phone.shown(now)
            what = "; ".join(f"{k[:90]}: {str(v)[:60]}" for k, v in new.items() if approved.get(k) != v)[:600]
            store.set(job_id, status="ready", reason="waiting for your approval on the phone")
            try: phone.offer(store, j, now, "", dashboard.ago(j["posted"]))  # asked again at once, with what the form says now
            except phone.Offline: store.set(job_id, status="queued", reason="")
            return f"Not sent yet: the form at {j['company']} changed since you approved it" + (f" ({what})" if what else "") + ". Please look at the new message and tap again."
        st, why = apply.submit(page, j, store)
        store.set(job_id, status=st, reason=why or "approved on your phone", **({} if st in ("applied", "unconfirmed") else {"applied_at": None})); page.close()
        if st == "needs_you": return not_sent(store, j)
    tidy(store); dashboard.build(store)
    return {"applied": f"Sent: {j['title']} at {j['company']}.", "unconfirmed": f"I pressed send for {j['company']}, but the site showed no confirmation. Please check: {j['url']}"}[st]

def awake_seconds():
    """A clock that stands still while the computer sleeps, so a nap during a run can be noticed."""
    if sys.platform != "win32": return time.monotonic()
    import ctypes
    t = ctypes.c_ulonglong(); ctypes.windll.kernel32.QueryUnbiasedInterruptTime(ctypes.byref(t)); return t.value / 1e7

def online():
    try: socket.create_connection(("www.linkedin.com", 443), timeout=10).close(); return True
    except OSError: return False

def recover(store):
    """Tidy up after a sleep, sign-out or crash. Returns True if something should be offered again."""
    again = False
    for r in store.by_status("ready"):  # approved, but stopped before the send button was pressed
        if (r["reason"] or "").startswith("waiting for your approval") and not any(x["ref"] == r["id"] for x in phone.waiting(store, "job") + phone.approved(store)):
            store.set(r["id"], status="queued", reason=""); again = True
    for r in store.by_status("submitting"):  # the button may have been pressed: never send again by itself
        if time.time() - (r["applied_at"] or 0) < 300: continue
        store.set(r["id"], status="unconfirmed", reason="interrupted while sending; please check by hand")
        try: phone.ready() and phone.say(f"I was interrupted while sending {r['title']} at {r['company']}. Please check whether it arrived: {r['url']}")
        except phone.Offline: pass
    return again

_looked = 0
def due_run(hours, note):
    """Run if it is time, or if the last run was cut short. An unfinished run is repeated; jobs already handled are not."""
    st = config.load("away.yaml", {}); tries = st.get("tries", 0) if st.get("unfinished") else 0
    if not (0 < tries < 3) and time.time() - st.get("last", 0) < hours * 3600:
        global _looked
        if not st.get("held") or time.time() - _looked < 300: return
        _looked = time.time()
        if not tailor.signed_in(): return  # jobs wait for tailoring: start as soon as Claude is signed in
    if not online(): return  # just woken up: wait for the network
    config.save("away.yaml", {"last": time.time(), "unfinished": True, "tries": tries + 1})
    searched = config.load("state.yaml", {}); store = Store()
    try:
        recover(store); before = {r["id"] for r in store.by_status("needs_you")}
        wall, awake = time.time(), awake_seconds()
        run(config.profile(), store, away=True)
        if (time.time() - wall) - (awake_seconds() - awake) > 60:
            config.save("state.yaml", searched)  # search the same period again
            for r in store.by_status("needs_you"):
                if r["id"] not in before and r["reason"].startswith("page problem"): store.set(r["id"], status="queued", reason="")
            config.save("away.yaml", {"last": time.time(), "unfinished": True, "tries": 1})
            return note("the computer slept during this run; picking it up again")
        config.save("away.yaml", {"last": time.time(), "unfinished": False, "held": bool(tailor._down)})
        note("run finished: " + ", ".join(f"{v} {k}" for k, v in dashboard.counts(store).items() if v))
    finally: store.db.close()

def away(hours, once=False):
    """Stays running in the background: a job run every few hours, and the phone in between. Never keeps the computer awake."""
    lock = socket.socket()
    try: lock.bind(("127.0.0.1", 47391))
    except OSError: return  # already running
    log = open(config.DATA / "away.log", "a", encoding="utf8", buffering=1)
    note = lambda s: log.write(time.strftime("%Y-%m-%d %H:%M ") + s + "\n")
    note("started")
    store = Store()
    if recover(store): config.save("away.yaml", {**config.load("away.yaml", {}), "unfinished": True, "tries": 1})
    store.db.close()
    code = lambda: max(f.stat().st_mtime for f in (config.ROOT / "jobpilot").glob("*.py"))
    started = code()
    if not once: threading.Thread(target=listener, args=(note,), daemon=True).start()
    while True:
        try:
            if code() != started: return note("updated: starting again with the new version")  # the schedule restarts it
            due_run(hours, note)
            if phone.ready():
                store = Store()
                try: phone.listen(store, send_approved, wait=0) if once else send_waiting(store)
                finally: store.db.close()
            if not once: time.sleep(3)
        except phone.Offline as e: note(str(e)); once or time.sleep(60)
        except (Exception, SystemExit): note(traceback.format_exc()); once or time.sleep(60)
        if once: return

def schedule(hours):
    if sys.platform != "win32": raise SystemExit("This command is for Windows. Elsewhere, start this at login: ./jobpilot.sh away 4")
    start = config.DATA / "away.pyw"  # pythonw shows no window; Windows starts it again if it ever stops
    start.write_text(f"import os, sys\nos.chdir({str(config.ROOT)!r}); sys.path.insert(0, {str(config.ROOT)!r})\nfrom jobpilot.__main__ import away\naway({hours})\n", encoding="utf8")
    exe = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    ps = ("$a=New-ScheduledTaskAction -Execute $env:JP_E -Argument ('\"'+$env:JP_S+'\"');"
          "$t=New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 5);"
          "$s=New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit 0 -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable;"
          "Register-ScheduledTask -TaskName JobPilot -Action $a -Trigger $t -Settings $s -Force -ErrorAction Stop | Out-Null")
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], env={**os.environ, "JP_E": exe, "JP_S": str(start)}, check=True)
    print(f"On. It looks for jobs every {hours} hours while this computer is awake and you are signed in to Windows, and picks up where it left off after sleep or sign-in. Turn it off with: jobpilot unschedule")

def send(p, store, ctx, batch=4):
    """Open filled-in applications in tabs. The user presses the site's own send button; we watch and record it."""
    while True:
        room = {"linkedin": int(p["linkedin_daily_limit"]) - store.sent_today("linkedin")}; total = int(p["daily_limit"]) - store.sent_today()
        todo = []
        for j in queue(p, store):
            if config.mode(p, j["site"]) != "one_click" or len(todo) >= min(batch, total) or room.get(j["site"], 99) <= 0: continue
            room[j["site"]] = room.get(j["site"], 99) - 1; todo.append(dict(store.get(j["id"])))
        if not todo: break
        tabs = []
        pb, pdf = printer(ctx)
        try:
            for j in todo:
                page, ok = attempt(ctx.new_page(), j, p, store, documents(j, p, store, pdf))
                if ok: store.set(j["id"], status="ready", reason=""); tabs.append((page, j))
                else: page.close(); print(f"  {j['company']}: {store.get(j['id'])['reason']}")
        finally: pb.close()
        for n, (page, j) in enumerate(tabs, 1):
            watch(page, j, store, f"{n} of {len(tabs)}: {j['title']} at {j['company']}. Check it, then click the highlighted button. Close the tab to skip."); dashboard.build(store)

def watch(page, j, store, text):
    try:
        page.bring_to_front(); apply.highlight(page, text); before = apply.thanks(page)
        while True:
            page.wait_for_timeout(500)
            if apply.confirmed(page, before):
                store.set(j["id"], status="applied", applied_at=time.time(), reason="sent by you"); page.wait_for_timeout(1200); page.close(); return
    except BrowserError:  # tab closed
        if store.get(j["id"])["status"] == "ready": store.set(j["id"], status="skipped", reason="tab closed before the site confirmed")

def answer(store, ask=input):
    saved = config.load("answers.yaml", {})
    for q in store.questions():
        opts = json.loads(q["options"]); j = store.get(q["job_id"])
        print(f"\n{q['question']}" + (f"   (from {j['company']})" if j else ""))
        for i, o in enumerate(opts, 1): print(f"  {i}. {o}")
        a = ask("Answer (Enter to leave for later): ").strip()
        if not a: continue
        if opts and a.isdigit() and 0 < int(a) <= len(opts): a = opts[int(a) - 1]
        saved[norm(q["question"])] = a; config.save("answers.yaml", saved); store.answered(q["question"])
    print("Saved. They will be used from the next run.")

def start():
    """First use: questions, sign-in, then a practice run. After that: just a run."""
    if not (config.DATA / "profile.yaml").exists():
        config.setup(); login(config.profile())
    p = config.profile(); print("Sending is ON." if p["live"] else "Practice mode: company forms are filled in but not sent."); run(p, Store())

def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "help"
    for s in filter(None, (sys.stdout, sys.stderr)): s.reconfigure(encoding="utf8", errors="replace")
    if cmd == "setup": return config.setup()
    if cmd == "start": return start()
    if cmd not in ("login", "find", "run", "send", "answer", "status", "live", "practice", "phone", "vault", "schedule", "unschedule", "away"): return print(__doc__)
    p, store = config.profile(), Store()
    if cmd == "login": login(p)
    elif cmd == "find":
        with browser(visible=False) as ctx: find(p, store, ctx)
        for j in queue(p, store)[:30]: print(f"  {dashboard.ago(j['posted']):>12}  {j['company']}: {j['title']} ({j['location'][:40]})")
    elif cmd == "run": run(p, store, away="--no-send" in sys.argv)
    elif cmd == "send":
        for r in store.by_status("ready"): store.set(r["id"], status="queued")
        with browser() as ctx: send(p, store, ctx)
    elif cmd == "answer": answer(store)
    elif cmd == "status":
        c = dashboard.counts(store); print("\n".join(f"{c[k]:>5}  {t}" for k, t in dashboard.LABEL.items())); webbrowser.open(dashboard.build(store).as_uri())
    elif cmd in ("live", "practice"):
        p["live"] = cmd == "live"; config.save("profile.yaml", p)
        if p["live"]:
            for r in store.by_status("practiced"): store.set(r["id"], status="queued", reason="")
        print("Live: company applications will be sent automatically." if p["live"] else "Practice: forms are filled in but not sent.")
    elif cmd == "phone": phone.pair()
    elif cmd == "vault":
        try: vault.unlock()
        except vault.Locked as e: print(f"{e}. Install it with: npm install -g @bitwarden/cli")
    elif cmd == "schedule": schedule(float(sys.argv[2]) if len(sys.argv) > 2 else 4)
    elif cmd == "unschedule": subprocess.run(["powershell", "-NoProfile", "-Command", "Stop-ScheduledTask JobPilot; Unregister-ScheduledTask JobPilot -Confirm:$false"])
    elif cmd == "away": away(float(sys.argv[2]) if len(sys.argv) > 2 else 4)
    if cmd not in ("status",): dashboard.build(store)

if __name__ == "__main__": main()

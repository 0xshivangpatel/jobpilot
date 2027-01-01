"""jobpilot setup | login | find | run | send | answer | status | live | practice | schedule"""
import json, os, subprocess, sys, time, webbrowser
from contextlib import contextmanager
from playwright.sync_api import sync_playwright, Error as BrowserError
from . import apply, config, dashboard, match, sources, tailor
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

def find(p, store, ctx):
    jobs, errors = sources.boards(p["country"])
    last = config.load("state.yaml", {}).get("last_search", 0)
    hours = min(720, max(6, round((time.time() - last) / 3600) + 1)) if last else 168
    for s in sites(p):
        got, err = sources.browse(ctx, p, s, hours, known=lambda id: store.get(id) is not None, wrong_level=lambda t: match.wrong_level(t, p))
        jobs += got
        if err: errors.append(err)
    new = 0
    for j in jobs:
        score, why = match.check(j, p)
        if score is not None and j.get("detail") and store.get(j["id"]) is None:
            try: score, why = match.check(sources.details(j), p)
            except (OSError, ValueError) as e: errors.append(f"{j['company']}: {e}"); continue
        if score is not None: new += store.add(dict(j, score=score, status="queued", reason=""))
    config.save("state.yaml", {"last_search": time.time()})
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

def documents(j, p, store, pdf):
    if j.get("resume") and os.path.exists(j["resume"]) and j.get("answers"):
        return dict(resume=j["resume"], letter=j["letter"], text=json.loads(j["answers"]).get("_letter", ""))
    r, l, text, note = tailor.prepare(j, p, pdf)
    store.set(j["id"], resume=r, letter=l, answers={"_letter": text, "_note": note})
    return dict(resume=r, letter=l, text=text)

def attempt(page, j, p, store, docs):
    """Fill one application. Returns (page, True if it is waiting at the final button)."""
    used = {}
    try: page, used, why, missing = apply.walk(page, j, p, config.load("answers.yaml", {}), docs, store)
    except BrowserError as e: why, missing = "page problem: " + str(e).splitlines()[0][:120], []
    store.set(j["id"], answers={"_letter": docs["text"], **used})
    if why == "already applied": store.set(j["id"], status="skipped", reason=why); return page, False
    if why: store.set(j["id"], status="needs_you", reason=why + (": " + "; ".join(missing)[:300] if missing else "")); return page, False
    return page, True

def run(p, store):
    for r in store.by_status("needs_you"):  # jobs that were only waiting for answers
        if r["reason"].startswith("questions") and not any(q["job_id"] == r["id"] for q in store.questions()): store.set(r["id"], status="queued", reason="")
    with browser(visible=False) as ctx:
        find(p, store, ctx); pdf_browser, pdf = printer(ctx)
        try:
            for j in queue(p, store):
                if store.sent_today() >= int(p["daily_limit"]): print("Daily limit reached; the rest stay in the queue."); break
                if config.mode(p, j["site"]) != "auto": continue
                print(f"  {j['company']}: {j['title']}")
                page, ok = attempt(ctx.new_page(), j, p, store, documents(j, p, store, pdf))
                if ok and not p["live"]: store.set(j["id"], status="practiced", reason="filled in, not sent")
                elif ok:
                    st, why = apply.submit(page, j, store); store.set(j["id"], status=st, reason=why, **({} if st in ("applied", "unconfirmed") else {"applied_at": None}))
                print("    ", store.get(j["id"])["status"], store.get(j["id"])["reason"]); page.close(); dashboard.build(store)
                time.sleep(float(os.environ.get("JOBPILOT_PAUSE", 20)))
            waiting = [j for j in queue(p, store) if config.mode(p, j["site"]) == "one_click"]
            for j in waiting[:int(p["daily_limit"])]: documents(j, p, store, pdf)  # so that sending later is instant
        finally: pdf_browser.close()
        c = dashboard.counts(store); dashboard.build(store)
        text = f"{c['today']} sent today, {len(waiting)} waiting for your click, {c['needs_you']} need you."
        if store.questions(): text += f" {len(store.questions())} questions to answer."
        dashboard.notify("Job applications", text)
    if waiting and "--no-send" not in sys.argv:  # someone is here: now open a window
        with browser() as ctx: send(p, store, ctx)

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
    for s in (sys.stdout, sys.stderr): s.reconfigure(encoding="utf8", errors="replace")
    if cmd == "setup": return config.setup()
    if cmd == "start": return start()
    if cmd not in ("login", "find", "run", "send", "answer", "status", "live", "practice", "schedule"): return print(__doc__)
    p, store = config.profile(), Store()
    if cmd == "login": login(p)
    elif cmd == "find":
        with browser(visible=False) as ctx: find(p, store, ctx)
        for j in queue(p, store)[:30]: print(f"  {dashboard.ago(j['posted']):>12}  {j['company']}: {j['title']} ({j['location'][:40]})")
    elif cmd == "run": run(p, store)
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
    elif cmd == "schedule":
        if sys.platform != "win32": raise SystemExit("This command is for Windows. Elsewhere, add to cron: ./jobpilot.sh run --no-send")
        hours = sys.argv[2] if len(sys.argv) > 2 else "6"
        bat = config.DATA / "scheduled_run.bat"; bat.write_text(f'cd /d "{config.ROOT}"\r\n"{sys.executable}" -m jobpilot run --no-send >> "{config.DATA / "run.log"}" 2>&1\r\n', encoding="utf8")
        subprocess.run(["schtasks", "/Create", "/F", "/TN", "JobPilot", "/SC", "HOURLY", "/MO", str(int(hours)), "/TR", f'"{bat}"'], check=True)
        print(f"Runs every {hours} hours while you are signed in to Windows. Stop it with: schtasks /Delete /TN JobPilot")
    if cmd not in ("status",): dashboard.build(store)

if __name__ == "__main__": main()

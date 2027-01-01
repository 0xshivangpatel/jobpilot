"""The tracking page and Windows notifications."""
import html, json, os, subprocess, sys, time
from . import config

LABEL = {"applied": "Applied", "unconfirmed": "Sent, not confirmed", "submitting": "Interrupted, check by hand", "ready": "Ready for your click", "needs_you": "Needs you",
         "practiced": "Practice run", "queued": "In the queue", "skipped": "Skipped"}
ORDER = list(LABEL)

def ago(t):
    if not t: return "unknown"
    h = (time.time() - t) / 3600
    return f"{max(0, round(h*60))} min ago" if h < 1 else f"{round(h)} h ago" if h < 48 else f"{round(h/24)} days ago"

def counts(store):
    c = {k: 0 for k in LABEL}
    for r in store.all():
        if r["status"] in c: c[r["status"]] += 1
    c["today"] = store.sent_today()
    return c

def for_phone(c):
    """What the numbers mean for someone who only has the chat."""
    text = f"{c['today']} sent today, {c['applied']} in total."
    if c["ready"]: text += f"\n{c['ready']} waiting for your tap: use the Send application buttons on their messages above."
    if c["queued"]: text += f"\n{c['queued']} still to be prepared. Nothing to do yet: each comes here with its own button when it is ready."
    if c["needs_you"]: text += f"\n{c['needs_you']} could not be finished without you."
    return text

def build(store):
    e = lambda s: html.escape(str(s or ""), quote=True); c = counts(store)
    link = lambda path, t: f'<a href="{e("file:///" + path.replace(chr(92), "/"))}">{t}</a>' if path else ""
    rows = sorted((r for r in store.all() if r["status"] in LABEL), key=lambda r: (ORDER.index(r["status"]), -(r["applied_at"] or r["score"] or 0)))
    body = "".join(f'<tr data-s="{r["status"]}"><td><b>{LABEL[r["status"]]}</b><br><small>{e(r["reason"])}</small><td><a href="{e(r["url"]) if r["url"].startswith("http") else "#"}">{e(r["title"])}</a><br>{e(r["company"])}'
                   f'<td>{e(r["location"])}<td>{e(r["site"])}<td>{ago(r["posted"])}<td>{time.strftime("%d %b %H:%M", time.localtime(r["applied_at"])) if r["applied_at"] else ""}'
                   f'<td>{link(r["resume"], "resume")} {link(r["letter"], "letter")}</tr>' for r in rows)
    qs = "".join(f"<li>{e(q['question'])}</li>" for q in store.questions())
    tiles = "".join(f"<button data-f='{k}'><b>{c[k]}</b>{t}</button>" for k, t in [("applied", "applied"), ("unconfirmed", "sent, not confirmed"), ("ready", "ready for your click"), ("needs_you", "need you"), ("queued", "in the queue"), ("practiced", "practice runs")])
    page = f"""<!doctype html><meta charset=utf8><meta name=viewport content="width=device-width"><title>Job applications</title><style>
:root{{color-scheme:light dark}}body{{font:15px/1.45 system-ui;max-width:1150px;margin:30px auto;padding:0 16px}}button{{font:inherit;padding:10px 16px;margin:0 8px 8px 0;border:1px solid #8886;border-radius:8px;background:none;color:inherit;cursor:pointer;text-align:left}}
button b{{display:block;font-size:24px}}button.on{{outline:2px solid #2a7}}table{{width:100%;border-collapse:collapse;margin-top:14px}}td,th{{text-align:left;padding:8px;border-bottom:1px solid #8884;vertical-align:top}}small{{opacity:.75}}</style>
<h1>Job applications</h1><p>{c['today']} sent today. Updated {time.strftime('%d %b %Y, %H:%M')}.</p>{tiles}
{f'<h2>Questions to answer</h2><p>Run <code>jobpilot answer</code>. Each answer is remembered.</p><ul>{qs}</ul>' if qs else ''}
<table><tr><th>Status<th>Job<th>Location<th>Site<th>Posted<th>Sent<th>Documents</tr>{body}</table>
<script>let on='';document.querySelectorAll('[data-f]').forEach(b=>b.onclick=()=>{{on=on==b.dataset.f?'':b.dataset.f;document.querySelectorAll('[data-f]').forEach(x=>x.classList.toggle('on',x.dataset.f==on));document.querySelectorAll('tr[data-s]').forEach(r=>r.hidden=on&&r.dataset.s!=on)}})</script>"""
    out = config.DATA / "dashboard.html"; out.write_text(page, encoding="utf8"); return out

def notify(title, text):
    print(f"\n{title}: {text}")
    if sys.platform != "win32" or os.environ.get("JOBPILOT_QUIET"): return
    script = ("Add-Type -AssemblyName System.Windows.Forms,System.Drawing;$n=New-Object Windows.Forms.NotifyIcon;$n.Icon=[Drawing.SystemIcons]::Information;"
              "$n.Visible=$true;$n.ShowBalloonTip(8000,$env:JP_T,$env:JP_B,'Info');Start-Sleep 9;$n.Dispose()")
    subprocess.Popen(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", script], env={**os.environ, "JP_T": title, "JP_B": text}, creationflags=0x08000000)

"""Practice job sites, served only on this computer. Each POST to /sent is recorded."""
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
SENT = []
DONE = "document.body.innerHTML='<h1>Thank you for applying</h1>'"
def post(extra=""): return f"event.preventDefault();fetch('/sent',{{method:'POST',body:JSON.stringify({{path:location.pathname,data:[...document.querySelectorAll('input,select,textarea')].map(e=>[e.name||e.id,e.type=='file'?(e.files[0]||{{}}).name:(e.type=='radio'||e.type=='checkbox')?e.checked:e.value]),pressed:[...document.querySelectorAll('[aria-pressed=true]')].map(b=>b.innerText),combo:[...document.querySelectorAll('.single-value')].map(b=>b.innerText)}})}}).then(()=>{{{extra or DONE}}})"
COMBO = lambda id, label, opts: f"""<div><label id="l{id}" for="{id}">{label}</label><div class="select__control"><span class="v"></span><input id="{id}" role="combobox" aria-labelledby="l{id}" aria-required="true" aria-controls="b{id}"
 onclick="document.getElementById('b{id}').hidden=false" onkeydown="if(event.key=='Escape')document.getElementById('b{id}').hidden=true"></div><div id="b{id}" role="listbox" hidden>{''.join(f'<div role=option onclick="this.parentElement.hidden=true;this.closest(&quot;div:not([role])&quot;).querySelector(&quot;.v&quot;).outerHTML=&quot;<span class=single-value>{o}</span>&quot;">{o}</div>' for o in opts)}</div></div>"""
GREENHOUSE = f"""<form onsubmit="{post()}"><label for=first_name>First Name*</label><input id=first_name required><label for=last_name>Last Name*</label><input id=last_name required>
<label for=email>Email*</label><input id=email required><label for=phone>Phone*</label><input type=tel id=phone required><div><div>Resume/CV*</div><input type=file id=resume></div><div><div>Cover Letter</div><input type=file id=cover_letter></div>
{COMBO('q1','What is the notice period in your current employment?*',['Immediate','30 days','60 days'])}{COMBO('q2','Are you legally authorized to work in India?*',['Yes','No'])}%s<button type=submit>Submit application</button></form>"""
PAGES = {
 "/gh": GREENHOUSE % "",
 "/gh-question": GREENHOUSE % COMBO('q3', 'Do you have a relative currently working here?*', ['Yes', 'No']),
 "/lever": f"""<form onsubmit="{post()}"><label><div>Full name ✱</div><input name=name required></label><label><div>Email ✱</div><input name=email type=email required></label><label><div>Resume/CV ✱</div><input type=file name=resume required></label>
<div class=application-question><div class=application-label>Are you willing to relocate? ✱</div><ul><li><label><input type=radio name=c1 value=Yes required>Yes</label><li><label><input type=radio name=c1 value=No required>No</label></ul></div>
<div class=application-question><div>Are you authorized to work in the US?</div><select name=us><option value="">Select...</option><option>Yes</option><option>No</option></select></div>
<label><input type=checkbox name=gdpr required>I have read the privacy policy and allow you to store my data</label><button>Submit application</button></form>""",
 "/ashby": f"""<form onsubmit="{post()}"><input type=file><div><label for=_systemfield_name>Name</label><input id=_systemfield_name required></div><div><label for=_systemfield_email>Email</label><input id=_systemfield_email type=email required></div>
<div><label for=_systemfield_resume class=_required>Resume</label><input id=_systemfield_resume type=file required></div><div><label class=_required>Do you need visa sponsorship to work in India?</label><div><button type=button onclick="this.setAttribute('aria-pressed',true)">Yes</button><button type=button onclick="this.setAttribute('aria-pressed',true)">No</button></div></div><button>Submit Application</button></form>""",
 "/easy": f"""<h1>Junior Software Engineer</h1><p>Thank you for your interest in Acme.</p><button onclick="d.showModal()">Easy Apply</button><select aria-label="Select language"><option>English</option></select><dialog id=d><h2>Apply to Acme</h2><div id=s1><label for=e>Email address</label><select id=e required><option>asha@example.com</option></select><label for=cc>Phone country code*</label><select id=cc required><option>India (+91)</option></select><label for=m>Mobile phone number</label><input id=m required value="old"><button aria-label="Continue to next step" onclick="s1.hidden=true;s2.hidden=false">Next</button></div>
<div id=s2 hidden><span>Upload resume</span><input type=file name=file><label for=y>What is your expected salary?*</label><input id=y required><button aria-label="Review your application" onclick="s2.hidden=true;s3.hidden=false">Review</button></div>
<div id=s3 hidden><p>Review</p><input type=checkbox id=fo name=fo checked><label for=fo>Follow Acme to stay up to date</label><button id=go aria-label="Submit application" onclick="{post('d.innerHTML=&quot;<h2>Your application was sent</h2>application submitted&quot;')}">Submit application</button></div></dialog>""",
 "/captcha": GREENHOUSE % "" + '<iframe src="/bframe" width=400 height=500 style="position:fixed;top:0"></iframe>',
 "/account": "<form><label>Email<input></label><label>Password<input type=password></label><button>Sign in</button></form>",
 "/noconfirm": f"""<form onsubmit="{post('1')}"><label>Full name<input required></label><label>Email<input required></label><button>Submit application</button></form>""",
 "/hop": "<p>We use cookies</p><button onclick=\"this.remove();document.title='declined'\">Reject all</button><h1>Engineer</h1><p>Job alerts</p><label>Email*<input required></label><button>Sign up</button><div id=late></div><script>setTimeout(()=>late.innerHTML=`<a href='/signup'>Apply now</a>`,4000)</script>",
 "/signup": f"""<div id=a><form onsubmit="event.preventDefault();if(pw.value==window.made){{a.hidden=true;b.hidden=false}}"><label>Email Address<input id=em></label><label>Password<input id=pw type=password></label><button>Sign In</button></form><button onclick="a.hidden=true;c.hidden=false">Create Account</button></div>
<div id=c hidden><form onsubmit="event.preventDefault();if(t.checked&&p1.value==p2.value&&!n.checked){{window.made=p1.value;c.hidden=true;a.hidden=false}}"><label>Email Address*<input id=e1 required></label><label>Password*<input id=p1 type=password required></label><label>Verify New Password*<input id=p2 type=password required></label><input type=checkbox id=t><label for=t>I agree to the terms and conditions</label><input type=checkbox id=n><label for=n>I agree to marketing emails</label><button>Create Account</button></form></div>
<div id=b hidden><form onsubmit="{post()}"><label>First Name*<input name=first required></label><div><label>Willing to relocate?*</label><button type=button id=dd aria-haspopup=listbox aria-label="Willing to relocate? Select One Required" onclick="lb.hidden=false">Select One</button><div id=lb role=listbox hidden><div role=option onclick="dd.innerText='Yes';lb.hidden=true">Yes</div><div role=option>No</div></div></div><button>Submit</button></form></div>""",
 "/bframe": "pick all squares", "/already": "<p>You have already applied</p>"}
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        b = PAGES.get(self.path.split("?")[0]); self.send_response(200 if b else 404); self.send_header("Content-Type", "text/html; charset=utf8"); self.end_headers(); self.wfile.write(("<!doctype html><title>t</title><style>[hidden]{display:none!important}</style><body>" + (b or "")).encode())
    def do_POST(self):
        import json; SENT.append(json.loads(self.rfile.read(int(self.headers["Content-Length"])))); self.send_response(200); self.end_headers()
def start():
    s = ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=s.serve_forever, daemon=True).start(); return f"http://127.0.0.1:{s.server_port}"

"""Read a form, work out each answer, fill it in. Unknown required questions are returned, never guessed."""
import os, re, unicodedata
from . import config, tailor
from .store import norm

# Tags every visible control with data-jp and describes it.
SCAN = r"""
(root) => {
  const clean = s => (s||'').replace(/\s+/g,' ').trim();
  const shown = e => { const r=e.getBoundingClientRect(), c=getComputedStyle(e); return r.width>1&&r.height>1&&c.visibility!='hidden'&&c.display!='none'&&!e.closest('[aria-hidden=true]'); };
  const own = e => {
    const by=e.getAttribute('aria-labelledby'); if(by){const t=clean(by.split(/\s+/).map(i=>document.getElementById(i)?.innerText||'').join(' ')); if(t) return t;}
    if(e.labels&&e.labels.length){ const c=e.labels[0].cloneNode(true); c.querySelectorAll('select,option,textarea,script,style').forEach(x=>x.remove()); const t=clean(c.textContent); if(t) return t; }
    return clean(e.getAttribute('aria-label'));
  };
  // Nearest text above a control that is not one of its own option labels.
  const near = (els) => {
    const lg=els[0].closest('fieldset')?.querySelector('legend'); if(lg&&clean(lg.innerText)&&els.every(e=>lg.closest('fieldset').contains(e))) return clean(lg.innerText);
    const g=els[0].closest('[role=radiogroup],[role=group]'); if(g){const t=own(g); if(t) return t;}
    let n=els[0].parentElement; const opts=els.map(e=>clean(own(e)||e.innerText));
    for(let i=0;n&&i<8&&n!==root.parentElement;i++,n=n.parentElement){
      if(!els.every(e=>n.contains(e))) continue;
      const c=n.cloneNode(true); c.querySelectorAll('select,option,textarea,script,style,button,[role=listbox],[role=option]').forEach(x=>x.remove());
      c.querySelectorAll('label').forEach(l=>{ if(opts.includes(clean(l.textContent))) l.remove(); });
      const t=clean(c.textContent); if(t&&!opts.includes(t)) return t.slice(0,400);
    } return '';
  };
  document.querySelectorAll('[data-jp]').forEach(e=>e.removeAttribute('data-jp'));
  const out=[], groups=new Map(); let n=0;
  const add=(e,o)=>{ e.setAttribute('data-jp',++n); out.push(Object.assign({id:n,name:e.name||e.id||''},o)); };
  const req=(e,l)=>!!(e.required||e.getAttribute('aria-required')=='true'||/[*✱]\s*$/.test(l)||/\((required|erforderlich|pflichtfeld)\)/i.test(l));
  // What the site says about one field: a refusal, and the most characters it takes.
  const said = e => { let n=e, t=''; for(let i=0;n.parentElement&&n.parentElement!==root&&i<4;i++){ n=n.parentElement; if(n.querySelectorAll('input,textarea,select').length>1) break; t=n.innerText||''; }
    return {bad:e.getAttribute('aria-invalid')=='true'||/^\s*(invalid|please enter a|enter a (whole|decimal|valid)|must be)\b/im.test(t), max:e.maxLength>0?e.maxLength:+(t.match(/^\s*\d+\s*\/\s*(\d+)\s*$/m)||[])[1]||0}; };
  for(const e of root.querySelectorAll('input,textarea,select,[role=combobox]')){
    const type=(e.type||'').toLowerCase();
    if(['hidden','password','submit','button','search','reset','image'].includes(type)||e.disabled||/captcha/i.test(e.name+e.id)) continue;
    if(type=='file'){ const l=clean([near([e]),own(e),e.id,e.name].filter(Boolean).join(' ')); add(e,{kind:'file',label:l,required:req(e,l),filled:e.files.length>0}); continue; }
    if(type=='radio'||type=='checkbox'){
      const drawn=e.closest('[role=radio],[role=checkbox]');
      if(!shown(e)&&!(e.labels&&[...e.labels].some(shown))&&!(drawn&&drawn!==e&&!e.closest('[aria-hidden=true]'))) continue;  // may still be drawing
      const box=type=='radio'?(e.name||'r'):(e.name&&root.querySelectorAll(`input[type=checkbox][name="${CSS.escape(e.name)}"]`).length>1?e.name:'c'+n+Math.random());
      const k=type+box; if(!groups.has(k)) groups.set(k,[]); groups.get(k).push(e); continue; }
    if(!shown(e)||e.getAttribute('tabindex')=='-1'&&!e.id) continue;
    const l=own(e)||near([e])||clean(e.placeholder);
    if(e.tagName=='SELECT') add(e,{kind:'select',label:l,required:req(e,l),options:[...e.options].filter(o=>o.value&&!o.disabled).map(o=>clean(o.textContent)),filled:!!e.value&&!/^(select|choose|--)/i.test(clean(e.selectedOptions[0]?.textContent))});
    else if(e.getAttribute('role')=='combobox'){ const shell=e.closest('[class*=control],[class*=container]'); add(e,{kind:'combo',label:l,required:req(e,l),filled:!!(e.value||shell?.querySelector('[class*=single-value],[class*=singleValue],[class*=multi-value]'))}); }
    else { const multi=e.closest('[data-automation-id*=multiselect i],[data-automation-id*=multiSelect i]'), chosen=multi&&(multi.querySelector('[data-automation-id=selectedItem]')||/[1-9]\d* items? selected/i.test(multi.innerText)); add(e,{...said(e),kind:type=='number'?'number':type=='date'?'date':'text',label:l,long:e.tagName=='TEXTAREA',required:req(e,l),filled:!!e.value||!!chosen}); }
  }
  // Dropdowns drawn as buttons (Workday).
  for(const e of root.querySelectorAll('button[aria-haspopup=listbox]')) if(shown(e)){ const t=clean(e.innerText), by=e.labels&&e.labels[0]||e.id&&document.querySelector(`label[for="${CSS.escape(e.id)}"]`), l=by&&clean(by.textContent)||near([e]).replace(t,'').trim()||own(e);
    add(e,{kind:'combo',button:true,label:l,required:/required/i.test(e.getAttribute('aria-label')||'')||req(e,l),filled:!!t&&!/^(select|choose|bitte)/i.test(t)}); }
  for(const els of groups.values()){
    const t=els[0].type, single=t=='checkbox'&&els.length==1, mine=own(els[0]), bare=/^((yes|ok|i|agree|accept|acknowledge|confirm|consent|understand|and|to|this|the|above)\b\W*)+$/i.test(mine), l=single?(bare&&near(els)||mine||near(els)):near(els);  // a bare "I agree" says nothing: name what it agrees to
    // LinkedIn puts the question on every choice and the words of the choice beside it.
    const alone=e=>{ let x=e; while(x.parentElement&&x.parentElement!==root&&x.parentElement.querySelectorAll('input[type='+t+']').length==1) x=x.parentElement; return x; };  // the piece of page that belongs to one choice
    const parts=els.map(e=>e.closest('[role=radio]')||(t=='radio'&&els.length>1?alone(e):null)), asks=els.map((e,i)=>clean(e.closest('[role=radio]')?.getAttribute('aria-label')||e.getAttribute('aria-label'))), told=els.length>1&&asks[0]&&asks.every(x=>x==asks[0]);
    const starred=told&&!/\(optional\)/i.test(asks[0]);  // the star sits outside the group; asking is safer than skipping
    // The same question when the choices do not carry it: the words around the group, without the choices.
    const group=els[0].closest('[role=radiogroup]'), around=()=>{ const all=parts.map(x=>clean(x.textContent)); let n=group.parentElement; for(let i=0;n&&n!==root.parentElement&&i<4;i++,n=n.parentElement){ let t=clean(n.innerText).replace(clean(group.innerText),' ').replace(/this field is required/ig,' '); t=clean(t); if(t&&!all.includes(t)) return t.slice(0,300); } return ''; };
    const drawn=els.length>1&&parts.every(Boolean)&&group, loose=drawn&&!told?around():'';
    const o=els.map((e,i)=>told||loose?clean(parts[i].textContent):clean(own(e)||e.value)), ids=els.map(e=>{e.setAttribute('data-jp',++n);return n;});
    out.push({id:ids[0],ids,kind:single?'check':t=='radio'?'radio':'checks',label:told?asks[0]:loose||l,options:o,required:starred||!!loose||els.some(e=>req(e,l)),filled:els.some(e=>e.checked),name:els[0].name});
  }
  // Yes/No pairs drawn as buttons (Ashby).
  for(const b of root.querySelectorAll('button')) if(/^yes$/i.test(clean(b.innerText))&&shown(b)){
    const no=[...b.parentElement.querySelectorAll('button')].find(x=>/^no$/i.test(clean(x.innerText))); if(!no) continue;
    const l=near([b,no]), on=[b,no].some(x=>x.getAttribute('aria-pressed')=='true'||/active|selected/i.test(x.className));
    const ids=[b,no].map(e=>{e.setAttribute('data-jp',++n);return n;}), star=[...b.closest('div').parentElement.querySelectorAll('label')].some(x=>/required/i.test(x.className));
    out.push({id:ids[0],ids,kind:'buttons',label:l,options:['Yes','No'],required:star||/[*✱]\s*$/.test(l),filled:on,name:''});
  }
  const at=new Map(out.map(o=>[o,document.querySelector(`[data-jp="${o.id}"]`)]));
  return out.sort((a,b)=>at.get(a).compareDocumentPosition(at.get(b))&4?-1:1);
}"""

def clean_label(l): return re.sub(r"\s*([*✱]|\(required\)|\(optional\)|\(erforderlich\)|\(pflichtfeld\)|required$)\s*", " ", l, flags=re.I).strip()

# Questions whose answer is a statement about the person or a legal declaration. Only the user can answer these.
PERSONAL = (r"gender|\brace\b|ethnic|veteran|disab|religio|orientation|pronoun|caste|marital|date of birth|\bage\b|nationality|citizen|"
            r"consent|agree|certif|declare|acknowledge|criminal|convict|background (check|verif)|relative|family member|previously (been )?(employed|worked|applied)|"
            r"comfortable|\bshifts?\b|government (employee|official)|conflict of interest|restrictive covenant|non.?compete|passport|aadhaar|\bpan\b|social security|bond|salary|ctc|compensation|notice period|sponsor|visa|authori[sz]ed|relocat|when can you|start date|referr|geschlecht|staatsang|behinder|einwillig|zustimm|arbeitserlaubnis|aufenthalt|gehalt|kündigungsfrist|geburt|eintritt|verfügbar ab|umzug")

def employer_question(label, p, company):
    """'Have you worked here / do you have family here?' Answered from the lists given in setup, when they were given."""
    from .store import company_key
    l = norm(label)
    if re.search(r"(previously|ever|before|past).*(employed|worked|work)|(employed|worked).*(previously|before|past)|^(have|did) you (ever )?work(ed)?\b|\b(current|former|past|previous)\b.{0,20}\bemployee (of|at)\b", l) and re.search(r"\bhere\b|\bby\b|\bwith us\b|\bat\b|\bfor\b|\bof\b", l): key = "past_employers"
    elif re.search(r"\b(relatives?|family)\b", l) and re.search(r"work|employ", l): key = "relatives"
    else: return None
    # Only when the question is about this company, not e.g. "worked for a government" or "a competitor".
    first = norm(company).split(" ")[0]
    if not p.get(key) or not first or not (first in l or re.search(r"\bhere\b|\bwith us\b|\b(this|our) company\b", l)): return None
    known = [company_key(x) for x in str(p[key]).split(",")]
    return "Yes" if any(k and k != "none" and (k in company_key(company) or company_key(company) in k) for k in known) else "No"

def from_profile(label, p):
    """Answers that follow directly from the setup questions. Patterns are narrow on purpose."""
    l = norm(label); names = p["full_name"].split()
    first, last = names[0], " ".join(names[1:]) or names[0]
    home = config.PLATFORMS["countries"].get(p["country"].lower(), {}).get("names", [p["country"].lower()])
    abroad = [n for c, v in config.PLATFORMS["countries"].items() if c != p["country"].lower() for n in [c] + v["names"]]
    from .match import in_place
    foreign = in_place(l, abroad) or bool(re.search(r"\b(US|USA|EU|UK|European Union)\b", label.replace(".", ""))) and not in_place(l, home)
    rules = [
        (r"^(legal |given )?first name$|^given name( ?s)?$|^vorname$", first), (r"^(legal )?last name$|^surname$|^family name$|^(nachname|familienname)$", last),
        (r"^(your )?(full |legal |legal full |candidate )?name$|^full legal name$|^(vollständiger name|vor und nachname)$", p["full_name"]),
        (r"^(your )?(e ?mail)( address| adresse| id)?$|^confirm (your )?email( address)?$", p["email"]),
        (r"^(mobile |cell |contact )?(phone|mobile)( ?number| no)?( with country code)?$|^contact number$|^(telefon|telefonnummer|handynummer|mobilnummer)$", p["phone"]),
        (r"^(phone )?(device|phone) type$", "Mobile"),
        (r"^linkedin( profile)?( url| link)?( url| link)?$", p.get("linkedin")), (r"^github( profile)?( url| link)?$", p.get("github")),
        (r"^(portfolio|website|personal website)( url| link)?$|^other website$", p.get("portfolio")),
        (r"^(current )?(location|city)( city)?$|^where are you (currently )?(based|located)|^city of residence$|^current location no location found|^(wohnort|stadt|ort)$", p["city"]),
        (r"\bcity and state\b.*(residence|live|located|based)|(live|located|based|reside).*\bcity and state\b", ", ".join(x for x in (p["city"], p.get("state")) if x)),
        (r"^country( of residence)?$|^land$", p["country"]),
        (r"^(street |home |current |mailing )?address( line)?( 1)?$", p.get("address")),
        (r"^(state|province|state province|state or province|state region|region)$", p.get("state")),
        (r"^(postal|zip|pin|post)( ?code)?$|^(zip|pin) postal code$|^postal zip code$", p.get("postal_code")),
        (r"notice period|kündigungsfrist", p.get("notice_period")),
        (r"(current|present) (annual |yearly |fixed |total |gross )*(salary|ctc|compensation)", p.get("current_salary")),
        (r"(expected|desired) (annual |yearly |fixed |total |gross )*(salary|ctc|compensation)|(salary|compensation) expectation|gehaltsvorstellung|gehaltswunsch", p.get("expected_salary")),
        (r"^(total |how many )?(years of )(total )?(work |professional |relevant )?experience( do you have)?$|^total (work )?experience( in years)?$|^(please (select|enter) )?(your )?total years of (professional |work )?experience$", p.get("years_experience")),
        # "Will you need a permit/visa/support?" is the opposite of "may you work here?", so it is looked for first.
        (r"sponsor|\b(require|need)\b.{0,60}\b(visa|work permit|permit|right to work|work authori[sz]ation|immigration)\b", None if foreign else p.get("needs_sponsorship")),
        (r"(legally )?(authori[sz]ed|eligible|permitted|right) to work|work authori[sz]ation|arbeitserlaubnis", None if foreign else p.get("work_authorized")),
        (r"\b(start|join) (immediately|right away)\b|immediate joiner", "yes" if re.match(r"immediate", str(p.get("notice_period") or ""), re.I) else None),
        (r"(willing|comfortable|ready|able|open|okay|ok)\b.*\b(night|rotational|24 ?x ?7|weekends?|shifts?)\b", p.get("shifts_ok")),
        (r"\bcomfortable commuting\b", p.get("onsite_ok")),
        (r"(willing|comfortable|ready|able|open|okay|ok)\b.*\b(from (the |our )?(\w+ )?office|on ?site|in office|wfo)\b", p.get("onsite_ok")),
        (r"(willing|ready|able|comfortable) to relocate|open to relocat|umzugsbereit", p.get("relocate")),
        (r"^(current|present|most recent)( or (last|previous))? (company|employer|organi[sz]ation)( name)?$", p.get("current_company")),
        (r"wie (hast du|haben sie) von uns|how did you (first )?(hear|find|learn|get to know|come to know)", p.get("heard_from")),
        (r"consent.*(background|reference)|(agree|willing).*background (check|verif)", p.get("background_check")),
        (r"^(what is your )?gender( identity)?$|disclose your gender", p.get("gender")),
    ]
    for rx, val in rules:
        if re.search(rx, l):
            if val in (None, ""): return None
            val = str(val).strip()
            if "notice" in l and re.search(r"\b(in|number of) days\b", l):  # wants a bare number
                n = re.search(r"\d+", val); return "0" if re.search(r"immediate", val, re.I) else n[0] if n and "day" in val.lower() else None
            return val
    return None

def plain(s): return norm("".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c)))  # Rajasthān = Rajasthan

def pick(value, options):
    """The option that means the same as value, or None."""
    v = norm(value); opts = [(o, {"ja": "yes", "nein": "no"}.get(norm(o), norm(o))) for o in options]
    for o, n in opts:
        if n == v: return o
    hits = [o for o, n in opts if v and (n.startswith(v + " ") or v.startswith(n + " ") and n not in ("yes", "no"))]
    if not hits and len(v) > 4: hits = [o for o, n in opts if re.search(rf"\b{re.escape(v)}\b", n) and not re.search(r"\bnot?\b", n)]  # "Cell / Mobile"
    if not hits: hits = [o for o in options if plain(o) == plain(str(value))]
    return hits[0] if len(hits) == 1 else None

KINDS = [("doctor", r"doctor|ph\.? ?d"), ("master", r"master|m\.? ?tech|m\.? ?sc|mba"), ("bachelor", r"bachelor|b\.? ?tech|b\.? ?sc|b\.? ?e\b"), ("diploma", r"diploma"), ("certificate", r"certificat")]
def education(label, school, opts, p):
    """Degree and field for the school named just above this field, from the education list in the profile."""
    e = next((e for e in p.get("education") or [] if school and (norm(e["school"]) in norm(school) or norm(school) in norm(e["school"]))), None)
    if not e: return None
    if re.search(r"^(degree|degree (type|level|name)|qualification|level of education)$", norm(label)):
        if not opts: return e["degree"]
        exact = next((o for o in opts if norm(o) == norm(e["degree"])), None); kind = next((rx for _, rx in KINDS if re.search(rx, e["degree"], re.I)), None)
        hits = [o for o in opts if kind and re.search(kind, o, re.I) and not re.search("high school|post", o, re.I)]
        return exact or (hits[0] if len(hits) == 1 else None)
    if re.search(r"^(field of study|major|course of study|specialization)$", norm(label)): return pick(e["field"], opts) if opts else e["field"]
    return None

def heard(label, opts, p):
    """Sites list kinds of source rather than names."""
    if not opts or not re.search(r"how did you .*(hear|find|learn)", label, re.I) or "linkedin" not in str(p.get("heard_from")).lower(): return None
    for rx in (r"linkedin", r"job (board|site|portal)|online posting", r"social (media|network)"):
        hits = [o for o in opts if re.search(rx, o, re.I)]
        if len(hits) == 1: return hits[0]
    return None

def shorter(label, value):
    """Another way to write an answer that a field refused, or None. Never changes what it says."""
    v = value.strip(); m = re.match(r"^(yes|no)\b(?=.)", v, re.I)
    if m: return m[1].capitalize()
    if v.lower() == "no" and re.search(r"\bexperience\b", label, re.I): return "0"  # the field wants a number
    if re.search(r"salary|\bctc\b|compensation|\bpay\b", label, re.I):
        n = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(lpa|lakhs?|lacs?)( per annum)?", v, re.I)
        if n: return str(round(float(n[1]) * 100000))
        if v.isdigit() and int(v) >= 100000: return f"{int(v) / 100000:g}"
    if re.search(r"notice", label, re.I) and re.match(r"immediate", v, re.I): return "0"
    if re.search(r"notice", label, re.I) and re.fullmatch(r"\d+ days", v, re.I): return v.split()[0]
    return None

def resolve(f, j, p, saved, letter):
    """(answer, where it came from) or (None, None)."""
    label = clean_label(f["label"]); opts = f.get("options"); key = norm(label)
    if key in saved:
        v = str(saved[key]); return (pick(v, opts) if opts and f["kind"] != "check" else v, "your saved answer")
    if opts and re.search(r"relocat", label, re.I) and str(p.get("relocate")).lower() == "yes":  # choices written out as sentences
        here = p.get("city") and p["city"].lower() in (label + " " + (j.get("location") or "")).lower()
        hits = [o for o in opts if re.search(r"currently live|already (live|reside)" if here else r"\bwilling to relocate", o, re.I) and not re.search(r"\bnot\b", o, re.I)]
        if len(hits) == 1: return hits[0], "setup"
    if f["kind"] == "check":
        if f["required"] and str(p.get("accept_terms")).lower() == "yes" and re.search(r"\bterms\b", label, re.I) and not re.search(r"background|certif|declare|arbitrat|marketing|newsletter|talent ?pool|non.?compete|waive", label, re.I): return "yes", "setup"
        if re.search(r"privacy|datenschutz|data (processing|protection)|gdpr|store my|retain", label, re.I) and f["required"] and p.get("accept_privacy", "").lower() == "yes" \
           and not re.search(r"background|certif|declare|arbitrat|marketing|newsletter|talent ?pool", label, re.I): return "yes", "setup"
        return None, None
    v = education(label, f.get("school"), opts, p) or heard(label, opts, p)
    if v: return v, "setup"
    v = employer_question(label, p, j["company"]) or from_profile(label, p)
    if v: return (pick(v, opts) if opts else v, "setup")
    if f["kind"] == "text" and re.search(r"cover letter|anschreiben|motivationsschreiben", label, re.I): return (letter or None, "cover letter")
    if re.search(PERSONAL, label, re.I) or not label: return None, None
    if re.search(r"^(how many|number of|total) (years|yrs)\b|\byears of .*experience\b", label, re.I) and not opts and (f["kind"] == "number" or f["kind"] == "text" and not f.get("long")):
        try: most = int(float(p.get("years_experience") or 0))
        except ValueError: return None, None
        a = tailor.years_of(label, j, p) if most else 0  # experience with one thing cannot exceed the total
        return (str(min(a, most)), "your total experience" if not most else "counted from your resume") if a is not None else (None, None)
    if f["required"] and f["kind"] in ("text", "select", "radio", "combo"):
        a = tailor.draft_answer(label, opts, j, p) or (not opts and tailor.draft_answer(label, opts, j, p)) or None  # a draft can fail the fact check by chance
        if a: return a, "drafted from your resume"
    return None, None

def combo_options(page, el):
    el.click(); page.wait_for_timeout(300)
    box = el.get_attribute("aria-controls") or el.get_attribute("aria-owns")
    scope = page.locator(f'[id="{box}"] [role=option]') if box and page.locator(f'[id="{box}"]').count() else page.locator("[role=option]:visible")
    for _ in range(10):
        if scope.count(): break
        page.wait_for_timeout(300)
    return scope, [t.strip() for t in scope.all_inner_texts()]

def fill(page, root, j, p, saved, docs, store, ignore=()):
    """Fill every field inside root. Returns (answers used, unanswered required questions)."""
    used, missing, school = {}, [], None
    def miss(f):
        q = clean_label(f["label"]) or f["name"] or "unlabelled question"
        missing.append(q); store.ask(q, f.get("options"), j["id"])
    drop = root.locator('[data-automation-id="file-upload-drop-zone"], [data-automation-id="file-upload-input-ref"]')
    for _ in range(8 if drop.count() else 0):  # the draft's saved files appear a moment after the page
        if root.locator('[data-automation-id="delete-file"]').count(): break
        page.wait_for_timeout(1000)
    if docs["resume"] and docs["resume"] != p.get("resume_file") and os.path.basename(docs["resume"]).lower() not in root.inner_text().lower():
        old = root.locator('[data-automation-id="delete-file"]:visible')  # Workday keeps an earlier resume in its draft and hides the upload until it is gone
        for _ in range(min(4, old.count())):
            old.first.click(); page.wait_for_timeout(1500)
    name = os.path.basename(docs["resume"] or ""); picker = root.get_by_role("button", name=re.compile(r"^upload resume", re.I))
    if name and docs["resume"] != p.get("resume_file") and picker.count() and not root.locator("input[type=file]").count():  # LinkedIn: a button that opens the file window
        if name.lower() not in root.inner_text().lower():
            with page.expect_file_chooser(timeout=10000) as win: picker.first.click()
            win.value.set_files(docs["resume"])
            for _ in range(20):
                if name.lower() in root.inner_text().lower(): break
                page.wait_for_timeout(500)
            page.wait_for_timeout(1000)
        for f in root.evaluate(SCAN):  # its own resume must be the chosen one
            for o, i in zip(f.get("options") or [], f.get("ids") or []):
                if f["kind"] == "radio" and name.lower() in o.lower() and "resume" not in used:
                    if not page.locator(f'[data-jp="{i}"]').evaluate("e => e.checked"): tick(page, i); page.wait_for_timeout(500)
                    used["resume"] = ""
        used.pop("resume", None)
        if name.lower() in root.inner_text().lower():
            on = page.evaluate("n => [...document.querySelectorAll('input[type=radio]:checked')].some(e => { let x = e; for (let i = 0; i < 7 && x; i++, x = x.parentElement) if (x.querySelectorAll('input[type=radio]').length == 1 && (x.innerText || '').toLowerCase().includes(n)) return true; return false; })", name.lower())
            if on: used["resume"] = docs["resume"]
    fields = root.evaluate(SCAN); split_phone = any(re.search(r"country.{0,20}code", f["label"], re.I) for f in fields)
    # Without a tailored resume, keep the one the site already has on file: it may be newer.
    on_file = docs["resume"] == p.get("resume_file") and any(f["kind"] == "radio" and f["filled"] and re.search(r"\.(pdf|docx?)\b|\bPDF", f["label"] + " ".join(f["options"])) for f in fields)
    for f in fields:
        if f["label"] in ignore: continue
        el = page.locator(f'[data-jp="{f["id"]}"]').first; label = clean_label(f["label"])
        if re.search(r"^(name of )?(school|university|college|institution)", label, re.I) and f["kind"] == "text": school = el.input_value()
        f["school"] = school; once = re.search(r"^(degree|field of study)$", label, re.I) and school
        if f["kind"] == "file":
            is_letter = re.search(r"cover|anschreiben|motivation", f["label"], re.I); is_cv = re.search(r"resume|résumé|\bcv\b|lebenslauf", f["label"], re.I)
            path = docs["letter"] if is_letter and not (is_cv and not docs["letter"]) else docs["resume"] if is_cv else ""
            if path and path == docs["resume"] and on_file: continue
            if path and os.path.basename(path).lower() in root.inner_text().lower(): used[label[:80]] = path; continue  # attached earlier; many sites keep a draft
            if path: el.set_input_files(path); used[label[:80]] = path; page.wait_for_timeout(1200)
            elif f["required"] and not f["filled"]: miss(f)
            continue
        if f["kind"] == "combo":
            if f["filled"]:  # kept in the site's draft: still shown, so nothing is approved unseen
                there = " ".join((el.inner_text() if f.get("button") else el.input_value() if el.evaluate("e => 'value' in e") else "").split())
                if there and not el.evaluate("e => !!e.closest('header,nav,[role=banner],[data-automation-id=header],[data-automation-id=utilityButtonBar]')"): used[label] = [there[:120], "site"]
                continue
            scope, opts = combo_options(page, el)
            f["options"] = opts if opts and not (len(opts) == 1 and re.search("no options|loading|type", opts[0], re.I)) else None
            a, src = resolve(f, j, p, saved, docs["text"])
            if a:
                if not f.get("button") and (not f["options"] or len(f["options"]) > 20):  # a search box: type, then choose
                    el.press_sequentially(a.split(",")[0], delay=20); page.wait_for_timeout(1500)
                    opts = [t.strip() for t in scope.all_inner_texts()]; a = pick(a, opts) or next((o for o in opts if norm(o).startswith(norm(a.split(",")[0]))), None)
                if a and a in opts: scope.nth(opts.index(a)).click(); used[label] = [a, src]; continue
            page.keyboard.press("Escape")
            if f["required"]: miss(f)
            continue
        if f["kind"] == "check" and f["filled"] and not f["required"] and re.search(r"^follow\b", label, re.I):  # ticked in advance by LinkedIn
            page.locator(f'[data-jp="{f["id"]}"]').evaluate("e=>e.click()"); continue
        if f.get("bad") and f["filled"] and f["kind"] in ("text", "number"):  # the site refused what is in this field
            a = shorter(label, el.input_value())
            if a: el.fill(a); used[label] = [a, "written the way the site asks"]
            else: miss(f)
            continue
        # Sites remember old answers. Keep them, except contact details and anything the user saved.
        known = norm(label) in saved or from_profile(label, p) is not None
        if f["kind"] == "radio" and len(re.findall(r"\.(?:pdf|docx?)", label + " ".join(f["options"]), re.I)) > 1 and f["filled"]: continue  # the site's own list of resumes, settled above
        if f["filled"] and not known:
            there = "(already filled by the site)"
            if "?" in label:  # an answer to a question is shown, so nothing is approved unseen
                if f["kind"] in ("text", "number", "date"): there = el.input_value() or there
                elif f["kind"] == "select": there = el.evaluate("e => e.selectedOptions[0]?.textContent.trim()") or there
                elif f["kind"] in ("radio", "checks"): there = ", ".join(o for o, i in zip(f["options"], f["ids"]) if page.locator(f'[data-jp="{i}"]').evaluate("e => e.checked")) or there
            used[label] = [there, "site"]; continue
        for _ in range(8):  # the choices may still be loading
            if f["kind"] != "select" or f["options"]: break
            page.wait_for_timeout(1000)
            f["options"] = el.evaluate("e => [...e.options].filter(o => o.value && !o.disabled).map(o => o.textContent.replace(/\\s+/g, ' ').trim())")
        a, src = resolve(f, j, p, saved, docs["text"])
        if not a:
            if f["required"] and not f["filled"]: miss(f)
            continue
        if f["kind"] == "number":
            m = re.fullmatch(r"\D{0,4}([\d,]+(?:\.\d+)?)\D{0,12}", a)
            if not m: miss(f); continue
            a = m[1].replace(",", "")
        if norm(p["phone"]).replace(" ", "") == norm(a).replace(" ", "") and f["kind"] in ("text", "number"):
            digits = re.sub(r"\D", "", a)
            there = re.sub(r"\D", "", el.input_value())
            if f["filled"] and there[-8:] == digits[-8:] and not (split_phone and there == digits): used[label] = ["(already filled by the site)", "site"]; continue
            if split_phone: a = digits[-10:] if p["country"].lower() in ("india", "united states", "canada") else re.sub(r"^\+\d{2}\s*", "", p["phone"])
        if f["kind"] == "text" and f.get("max") and len(a) > f["max"]:
            a = shorter(label, a)
            if not a or len(a) > f["max"]: miss(f); continue
        if f["kind"] in ("text", "number", "date"):
            if el.input_value() != a: el.fill(a)
            # LinkedIn-style type-ahead on a plain input
            if el.get_attribute("aria-autocomplete") or el.get_attribute("aria-expanded"):
                page.wait_for_timeout(1000); o = page.locator("[role=option]:visible").first
                if o.count(): o.click()
        elif f["kind"] == "select": choose(page, el, a)
        elif f["kind"] == "check":
            if a.lower() in ("yes", "true", "on"): tick(page, f["id"])
            elif f["required"]: miss(f); continue
        else: tick(page, f["ids"][f["options"].index(a)], button=f["kind"] == "buttons")
        used[f"{label} ({school})" if once else label] = [a, src]
    return used, missing

def choose(page, el, text):
    """Sites redraw their lists while loading, so look the option up again right before choosing it."""
    for last in (False, False, True):
        i = el.evaluate("(e, t) => [...e.options].findIndex(o => o.textContent.replace(/\\s+/g, ' ').trim() === t)", text)
        if i >= 0:
            try: return el.select_option(index=i, timeout=4000)
            except Exception:
                if last: raise
        elif last: raise ValueError(f"the list no longer offers {text}")
        page.wait_for_timeout(1500)

def tick(page, id, button=False):
    el = page.locator(f'[data-jp="{id}"]')
    if button: return el.click()
    drawn = el.locator("xpath=ancestor::*[@role='radio' or @role='checkbox'][1]")
    if drawn.count():  # LinkedIn listens on the drawn circle, not on the input inside it
        what = drawn.first.evaluate("e => [e.getAttribute('aria-label') || '', e.textContent.trim()]"); drawn.first.click(); page.wait_for_timeout(400)
        if page.evaluate("w => [...document.querySelectorAll('[role=radio],[role=checkbox]')].some(e => (e.getAttribute('aria-label') || '') == w[0] && e.textContent.trim() == w[1] && (e.getAttribute('aria-checked') == 'true' || e.querySelector('input')?.checked))", what): return
        if not el.count(): raise ValueError(f"could not choose {what[1]} for {what[0][:60]}")  # redrawn without the choice
    if el.evaluate("e => e.type == 'radio' && !!e.getAttribute('aria-label') && !(e.labels && e.labels[0] && e.labels[0].textContent.trim())"):  # LinkedIn's other version: the words beside the circle take the click
        name = el.get_attribute("aria-label"); word = el.evaluate("e => { let x = e; while (x.parentElement && x.parentElement.querySelectorAll('input[type=radio]').length == 1) x = x.parentElement; return x.textContent.trim(); }")
        at = "w => [...document.querySelectorAll('input[type=radio]')].find(e => { let x = e; while (x.parentElement && x.parentElement.querySelectorAll('input[type=radio]').length == 1) x = x.parentElement; return e.getAttribute('aria-label') == w[0] && x.textContent.trim() == w[1]; })"
        for how in ("(e) => e.labels && e.labels[0] && e.labels[0].click()", "(e) => e.click()"):
            page.evaluate(f"w => {{ const e = ({at})(w); if (e) ({how})(e); }}", [name, word]); page.wait_for_timeout(400)
            if page.evaluate(f"w => !!({at})(w)?.checked", [name, word]): return
        raise ValueError(f"could not choose {word} for {name[:60]}")
    try: el.check(timeout=2000)
    except Exception:  # styled controls hide the input behind its label
        el.evaluate("e=>(e.labels&&e.labels[0]||e).click()")

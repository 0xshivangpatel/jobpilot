"""Every job seen and every application made, in one SQLite file."""
import json, re, sqlite3, time
from . import config

# new -> queued -> submitting -> applied | unconfirmed
#                -> needs_you | ready | practiced | skipped
DONE = ("applied", "unconfirmed", "submitting")

def norm(s): return re.sub(r"[\W_]+", " ", (s or "").lower()).strip()

def company_key(c):
    return re.sub(r"\b(pvt|private|ltd|limited|inc|gmbh|llc|technologies|software)\b", "", norm(c)).replace(" ", "")

class Store:
    def __init__(self, path=None):
        config.DATA.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path or config.DATA / "jobs.db")
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, dedupe TEXT, site TEXT, company TEXT, title TEXT,
          location TEXT, url TEXT, apply_url TEXT, description TEXT, posted REAL, found REAL, score REAL,
          status TEXT, reason TEXT, applied_at REAL, resume TEXT, letter TEXT, answers TEXT);
        CREATE INDEX IF NOT EXISTS d ON jobs(dedupe);
        CREATE TABLE IF NOT EXISTS questions(question TEXT PRIMARY KEY, options TEXT, job_id TEXT);
        CREATE TABLE IF NOT EXISTS passed(id TEXT PRIMARY KEY, title TEXT, why TEXT, rules TEXT);""")

    def add(self, j):
        """Returns True if this is a job we have not seen on any site."""
        key = f"{company_key(j['company'])}|{norm(j['title'])}|{norm(j['location'])}"
        if self.db.execute("SELECT 1 FROM jobs WHERE id=? OR dedupe=?", (j["id"], key)).fetchone(): return False
        row = dict(j, dedupe=key, found=time.time())
        cols = ["id","dedupe","site","company","title","location","url","apply_url","description","posted","found","score","status","reason"]
        self.db.execute(f"INSERT INTO jobs({','.join(cols)}) VALUES({','.join('?'*len(cols))})", [row.get(c) for c in cols])
        self.db.commit()
        return True

    def passed_over(self, j, why, rules):
        self.db.execute("INSERT OR REPLACE INTO passed VALUES(?,?,?,?)", (j["id"], f"{j['company']}: {j['title']}", why, rules)); self.db.commit()
    def knows(self, id, rules):
        """Already stored, or already read and turned down under the same rules: no need to open it again."""
        return self.get(id) is not None or self.db.execute("SELECT 1 FROM passed WHERE id=? AND rules=?", (id, rules)).fetchone() is not None

    def set(self, id, **kw):
        if isinstance(kw.get("answers"), (dict, list)): kw["answers"] = json.dumps(kw["answers"], ensure_ascii=False)
        self.db.execute(f"UPDATE jobs SET {','.join(k+'=?' for k in kw)} WHERE id=?", [*kw.values(), id])
        self.db.commit()

    def get(self, id): return self.db.execute("SELECT * FROM jobs WHERE id=?", (id,)).fetchone()
    def by_status(self, *st):
        return self.db.execute(f"SELECT * FROM jobs WHERE status IN ({','.join('?'*len(st))})", st).fetchall()
    def all(self): return self.db.execute("SELECT * FROM jobs").fetchall()

    def sent_today(self, site=None):
        t = time.localtime(); midnight = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, 0, 0, 0, 0, 0, -1))
        q = f"SELECT count(*) FROM jobs WHERE applied_at>=? AND status IN {DONE}"
        return self.db.execute(q + (" AND site=?" if site else ""), (midnight, site) if site else (midnight,)).fetchone()[0]

    def ask(self, question, options, job_id):
        self.db.execute("INSERT OR IGNORE INTO questions VALUES(?,?,?)", (question, json.dumps(options or []), job_id)); self.db.commit()
    def questions(self): return self.db.execute("SELECT * FROM questions").fetchall()
    def answered(self, question): self.db.execute("DELETE FROM questions WHERE question=?", (question,)); self.db.commit()

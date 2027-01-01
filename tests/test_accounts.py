"""Account creation with a pretend vault, against the practice site."""
import base64, json, unittest
from tests.test_apply import Apply, job, site
from jobpilot import config, vault
class Accounts(Apply):
    def setUp(self):
        self.items, self.log = [], []; real = vault.run
        def bw(*a, data=None):
            self.log.append(a)
            if a[0] == "generate": return "Aa1!Aa1!Aa1!Aa1!Aa1!"
            if a[:2] == ("list", "folders"): return json.dumps([{"name": "Jobpilot", "id": "f1"}])
            if a[:2] == ("list", "items"): self.assertIn("f1", a); return json.dumps(self.items)
            if a[0] == "create": self.items.append(json.loads(base64.b64decode(data))); return json.dumps(self.items[-1])
        vault.run = bw; self.addCleanup(setattr, vault, "run", real)
    def test_makes_account_then_applies(self):
        r = self.go([job("/hop")], make_accounts="yes", accept_terms="yes"); self.assertEqual(r["lever:/hop"][0], "applied", r); self.assertEqual(len(self.items), 1); self.assertEqual(self.sent("/signup")["data"]["first"], "Asha")
        everything = b"".join(f.read_bytes() for f in config.DATA.glob("*.*") if f.is_file()); self.assertNotIn(b"Aa1!Aa1!", everything, "a password must never reach our own files")
    def test_waits_for_vault_then_retries(self):
        real = vault.ready; self.addCleanup(setattr, vault, "ready", real); bw = vault.run
        def locked(*a, **k): raise vault.Locked("the password vault is locked")
        vault.run = locked; self.assertEqual(self.go([job("/hop")], make_accounts="yes", accept_terms="yes")["lever:/hop"][0], "needs_you")
        vault.run, vault.ready = bw, lambda: True
        from jobpilot import __main__ as app
        app.run(self.p, self.store); self.assertEqual(self.store.get("lever:/hop")["status"], "applied")
class Refuses(Apply):
    def test_without_permission(self):
        for over in (dict(), dict(make_accounts="yes")):
            self.assertEqual(self.go([job("/hop")], **over)["lever:/hop"][0], "needs_you")
        self.assertIn("vault is locked", self.go([job("/hop")], make_accounts="yes", accept_terms="yes")["lever:/hop"][1]); self.assertEqual(site.SENT, [])
    def test_vault_address(self):
        for typed, want in ((["y", "http://x.example.com", ""], "https://vault.bitwarden.com"), (["EU"], "https://vault.bitwarden.eu"), (["https://vault.example.com/"], "https://vault.example.com")):
            it = iter(typed); self.assertEqual(vault.server(lambda _: next(it)), want)
    def test_session_file_is_encrypted(self):
        import sys
        b = vault.protect(b"secret-session"); self.assertEqual(vault.protect(b, undo=True), b"secret-session")
        if sys.platform == "win32": self.assertNotIn(b"secret", b)
if __name__ == "__main__": unittest.main()

"""Employer-site passwords, made and kept by the user's own Bitwarden or Vaultwarden.

Jobpilot only reads and writes entries in the vault folder "Jobpilot". Passwords are never printed, logged or saved elsewhere.
"""
import base64, json, os, re, shutil, subprocess, sys
from . import config

FOLDER = "Jobpilot"
class Locked(Exception): pass

def program():
    exe = shutil.which("bw")
    if not exe: raise Locked("the Bitwarden command line is not installed")
    return exe

def protect(data, undo=False):
    """Encrypt with the Windows account, so the file is useless on another computer or to another user."""
    if sys.platform != "win32": return data
    import ctypes
    from ctypes import wintypes
    class Blob(ctypes.Structure): _fields_ = [("n", wintypes.DWORD), ("p", ctypes.POINTER(ctypes.c_char))]
    buf = ctypes.create_string_buffer(data, len(data)); src, out = Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), Blob()
    fn = ctypes.windll.crypt32.CryptUnprotectData if undo else ctypes.windll.crypt32.CryptProtectData
    if not fn(ctypes.byref(src), None, None, None, None, 0, ctypes.byref(out)): raise Locked("the saved vault session cannot be read here")
    try: return ctypes.string_at(out.p, out.n)
    finally: ctypes.windll.kernel32.LocalFree(out.p)

def server(ask=input):
    print("Where is your vault?\n  Bitwarden account (bitwarden.com): just press Enter\n  Bitwarden EU account: type eu\n  Your own Vaultwarden: type its full address, like https://vault.example.com")
    while True:
        a = ask("> ").strip().rstrip("/")
        if not a: return "https://vault.bitwarden.com"
        if a.lower() == "eu": return "https://vault.bitwarden.eu"
        if re.fullmatch(r"https://[^\s/]+\.[^\s/]+(/\S*)?|https?://(localhost|127\.0\.0\.1)(:\d+)?(/\S*)?", a): return a
        print("That is not a web address. Press Enter for normal Bitwarden, or type an address that starts with https://")

def unlock():
    """Run by the user in a terminal. Bitwarden itself asks for the email and master password."""
    bw = program(); state = json.loads(subprocess.run([bw, "status"], capture_output=True, text=True).stdout or "{}")
    if state.get("status") == "unauthenticated":
        subprocess.run([bw, "config", "server", server()], check=True, stdout=subprocess.DEVNULL)  # always set, so a wrong address from before is replaced
        r = subprocess.run([bw, "login", "--raw"], stdout=subprocess.PIPE)  # also unlocks; --raw so the session key is not shown
        if r.returncode: return print("Sign-in did not work.")
    else: r = subprocess.run([bw, "unlock", "--raw"], stdout=subprocess.PIPE)
    if r.returncode or not r.stdout.strip(): return print("The vault was not unlocked.")
    f = config.DATA / "vault.bin"; f.write_bytes(protect(r.stdout.strip()))
    if sys.platform != "win32": f.chmod(0o600)
    run("sync"); folder(); print('Unlocked. Jobpilot will use only the vault folder "Jobpilot".'); return True

def ready(): return (config.DATA / "vault.bin").exists()

def run(*args, data=None):
    if not ready(): raise Locked("the password vault is locked. Run: jobpilot vault")
    env = {**os.environ, "BW_SESSION": protect((config.DATA / "vault.bin").read_bytes(), undo=True).decode()}
    try: r = subprocess.run([program(), "--nointeraction", *args], input=data, capture_output=True, text=True, encoding="utf8", env=env, timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired: raise Locked("the password vault did not answer") from None
    if r.returncode: raise Locked("the password vault is locked or offline. Run: jobpilot vault")  # its own output could hold secrets
    return r.stdout.strip()

def create(kind, obj): return json.loads(run("create", kind, data=base64.b64encode(json.dumps(obj).encode()).decode()))
def folder():
    found = [f for f in json.loads(run("list", "folders")) if f["name"] == FOLDER]
    return (found[0] if found else create("folder", {"name": FOLDER}))["id"]

def find(host, email):
    for i in json.loads(run("list", "items", "--folderid", folder())):
        login = i.get("login") or {}
        if login.get("username") == email and any((u.get("uri") or "") == f"https://{host}" for u in login.get("uris") or []): return login["password"]
    return None

def new(host, email, company):
    """Stored in the vault before it is ever typed anywhere, so an account can never be left without its password."""
    password = run("generate", "--uppercase", "--lowercase", "--number", "--special", "--length", "20", "--minNumber", "2", "--minSpecial", "2")
    if len(password) < 16: raise Locked("the vault did not make a password")
    create("item", {"type": 1, "name": f"{company} careers", "folderId": folder(), "notes": "Made by Jobpilot", "favorite": False, "fields": [], "reprompt": 0,
                    "login": {"username": email, "password": password, "uris": [{"uri": f"https://{host}", "match": None}]}})
    return password

"""NCU Food Picker. Run python server.py from the project folder."""
import hashlib
import json
import os
import secrets
import sqlite3
import subprocess
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
HOST = "127.0.0.1"
PORT = int(os.environ.get("PORT", "8081"))
RUNTIME = ROOT / ".packages" / "brython" / "data"
if not RUNTIME.is_dir():
    from importlib.util import find_spec
    package = find_spec("brython")
    if not package:
        raise SystemExit("Run: python -m pip install -r requirements.txt")
    RUNTIME = Path(package.origin).parent / "data"

# 沿用組員的首頁和抽籤動畫，用 Python 接管帳號按鈕。
page = (ROOT / "home.html").read_text(encoding="utf-8")
restaurants = json.loads(page.split("const spots = ", 1)[1].split(";\n// DATA_END", 1)[0])
names = {item["name"] for item in restaurants}
scripts = """<script src="/brython.js"></script>
<script src="/brython_stdlib.js"></script>
<script type="text/python" src="/member.py"></script>"""
page = page.replace('<script src="auth.js"></script>', scripts)
assets = {
    "/": ("text/html", page.encode()),
    "/member.py": ("text/plain", (ROOT / "member.py").read_bytes()),
    "/brython.js": ("application/javascript", (RUNTIME / "brython.js").read_bytes()),
    "/brython_stdlib.js": ("application/javascript", (RUNTIME / "brython_stdlib.js").read_bytes()),
}
assets["/home.html"] = assets["/"]

def credential(password, salt):
    # 15 個位元組轉成 30 個十六進位字元，符合原本 C 陣列的長度。
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 600000, 15).hex()


class Members:
    def __init__(self):
        self.db = sqlite3.connect(ROOT / ".picker.sqlite3", check_same_thread=False)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                account TEXT PRIMARY KEY, name TEXT NOT NULL, salt BLOB, verifier TEXT
            );
            CREATE TABLE IF NOT EXISTS saved (
                account TEXT, restaurant TEXT, PRIMARY KEY (account, restaurant)
            );
            CREATE TABLE IF NOT EXISTS draws (
                id INTEGER PRIMARY KEY, account TEXT, restaurant TEXT, time TEXT
            );
        """)
        exe = "auth-aligned.exe" if os.name == "nt" else "auth"
        self.worker = subprocess.Popen([str(ROOT / exe)], stdin=subprocess.PIPE,
                                       stdout=subprocess.PIPE, text=True, encoding="utf-8")
        self.sessions = {}
        for account, verifier in self.db.execute("SELECT account, verifier FROM users"):
            if self.ask_c("register", account, verifier) != "registered":
                raise RuntimeError("Account restore failed")

    def ask_c(self, action, account="", verifier="", token=""):
        self.worker.stdin.write("\n".join((action, account, verifier, token, "")))
        self.worker.stdin.flush()
        result = self.worker.stdout.readline().strip()
        if not result:
            raise RuntimeError("C worker unavailable")
        return result

    def state(self, account):
        if not account:
            return {"result": "signed-out"}
        name = self.db.execute("SELECT name FROM users WHERE account=?", (account,)).fetchone()[0]
        saved = self.db.execute("SELECT restaurant FROM saved WHERE account=? ORDER BY rowid DESC", (account,))
        history = self.db.execute(
            "SELECT restaurant, time FROM draws WHERE account=? ORDER BY id DESC LIMIT 20", (account,))
        counts = self.db.execute(
            "SELECT restaurant, COUNT(*) FROM draws WHERE account=? GROUP BY restaurant ORDER BY 2 DESC", (account,))
        return {"result": "signed-in", "account": account, "name": name,
                "saved": [row[0] for row in saved], "history": list(history), "counts": dict(counts)}

    def authenticate(self, action, data):
        account = data.get("account", "").strip()
        password = data.get("password", "")
        for value in (account, password):
            if not 1 <= len(value.encode()) <= 30 or any(c.isspace() or not c.isprintable() for c in value):
                return {"result": "invalid"}, None
        row = self.db.execute("SELECT salt FROM users WHERE account=?", (account,)).fetchone()
        salt = row[0] if row else secrets.token_bytes(16)
        verifier = credential(password, salt)
        token = secrets.token_hex(32)
        result = self.ask_c(action, account, verifier, token)
        if result == "registered":
            self.db.execute("INSERT INTO users VALUES (?,?,?,?)", (account, account, salt, verifier))
        if result == "signed-in":
            self.sessions[account] = token
            return self.state(account), token
        return {"result": result}, None

    def handle(self, data, token):
        action = data.get("action")
        if action in ("login", "register"):
            return self.authenticate(action, data)
        account = next((a for a, key in self.sessions.items() if key == token), None)
        if action == "logout":
            if account:
                self.ask_c("logout", token=token)
                del self.sessions[account]
            return self.state(None), ""
        if not account or self.ask_c("status", token=token) != "signed-in":
            return self.state(None), None
        if action != "status" and data.get("owner") != account:
            return {"result": "changed"}, None
        if action == "rename":
            name = data.get("name", "").strip()
            if not 1 <= len(name) <= 30 or not name.isprintable():
                return {"result": "bad-name"}, None
            self.db.execute("UPDATE users SET name=? WHERE account=?", (name, account))
        elif action in ("save", "remove", "draw"):
            restaurant = data.get("restaurant")
            if restaurant not in names:
                return {"result": "invalid"}, None
            if action == "save":
                self.db.execute("INSERT OR IGNORE INTO saved VALUES (?,?)", (account, restaurant))
            elif action == "remove":
                self.db.execute("DELETE FROM saved WHERE account=? AND restaurant=?", (account, restaurant))
            else:
                self.db.execute("INSERT INTO draws(account, restaurant, time) VALUES (?,?,datetime('now','localtime'))",
                                (account, restaurant))
        elif action != "status":
            return {"result": "invalid"}, None
        return self.state(account), None


class Site(BaseHTTPRequestHandler):
    def send(self, content, kind="application/json", status=200, cookie=None):
        self.send_response(status)
        if cookie is not None:
            expired = "; Max-Age=0" if not cookie else ""
            self.send_header("Set-Cookie", f"picker_session={cookie}; Path=/; SameSite=Strict; HttpOnly{expired}")
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path in assets:
            kind, content = assets[path]
            self.send(content, kind)
        elif path == "/api/restaurants":
            self.send(json.dumps(restaurants).encode())
        elif path == "/api/auth":
            self.respond({"action": "status"})
        else:
            self.send_error(404)

    def do_POST(self):
        if (self.path != "/api/auth" or self.headers.get_content_type() != "application/json"
                or self.headers.get("Origin", f"http://{HOST}:{PORT}") != f"http://{HOST}:{PORT}"):
            self.send_error(403)
            return
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 4096:
                raise ValueError
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict) or not all(isinstance(v, str) for v in data.values()):
                raise ValueError
        except ValueError:
            self.send_error(400)
            return
        self.respond(data)

    def respond(self, data):
        cookies = SimpleCookie(self.headers.get("Cookie", ""))
        session = cookies.get("picker_session")
        try:
            with lock, members.db:
                result, cookie = members.handle(data, session.value if session else "")
            status = 409 if result["result"] == "changed" else 200
            self.send(json.dumps(result).encode(), status=status, cookie=cookie)
        except (RuntimeError, OSError, sqlite3.Error, UnicodeError):
            self.send(b'{"result":"unavailable"}', status=503)


if __name__ == "__main__":
    lock = Lock()
    with ThreadingHTTPServer((HOST, PORT), Site) as server:
        members = Members()
        print(f"http://{HOST}:{PORT}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            members.worker.stdin.close()
            members.worker.wait()
            members.db.close()

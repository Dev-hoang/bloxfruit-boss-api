#!/usr/bin/env python3
"""TREXHUB - standard-library Python server for Android/Termux."""
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse, parse_qs, unquote
from http import cookies
import os, json, time, secrets, hashlib, hmac, re, mimetypes, threading, urllib.request

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
UPLOADS = DATA / "uploads"
WEB = BASE / "web"
USERS_FILE = DATA / "users.json"
BOSS_FILE = DATA / "boss.json"
WEBHOOKS_FILE = DATA / "webhooks.json"
PORT = int(os.getenv("PORT", "8080"))
TTL = max(1, int(os.getenv("TTL", "300")))
API_KEY = os.getenv("API_KEY", "trexhubnew")
COOKIE_NAME = "trexhub_session"
MAX_BODY = 2 * 1024 * 1024
PASSWORD_ITERATIONS = 310_000
ALLOWED_PERMS = {"api", "upload", "admin"}
BOSS_KEYS = {
    "SaberExpert", "ThunderGod", "IceAdmiral", "RareBoss",
    "CursedCaptain", "Darkbeard", "SwordLegendary",
    "Elite", "DoughKing", "RipIndra", "CakePrince",
    "TyrantOfTheSkies", "CastleRaid", "SoulReaper", "Fullmoon",
    "NearMoon", "Mirage", "PrehistoricIsland", "KitsuneIsland",
    "HakiLegendary", "Berry", "Fruits"
}
LOCK = threading.RLock()
SESSIONS = {}  # token -> username; intentionally RAM-only

DATA.mkdir(exist_ok=True)
UPLOADS.mkdir(parents=True, exist_ok=True)

def read_json(path, fallback):
    try:
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return fallback

def write_json(path, value):
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(path)

def load_users():
    return read_json(USERS_FILE, {})

def save_users(users):
    write_json(USERS_FILE, users)

def password_hash(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), PASSWORD_ITERATIONS).hex()

def seed_owner():
    users = load_users()
    if not users:
        username = os.getenv("OWNER_USERNAME", "hoang")
        password = os.getenv("OWNER_PASSWORD", "hoang@2k13")
        if not password:
            password = secrets.token_urlsafe(18)
            print("\\n[IMPORTANT] Generated initial owner password:", password)
            print("[IMPORTANT] Save it now. Set OWNER_PASSWORD to choose your own.\\n")
        users[username] = {
            "salt": secrets.token_hex(16),
            "passwordHash": "",
            "role": "owner",
            "perms": ["api", "upload", "admin"],
            "createdAt": int(time.time())
        }
        users[username]["passwordHash"] = password_hash(password, users[username]["salt"])
        save_users(users)
        print("[TREXHUB] Initial owner username:", username)
    elif "hoang2k13" not in users:
        print("[TREXHUB] Existing users database found; no default owner was added.")

seed_owner()


def load_webhooks():
    value = read_json(WEBHOOKS_FILE, {})
    return value if isinstance(value, dict) else {}

def valid_webhook_url(value):
    if not isinstance(value, str) or len(value) > 500:
        return False
    return bool(re.fullmatch(r"https://(?:discord\.com|discordapp\.com)/api/webhooks/\d+/[A-Za-z0-9._-]+", value.strip()))

def send_discord_boss_event(boss_type, item):
    configured = load_webhooks().get(boss_type, "")
    env_name = "DISCORD_WEBHOOK_" + re.sub(r"[^A-Za-z0-9]", "_", boss_type).upper()
    webhook = configured or os.getenv(env_name) or os.getenv("DISCORD_WEBHOOK_DEFAULT", "")
    if not webhook:
        return
    job_id = str(item.get("JobId", "Unavailable")).replace("```", "'''")[:900]
    embed = {
        "author": {"name": "TREXHUB Scanner"},
        "title": str(boss_type)[:250] + " detected",
        "color": 15158332,
        "fields": [
            {"name": "Player Count", "value": str(item.get("Players", 0)) + "/12", "inline": True},
            {"name": "World", "value": str(item.get("Sea", "Unknown"))[:100], "inline": True},
            {"name": "Name", "value": str(item.get("Name") or boss_type)[:200], "inline": True},
            {"name": "Job ID", "value": "```" + job_id + "```"},
            {"name": "Place ID", "value": str(item.get("PlaceId", 0))[:100], "inline": True}
        ],
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    }
    payload = json.dumps({"embeds": [embed]}).encode()
    req = urllib.request.Request(webhook, data=payload,
        headers={"Content-Type": "application/json", "User-Agent": "TREXHUB/1.2"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=5) as response:
            response.read(64)
    except Exception as exc:
        print("[TREXHUB] Discord webhook failed for", boss_type, ":", exc)

def safe_filename(name):
    name = Path(str(name)).name
    name = re.sub(r"[^A-Za-z0-9._-]", "_", name).strip("._")
    return (name[:100] or "upload.txt")

class Handler(BaseHTTPRequestHandler):
    server_version = "TREXHUB/1.0"

    def log_message(self, fmt, *args):
        print("[HTTP]", self.address_string(), "-", fmt % args)

    def send_json(self, status, obj=None, headers=None):
        body = b"" if obj is None else json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        if headers:
            for k, v in headers.items():
                self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body:
            self.wfile.write(body)

    def send_text(self, status, text, content_type="text/plain; charset=utf-8", headers=None):
        body = text.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(body)))
        if headers:
            for k, v in headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def read_body(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            raise ValueError("invalid content length")
        if length < 0 or length > MAX_BODY:
            raise ValueError("body too large")
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8") or "{}")
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ValueError("invalid JSON")

    def current_user(self):
        cookie_header = self.headers.get("Cookie", "")
        jar = cookies.SimpleCookie()
        try:
            jar.load(cookie_header)
            token = jar[COOKIE_NAME].value if COOKIE_NAME in jar else ""
        except cookies.CookieError:
            token = ""
        username = SESSIONS.get(token)
        if not username:
            return None
        user = load_users().get(username)
        if not user:
            SESSIONS.pop(token, None)
            return None
        return {"username": username, **user}

    def require_user(self):
        user = self.current_user()
        if not user:
            self.send_json(401, {"error": "login required"})
            return None
        return user

    def can_access_file(self, user, filename):
        return user["role"] in ("owner", "admin") or filename.startswith(user["username"] + "__")

    def locate_file(self, filename):
        # Only basename is accepted; never allow path traversal.
        name = unquote(filename)
        if name != Path(name).name or "/" in name or "\\" in name or name in ("", ".", ".."):
            return None
        path = (UPLOADS / name).resolve()
        if path.parent != UPLOADS.resolve() or not path.is_file():
            return None
        return path

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        if path.startswith("/boss/"):
            self.handle_boss_get(path, parse_qs(parsed.query))
            return
        if path == "/api/me":
            user = self.current_user()
            if not user:
                self.send_json(401, {"error": "login required"})
            else:
                self.send_json(200, {k: user[k] for k in ("username", "role", "perms", "createdAt")})
            return
        if path == "/api/files":
            user = self.require_user()
            if not user: return
            rows = []
            for p in sorted(UPLOADS.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
                if p.is_file() and self.can_access_file(user, p.name):
                    rows.append({"name": p.name, "size": p.stat().st_size, "createdAt": int(p.stat().st_mtime)})
            self.send_json(200, {"files": rows})
            return
        if path.startswith("/api/download/") or path.startswith("/raw/"):
            user = self.require_user()
            if not user: return
            prefix = "/api/download/" if path.startswith("/api/download/") else "/raw/"
            name = path[len(prefix):]
            p = self.locate_file(name)
            if not p:
                self.send_json(404, {"error": "file not found"})
                return
            if not self.can_access_file(user, p.name):
                self.send_json(403, {"error": "forbidden"})
                return
            data = p.read_bytes()
            content_type = "text/plain; charset=utf-8" if prefix == "/raw/" else "application/octet-stream"
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("X-Content-Type-Options", "nosniff")
            if prefix != "/raw/":
                self.send_header("Content-Disposition", 'attachment; filename="' + safe_filename(p.name) + '"')
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if path == "/api/admin/webhooks":
            user = self.require_user()
            if not user: return
            if user["role"] != "owner":
                self.send_json(403, {"error": "owner only"}); return
            saved = load_webhooks()
            self.send_json(200, {"webhooks": {k: bool(saved.get(k)) for k in sorted(BOSS_KEYS)}})
            return
        if path == "/api/admin/users":
            user = self.require_user()
            if not user: return
            if user["role"] not in ("owner", "admin"):
                self.send_json(403, {"error": "forbidden"}); return
            users = load_users()
            result = [{"username": n, "role": u["role"], "perms": u.get("perms", []),
                       "createdAt": u.get("createdAt")} for n, u in users.items()]
            self.send_json(200, {"users": result}); return
        static = {"/": "index.html", "/login.html": "login.html",
                  "/register.html": "register.html", "/dashboard.html": "dashboard.html",
                  "/admin.html": "admin.html"}
        if path in static:
            target = WEB / static[path]
        else:
            target = WEB / path.lstrip("/")
        try:
            target = target.resolve()
            if target.parent != WEB.resolve() and WEB.resolve() not in target.parents:
                raise FileNotFoundError
            if not target.is_file(): raise FileNotFoundError
            content = target.read_bytes()
            ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
            if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
                ctype += "; charset=utf-8"
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline';")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)
        except (OSError, ValueError):
            self.send_json(404, {"error": "not found"})

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            body = self.read_body()
        except ValueError as e:
            self.send_json(400, {"error": str(e)}); return

        if path.startswith("/boss/"):
            self.handle_boss_post(path, parse_qs(parsed.query), body); return
        if path == "/api/register":
            username = str(body.get("username", "")).strip()
            password = str(body.get("password", ""))
            if not re.fullmatch(r"[A-Za-z0-9_.-]{3,32}", username):
                self.send_json(400, {"error": "username must be 3-32 characters (letters, numbers, _.-)"}); return
            if len(password) < 8:
                self.send_json(400, {"error": "password must be at least 8 characters"}); return
            with LOCK:
                users = load_users()
                if username in users:
                    self.send_json(409, {"error": "username already exists"}); return
                salt = secrets.token_hex(16)
                users[username] = {"salt": salt, "passwordHash": password_hash(password, salt),
                                   "role": "user", "perms": [], "createdAt": int(time.time())}
                save_users(users)
            self.send_json(201, {"ok": True}); return
        if path == "/api/login":
            username = str(body.get("username", "")).strip()
            password = str(body.get("password", ""))
            user = load_users().get(username)
            if not user or not hmac.compare_digest(user["passwordHash"], password_hash(password, user["salt"])):
                self.send_json(401, {"ok": False, "error": "invalid credentials"}); return
            token = secrets.token_urlsafe(32)
            SESSIONS[token] = username
            self.send_json(200, {"ok": True, "token": token, "role": user["role"]},
                           {"Set-Cookie": f"{COOKIE_NAME}={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age=86400"})
            return
        if path == "/api/logout":
            user = self.current_user()
            cookie_header = self.headers.get("Cookie", "")
            jar = cookies.SimpleCookie()
            try: jar.load(cookie_header)
            except cookies.CookieError: pass
            if COOKIE_NAME in jar: SESSIONS.pop(jar[COOKIE_NAME].value, None)
            self.send_json(200, {"ok": True},
                           {"Set-Cookie": f"{COOKIE_NAME}=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0"})
            return
        if path == "/api/upload":
            user = self.require_user()
            if not user: return
            if user["role"] != "owner" and "upload" not in user.get("perms", []):
                self.send_json(403, {"error": "upload permission required"}); return
            name = safe_filename(body.get("name", ""))
            content = body.get("content")
            if not isinstance(content, str) or len(content.encode("utf-8")) > MAX_BODY:
                self.send_json(400, {"error": "content must be text under 2 MB"}); return
            stamp = int(time.time() * 1000)
            stored = f"{user['username']}__{stamp}__{name}"
            (UPLOADS / stored).write_text(content, encoding="utf-8")
            self.send_json(201, {"ok": True, "name": stored}); return
        if path == "/api/rawlink":
            user = self.require_user()
            if not user: return
            name = str(body.get("name", ""))
            p = self.locate_file(name)
            if not p:
                self.send_json(404, {"error": "file not found"}); return
            if not self.can_access_file(user, p.name):
                self.send_json(403, {"error": "forbidden"}); return
            host = self.headers.get("Host", f"127.0.0.1:{PORT}")
            self.send_json(200, {"ok": True, "url": f"http://{host}/raw/{p.name}"})
            return
        if path == "/api/admin/webhooks":
            user = self.require_user()
            if not user: return
            if user["role"] != "owner":
                self.send_json(403, {"error": "owner only"}); return
            incoming = body.get("webhooks")
            if not isinstance(incoming, dict):
                self.send_json(400, {"error": "webhooks must be an object"}); return
            saved = load_webhooks()
            for boss in BOSS_KEYS:
                if boss not in incoming:
                    continue
                value = str(incoming.get(boss) or "").strip()
                if value and not valid_webhook_url(value):
                    self.send_json(400, {"error": "Invalid Discord webhook URL for " + boss}); return
                if value:
                    saved[boss] = value
                else:
                    saved.pop(boss, None)
            with LOCK:
                write_json(WEBHOOKS_FILE, saved)
            self.send_json(200, {"ok": True, "configured": sum(bool(v) for v in saved.values())})
            return

        if path == "/api/admin/setrole":
            user = self.require_user()
            if not user: return
            if user["role"] != "owner":
                self.send_json(403, {"error": "owner only"}); return
            username, role = str(body.get("username", "")), str(body.get("role", ""))
            if role not in ("user", "admin"):
                self.send_json(400, {"error": "role must be user or admin"}); return
            with LOCK:
                users = load_users()
                target = users.get(username)
                if not target or target["role"] == "owner":
                    self.send_json(400, {"error": "user not found or protected owner"}); return
                target["role"] = role
                save_users(users)
            self.send_json(200, {"ok": True}); return
        if path == "/api/admin/setperm":
            user = self.require_user()
            if not user: return
            if user["role"] not in ("owner", "admin"):
                self.send_json(403, {"error": "admin required"}); return
            username = str(body.get("username", ""))
            perms = body.get("perms")
            if not isinstance(perms, list) or any(p not in ALLOWED_PERMS for p in perms):
                self.send_json(400, {"error": "perms must be an array of api, upload, admin"}); return
            with LOCK:
                users = load_users()
                target = users.get(username)
                if not target or target["role"] == "owner":
                    self.send_json(400, {"error": "user not found or protected owner"}); return
                if user["role"] == "admin" and target["role"] == "admin":
                    self.send_json(403, {"error": "admin cannot modify another admin"}); return
                target["perms"] = sorted(set(perms))
                save_users(users)
            self.send_json(200, {"ok": True}); return

        self.send_json(404, {"error": "not found"})

    def handle_boss_get(self, path, query):
        if not path.startswith("/boss/") or not hmac.compare_digest((query.get("key") or [""])[0], API_KEY):
            self.send_json(403, {"error": "invalid key"}); return
        boss_key = path[len("/boss/"):]
        if boss_key not in BOSS_KEYS:
            self.send_json(404, {"error": "unknown boss key"}); return
        now = time.time()
        records = read_json(BOSS_FILE, {})
        if not isinstance(records, dict): records = {}
        out = []
        changed = False
        for job_id, item in list(records.items()):
            age = max(0, int(now - float(item.get("_seen", 0))))
            if age > TTL:
                del records[job_id]; changed = True; continue
            if item.get("Type") == boss_key:
                out.append({"JobId": item.get("JobId", job_id), "PlaceId": item.get("PlaceId", 0),
                            "Players": item.get("Players", 0), "Sea": item.get("Sea", ""), "Age": age})
        if changed: write_json(BOSS_FILE, records)
        self.send_json(200, {"count": len(out), "data": out})

    def handle_boss_post(self, path, query, body):
        if not hmac.compare_digest((query.get("key") or [""])[0], API_KEY):
            self.send_json(403, {"error": "invalid key"}); return
        if path[len("/boss/"):] not in BOSS_KEYS:
            self.send_json(404, {"error": "unknown boss key"}); return
        data = body.get("data")
        if not isinstance(data, list) or len(data) > 1000:
            self.send_json(400, {"error": "data must be an array with at most 1000 records"}); return
        with LOCK:
            records = read_json(BOSS_FILE, {})
            if not isinstance(records, dict): records = {}
            now = time.time()
            for item in data:
                if not isinstance(item, dict): continue
                job = item.get("JobId")
                if not isinstance(job, str) or not job or len(job) > 2048: continue
                kind = path[len("/boss/"):]
                if kind not in BOSS_KEYS: continue
                records[job] = {"JobId": job, "PlaceId": item.get("PlaceId", 0),
                                "Players": item.get("Players", 0), "Sea": str(item.get("Sea", "")),
                                "Type": kind, "_seen": now}
            # Prune expired records during writes.
            records = {k: v for k, v in records.items() if now - float(v.get("_seen", 0)) <= TTL}
            write_json(BOSS_FILE, records)
        for item in data:
            if isinstance(item, dict):
                kind = path[len("/boss/"):]
                if kind in BOSS_KEYS and isinstance(item.get("JobId"), str):
                    send_discord_boss_event(kind, item)
        self.send_response(204); self.send_header("Content-Length", "0"); self.end_headers()

def main():
    host = os.getenv("HOST", "0.0.0.0")
    httpd = ThreadingHTTPServer((host, PORT), Handler)
    print(f"[TREXHUB] Listening on http://127.0.0.1:{PORT}")
    print(f"[TREXHUB] LAN access: http://<phone-LAN-IP>:{PORT}")
    print(f"[TREXHUB] TTL={TTL}s | API_KEY is configured")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\\n[TREXHUB] Stopping...")
    finally:
        httpd.server_close()

if __name__ == "__main__":
    main()

"""PWK Admin Standard v1 — มาตรฐานการเข้าสู่ระบบหลังบ้าน (ใช้แบบเดียวกันทุกโครงการ PWK Smart School)

- บัญชีผู้ดูแลหลัก: ชื่อผู้ใช้ Admin424 (ไม่แยกตัวพิมพ์เล็ก/ใหญ่) มีบัญชีเดียว ลบ/ระงับ/ลดสิทธิ์ไม่ได้
  รหัสผ่านเปลี่ยนได้โดยเจ้าของบัญชีเท่านั้น · ไม่มีรหัสผ่านในซอร์สโค้ด (เก็บเฉพาะแฮช PBKDF2-SHA256 100,000 รอบ + salt)
- ผู้ดูแลระบบ (admin) เพิ่ม/แก้ไข/ระงับ/ลบบัญชีผู้ใช้และทีมงาน และตั้งรหัสผ่านใหม่ให้ได้
- ทุกคนเปลี่ยนรหัสผ่านของตนเองได้ · รหัสผ่าน 8–64 ตัวอักษร มีตัวอักษรภาษาอังกฤษและตัวเลข ไม่มีช่องว่าง
- ผิด 8 ครั้ง/15 นาที (ต่อบัญชี+เครื่อง) หรือ 30 ครั้ง (ต่อเครื่อง) ระงับชั่วคราว · เซสชัน 12 ชั่วโมง คุกกี้ HttpOnly SameSite=Strict

ติดตั้งครั้งแรก: ยังไม่มีผู้ใช้ → หน้าเว็บให้ตั้งรหัสผ่าน Admin424 (หรือตั้งตัวแปรแวดล้อม FACEPWK_ADMIN_PASSWORD ก่อนเปิดโปรแกรม)
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import threading
from datetime import datetime, timedelta, timezone

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

OWNER_USERNAME = "admin424"
OWNER_LABEL = "Admin424"
ROLES = ("staff", "head", "admin")
USERNAME_RE = re.compile(r"^[a-z0-9_.-]{3,40}$")
LOGIN_WINDOW = timedelta(minutes=15)
LOGIN_MAX_PER_USER = 8
LOGIN_MAX_PER_IP = 30
SESSION_HOURS = 12
ITERATIONS = 100_000

SCHEMA = """
CREATE TABLE IF NOT EXISTS staff_users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT NOT NULL UNIQUE,
  display_name TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('staff','head','admin')),
  pin_hash TEXT NOT NULL,
  salt TEXT NOT NULL,
  active INTEGER NOT NULL DEFAULT 1,
  is_owner INTEGER NOT NULL DEFAULT 0,
  deleted_at TEXT, last_login_at TEXT, password_changed_at TEXT,
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_staff_one_owner ON staff_users (is_owner) WHERE is_owner = 1;
CREATE TABLE IF NOT EXISTS sessions (
  token TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES staff_users(id),
  expires_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions (user_id);
CREATE TABLE IF NOT EXISTS login_failures (key TEXT NOT NULL, at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_login_failures ON login_failures (key, at);
"""


def now_iso(delta: timedelta = timedelta()) -> str:
    return (datetime.now(timezone.utc) + delta).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def hash_password(pw: str, salt: str) -> str:
    """PBKDF2-SHA256 100,000 รอบ — รูปแบบเดียวกับ General e-Saraban (base64 ของ 32 ไบต์)"""
    return base64.b64encode(hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), ITERATIONS, 32)).decode()


def new_hash(pw: str) -> tuple[str, str]:
    salt = secrets.token_urlsafe(12)
    return salt, hash_password(pw, salt)


def password_problem(pw: str) -> str:
    if len(pw) < 8 or len(pw) > 64:
        return "รหัสผ่านต้องมีความยาว 8–64 ตัวอักษร"
    if not re.search(r"[A-Za-z]", pw) or not re.search(r"\d", pw):
        return "รหัสผ่านต้องมีทั้งตัวอักษรภาษาอังกฤษและตัวเลข"
    if re.search(r"\s", pw):
        return "รหัสผ่านต้องไม่มีช่องว่าง"
    return ""


def norm_username(v) -> str:
    return str(v or "").strip()[:40].lower()


def _txt(v, n: int) -> str:
    return str(v).strip()[:n] if isinstance(v, str) else ""


def bad(status: int, msg: str):
    raise HTTPException(status, msg)


class Auth:
    def __init__(self, path: str):
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.lock = threading.Lock()
        with self.lock:
            self.conn.executescript(SCHEMA)
            self.conn.commit()
        boot = os.environ.get("FACEPWK_ADMIN_PASSWORD", "")
        if boot and not self.has_users() and not password_problem(boot):
            self.create_owner(boot, "ผู้ดูแลระบบ")

    # ------------------------------------------------------------------ db helpers
    def q(self, sql, args=()):
        with self.lock:
            return [dict(r) for r in self.conn.execute(sql, args).fetchall()]

    def one(self, sql, args=()):
        r = self.q(sql, args)
        return r[0] if r else None

    def tx(self, stmts):
        with self.lock:
            cur = None
            try:
                for sql, args in stmts:
                    cur = self.conn.execute(sql, args)
                self.conn.commit()
            except Exception:
                self.conn.rollback()
                raise
            return cur.lastrowid if cur else None

    def has_users(self) -> bool:
        return bool(self.one("SELECT 1 AS x FROM staff_users LIMIT 1"))

    def create_owner(self, pw: str, name: str) -> bool:
        salt, h = new_hash(pw)
        with self.lock:
            cur = self.conn.execute(
                "INSERT INTO staff_users (username, display_name, role, pin_hash, salt, is_owner, password_changed_at) "
                "SELECT ?, ?, 'admin', ?, ?, 1, ? WHERE NOT EXISTS (SELECT 1 FROM staff_users)",
                (OWNER_USERNAME, name or "ผู้ดูแลระบบ", h, salt, now_iso()))
            self.conn.commit()
            return cur.rowcount == 1

    # ------------------------------------------------------------------ sessions
    @staticmethod
    def sid(req: Request) -> str:
        return req.cookies.get("sid", "")

    def current(self, req: Request) -> dict | None:
        t = self.sid(req)
        if not t:
            return None
        return self.one(
            "SELECT u.id, u.username, u.display_name, u.role, u.is_owner FROM sessions s JOIN staff_users u ON u.id=s.user_id "
            "WHERE s.token=? AND s.expires_at > ? AND u.active=1 AND u.deleted_at IS NULL", (t, now_iso()))

    def require(self, req: Request, roles=ROLES) -> dict:
        u = self.current(req)
        if not u:
            bad(401, "กรุณาเข้าสู่ระบบ")
        if u["role"] not in roles:
            bad(403, "ท่านไม่มีสิทธิ์ดำเนินการในส่วนนี้ (เฉพาะผู้ดูแลระบบ)")
        return u

    def target(self, uid: int) -> dict:
        t = self.one("SELECT id, username, role, active, is_owner FROM staff_users WHERE id=? AND deleted_at IS NULL", (uid,))
        if not t:
            bad(404, "ไม่พบบัญชีผู้ใช้ที่ระบุ")
        return t

    def other_admins(self, uid: int) -> int:
        return self.one("SELECT COUNT(*) AS n FROM staff_users WHERE role='admin' AND active=1 AND deleted_at IS NULL AND id<>?",
                        (uid,))["n"]


# ---------------------------------------------------------------------- access policy
def required_roles(method: str, path: str, query) -> tuple | None:
    """None = ไม่ต้องเข้าสู่ระบบ (หน้าสแกนสดในห้อง/โหมด Kiosk), มิฉะนั้นคืนบทบาทที่อนุญาต"""
    if path == "/" or path.startswith(("/static/", "/faces/", "/snapshots/", "/api/auth/")) or path == "/favicon.ico":
        return None
    if method == "GET" and path in ("/api/status", "/api/persons", "/api/session"):
        return None
    # หน้าสแกนสด โหมดวัดรอยยิ้ม: รายชื่อคนที่ยิ้มวันนี้
    if method == "GET" and path == "/api/smiles" and not query.get("day"):
        return None
    # ฟีดหน้าสแกนสด: รายการเข้าห้องของวันนี้
    if method == "GET" and path == "/api/events" and query.get("day") == datetime.now().strftime("%Y-%m-%d") \
            and not (query.get("pid") or query.get("since") or query.get("until")):
        return None
    if path == "/api/config" and method == "POST":
        return None  # ตรวจในฟังก์ชัน: เปลี่ยนธีมได้ทุกคน ตั้งค่าอื่นเฉพาะผู้ดูแลระบบ
    admin = ("admin",)
    if path.startswith(("/api/photos/", "/api/sheet/", "/api/enroll_camera", "/api/adaptive/", "/api/cameras",
                        "/api/admin/")):
        return admin
    if path.startswith("/api/sync") and method == "POST":
        return admin
    if path.startswith("/api/roster/") and method == "POST":
        return admin
    if path.startswith("/api/sessions/") and method == "DELETE":
        return admin
    if path.startswith("/api/persons/") and method == "POST":
        return admin
    if path.startswith("/api/events/") and method == "DELETE":
        return admin
    return ROLES


def install(app: FastAPI, path: str) -> Auth:
    A = Auth(path)
    app.state.auth = A

    @app.middleware("http")
    async def guard(req: Request, call_next):
        roles = required_roles(req.method, req.url.path, req.query_params)
        if roles is not None:
            u = A.current(req)
            if not u:
                return JSONResponse({"detail": "กรุณาเข้าสู่ระบบ"}, status_code=401)
            if u["role"] not in roles:
                return JSONResponse({"detail": "ท่านไม่มีสิทธิ์ดำเนินการในส่วนนี้ (เฉพาะผู้ดูแลระบบ)"}, status_code=403)
        return await call_next(req)

    def cookie(token: str, req: Request, max_age: int):
        secure = "; Secure" if req.url.scheme == "https" else ""
        return f"sid={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={max_age}{secure}"

    @app.get("/api/auth/session")
    def session(req: Request):
        u = A.current(req)
        return {"user": u, "setup_needed": not A.has_users(), "owner": OWNER_LABEL}

    @app.post("/api/auth/setup")
    async def setup(req: Request):
        b = await req.json()
        pw = _txt(b.get("password"), 64)
        if A.has_users():
            bad(409, "ระบบได้รับการตั้งค่าเรียบร้อยแล้ว")
        if password_problem(pw):
            bad(400, password_problem(pw))
        if not A.create_owner(pw, _txt(b.get("display_name"), 120)):
            bad(409, "ระบบได้รับการตั้งค่าเรียบร้อยแล้ว")
        return {"ok": True, "username": OWNER_LABEL}

    @app.post("/api/auth/login")
    async def login(req: Request):
        b = await req.json()
        username, pw = norm_username(b.get("username")), _txt(b.get("password"), 64)
        if not username or not pw:
            bad(400, "กรุณากรอกชื่อผู้ใช้และรหัสผ่าน")
        ip = req.client.host if req.client else "local"
        ukey, since = f"u:{username}|{ip}", now_iso(-LOGIN_WINDOW)
        f = A.one("SELECT (SELECT COUNT(*) FROM login_failures WHERE key=? AND at > ?) AS by_user, "
                  "(SELECT COUNT(*) FROM login_failures WHERE key=? AND at > ?) AS by_ip", (ukey, since, f"ip:{ip}", since))
        if f["by_user"] >= LOGIN_MAX_PER_USER or f["by_ip"] >= LOGIN_MAX_PER_IP:
            bad(429, "กรอกรหัสผ่านผิดหลายครั้ง ระบบระงับการเข้าสู่ระบบชั่วคราว 15 นาที เพื่อความปลอดภัย")
        u = A.one("SELECT id, pin_hash, salt, active FROM staff_users WHERE username=? AND deleted_at IS NULL", (username,))
        ok = bool(u) and hmac.compare_digest(hash_password(pw, u["salt"]), u["pin_hash"])
        if not u:
            hash_password(pw, "x")  # เวลาตอบเท่ากันไม่ว่ามีบัญชีหรือไม่
        if not ok:
            now = now_iso()
            A.tx([("INSERT INTO login_failures (key, at) VALUES (?, ?)", (ukey, now)),
                  ("INSERT INTO login_failures (key, at) VALUES (?, ?)", (f"ip:{ip}", now)),
                  ("DELETE FROM login_failures WHERE at < ?", (now_iso(-timedelta(days=1)),))])
            left = LOGIN_MAX_PER_USER - f["by_user"] - 1
            bad(401, "ชื่อผู้ใช้หรือรหัสผ่านไม่ถูกต้อง" + (f" (เหลืออีก {left} ครั้งก่อนถูกระงับชั่วคราว)" if 0 < left <= 3 else ""))
        if not u["active"]:
            bad(403, "บัญชีนี้ถูกระงับการใช้งาน กรุณาติดต่อผู้ดูแลระบบ")
        token = secrets.token_urlsafe(24)
        A.tx([("DELETE FROM sessions WHERE expires_at < ?", (now_iso(),)),
              ("INSERT INTO sessions (token, user_id, expires_at) VALUES (?,?,?)", (token, u["id"], now_iso(timedelta(hours=SESSION_HOURS)))),
              ("DELETE FROM login_failures WHERE key=?", (ukey,)),
              ("UPDATE staff_users SET last_login_at=? WHERE id=?", (now_iso(), u["id"]))])
        r = JSONResponse({"ok": True})
        r.headers["set-cookie"] = cookie(token, req, SESSION_HOURS * 3600)
        return r

    @app.post("/api/auth/logout")
    def logout(req: Request):
        if A.sid(req):
            A.tx([("DELETE FROM sessions WHERE token=?", (A.sid(req),))])
        r = JSONResponse({"ok": True})
        r.headers["set-cookie"] = cookie("", req, 0)
        return r

    @app.post("/api/auth/password")
    async def my_password(req: Request):
        me = A.require(req)
        b = await req.json()
        cur = A.one("SELECT pin_hash, salt FROM staff_users WHERE id=?", (me["id"],))
        if not hmac.compare_digest(hash_password(_txt(b.get("current"), 64), cur["salt"]), cur["pin_hash"]):
            bad(400, "รหัสผ่านปัจจุบันไม่ถูกต้อง")
        pw = _txt(b.get("password"), 64)
        if password_problem(pw):
            bad(400, password_problem(pw))
        if pw == _txt(b.get("current"), 64):
            bad(400, "รหัสผ่านใหม่ต้องไม่ซ้ำกับรหัสผ่านเดิม")
        salt, h = new_hash(pw)
        A.tx([("UPDATE staff_users SET pin_hash=?, salt=?, password_changed_at=? WHERE id=?", (h, salt, now_iso(), me["id"])),
              ("DELETE FROM sessions WHERE user_id=? AND token<>?", (me["id"], A.sid(req)))])
        return {"ok": True}

    # ------------------------------------------------------------------ บัญชีผู้ใช้และทีมงาน (ผู้ดูแลระบบ)
    @app.get("/api/auth/users")
    def users(req: Request):
        A.require(req, ("head", "admin"))
        return A.q("SELECT id, username, display_name, role, active, is_owner, last_login_at, password_changed_at, created_at "
                   "FROM staff_users WHERE deleted_at IS NULL ORDER BY is_owner DESC, active DESC, role='admin' DESC, role='head' DESC, id")

    @app.post("/api/auth/users")
    async def add_user(req: Request):
        A.require(req, ("admin",))
        b = await req.json()
        username = norm_username(b.get("username"))
        if not USERNAME_RE.match(username):
            bad(400, "ชื่อผู้ใช้ต้องเป็นภาษาอังกฤษ ตัวเลข หรือ . _ - ยาว 3–40 ตัวอักษร")
        role = b.get("role")
        if role not in ROLES:
            bad(400, "บทบาทไม่ถูกต้อง")
        pw = _txt(b.get("password"), 64)
        if password_problem(pw):
            bad(400, password_problem(pw))
        if A.one("SELECT 1 AS x FROM staff_users WHERE username=?", (username,)):
            bad(409, f'ชื่อผู้ใช้ "{username}" มีอยู่แล้ว')
        salt, h = new_hash(pw)
        uid = A.tx([("INSERT INTO staff_users (username, display_name, role, pin_hash, salt, password_changed_at) VALUES (?,?,?,?,?,?)",
                     (username, _txt(b.get("display_name"), 120) or username, role, h, salt, now_iso()))])
        return JSONResponse({"ok": True, "id": uid}, status_code=201)

    @app.patch("/api/auth/users/{uid}")
    async def edit_user(uid: int, req: Request):
        me = A.require(req, ("admin",))
        t = A.target(uid)
        b = await req.json()
        role = b.get("role", t["role"])
        if role not in ROLES:
            bad(400, "บทบาทไม่ถูกต้อง")
        active = t["active"] if "active" not in b else (0 if b["active"] in (False, 0, "0") else 1)
        if t["is_owner"] and (role != "admin" or not active):
            bad(400, f"บัญชีผู้ดูแลหลัก {OWNER_LABEL} ต้องเป็นผู้ดูแลระบบที่ใช้งานอยู่เสมอ")
        if t["id"] == me["id"] and (role != "admin" or not active):
            bad(400, "ลดสิทธิ์หรือระงับบัญชีของตนเองไม่ได้")
        if t["role"] == "admin" and t["active"] and (role != "admin" or not active) and A.other_admins(t["id"]) < 1:
            bad(400, "ต้องมีผู้ดูแลระบบที่ใช้งานได้อย่างน้อย 1 บัญชี")
        stmts = [("UPDATE staff_users SET display_name=COALESCE(?, display_name), role=?, active=? WHERE id=?",
                  (_txt(b.get("display_name"), 120) or None, role, active, t["id"]))]
        if not active:
            stmts.append(("DELETE FROM sessions WHERE user_id=?", (t["id"],)))
        A.tx(stmts)
        return {"ok": True}

    @app.post("/api/auth/users/{uid}/password")
    async def reset_password(uid: int, req: Request):
        me = A.require(req, ("admin",))
        t = A.target(uid)
        if t["is_owner"] and t["id"] != me["id"]:
            bad(403, f"รหัสผ่านบัญชีผู้ดูแลหลัก {OWNER_LABEL} เปลี่ยนได้โดยเจ้าของบัญชีเท่านั้น")
        pw = _txt((await req.json()).get("password"), 64)
        if password_problem(pw):
            bad(400, password_problem(pw))
        salt, h = new_hash(pw)
        A.tx([("UPDATE staff_users SET pin_hash=?, salt=?, password_changed_at=? WHERE id=?", (h, salt, now_iso(), t["id"])),
              ("DELETE FROM sessions WHERE user_id=? AND token<>?", (t["id"], A.sid(req)))])
        return {"ok": True}

    @app.delete("/api/auth/users/{uid}")
    def delete_user(uid: int, req: Request):
        me = A.require(req, ("admin",))
        t = A.target(uid)
        if t["is_owner"]:
            bad(400, f"ลบบัญชีผู้ดูแลหลัก {OWNER_LABEL} ไม่ได้")
        if t["id"] == me["id"]:
            bad(400, "ลบบัญชีของตนเองไม่ได้")
        if t["role"] == "admin" and t["active"] and A.other_admins(t["id"]) < 1:
            bad(400, "ต้องมีผู้ดูแลระบบที่ใช้งานได้อย่างน้อย 1 บัญชี")
        A.tx([("UPDATE staff_users SET active=0, deleted_at=?, username=username || '~' || id WHERE id=?", (now_iso(), t["id"])),
              ("DELETE FROM sessions WHERE user_id=?", (t["id"],))])
        return {"ok": True}

    return A


def reset_owner_password(path: str, pw: str) -> str:
    """ตั้งรหัสผ่าน Admin424 ใหม่จากเครื่องที่ติดตั้งโปรแกรม (กรณีลืมรหัสผ่าน) — ออกจากระบบทุกเครื่องของบัญชีนี้"""
    A = Auth(path)
    if password_problem(pw):
        return password_problem(pw)
    if not A.has_users():
        A.create_owner(pw, "ผู้ดูแลระบบ")
        return ""
    salt, h = new_hash(pw)
    A.tx([("UPDATE staff_users SET pin_hash=?, salt=?, active=1, role='admin', password_changed_at=? WHERE is_owner=1",
           (h, salt, now_iso())),
          ("DELETE FROM sessions WHERE user_id IN (SELECT id FROM staff_users WHERE is_owner=1)", ()),
          ("DELETE FROM login_failures", ())])
    return ""


if __name__ == "__main__":  # python -m facepwk.auth  → ตั้งรหัสผ่าน Admin424 ใหม่
    import getpass
    from .config import DATA_DIR
    print(f"ตั้งรหัสผ่านบัญชีผู้ดูแลหลัก {OWNER_LABEL} ใหม่ (8–64 ตัวอักษร มีตัวอักษรภาษาอังกฤษและตัวเลข)")
    p1 = getpass.getpass("รหัสผ่านใหม่: ")
    if p1 != getpass.getpass("ยืนยันรหัสผ่านใหม่: "):
        raise SystemExit("❌ ยืนยันรหัสผ่านไม่ตรงกัน")
    m = reset_owner_password(os.path.join(DATA_DIR, "facepwk.db"), p1)
    raise SystemExit(f"❌ {m}" if m else f"✅ ตั้งรหัสผ่าน {OWNER_LABEL} ใหม่แล้ว")

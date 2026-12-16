"""Login va parol: foydalanuvchilar, parol xeshi, imzolangan sessiya cookie'si.

Faqat standart kutubxona ishlatiladi (hashlib.scrypt, hmac) — yangi paket kerak emas.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
import time
from collections import defaultdict, deque

SESSION_COOKIE = "sid"
SESSION_DAYS = 14
MIN_PASSWORD = 8

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    pw_hash TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS app_secret (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    secret TEXT NOT NULL
);
"""


def init(con: sqlite3.Connection) -> None:
    con.executescript(SCHEMA)
    con.execute("INSERT OR IGNORE INTO app_secret (id, secret) VALUES (1, ?)", (secrets.token_hex(32),))


# --- Parol ------------------------------------------------------------------

def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, salt_hex, digest_hex = stored.split("$")
    except ValueError:
        return False
    if algo != "scrypt":
        return False
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex), n=2 ** 14, r=8, p=1, dklen=32)
    return hmac.compare_digest(digest.hex(), digest_hex)


def password_problem(username: str, password: str, password2: str) -> str | None:
    if not username.strip() or len(username.strip()) > 50:
        return "Login 1 dan 50 belgigacha bo'lishi kerak"
    if len(password) < MIN_PASSWORD:
        return "Parol kamida 8 belgidan iborat bo'lishi kerak"
    if password != password2:
        return "Parollar bir xil emas"
    return None


# --- Foydalanuvchilar -------------------------------------------------------

def user_count(con: sqlite3.Connection) -> int:
    return con.execute("SELECT COUNT(*) FROM users").fetchone()[0]


def username_taken(con: sqlite3.Connection, username: str) -> bool:
    return con.execute("SELECT 1 FROM users WHERE username = ?", (username.strip(),)).fetchone() is not None


def create_user(con: sqlite3.Connection, username: str, password: str, now: str,
                company_id: int = 1, role: str = "rahbar", full_name: str = "") -> int:
    cur = con.execute("INSERT INTO users (username, pw_hash, created_at, company_id, role, full_name) "
                      "VALUES (?, ?, ?, ?, ?, ?)",
                      (username.strip(), hash_password(password), now, company_id, role, full_name.strip()))
    return cur.lastrowid


def company_users(con: sqlite3.Connection, company_id: int):
    return con.execute("SELECT id, username, full_name, role, created_at FROM users WHERE company_id = ? "
                       "ORDER BY id", (company_id,)).fetchall()


def authenticate(con: sqlite3.Connection, username: str, password: str) -> int | None:
    row = con.execute("SELECT id, pw_hash FROM users WHERE username = ?", (username.strip(),)).fetchone()
    if row is None:
        # vaqt bo'yicha farq bilinmasin
        verify_password(password, hash_password("x"))
        return None
    return row["id"] if verify_password(password, row["pw_hash"]) else None


def get_user(con: sqlite3.Connection, user_id: int):
    return con.execute("SELECT u.id, u.username, u.full_name, u.role, u.company_id, c.name AS company_name, "
                       "c.plan, c.plan_until "
                       "FROM users u LEFT JOIN companies c ON c.id = u.company_id WHERE u.id = ?",
                       (user_id,)).fetchone()


def set_password(con: sqlite3.Connection, user_id: int, password: str) -> None:
    con.execute("UPDATE users SET pw_hash = ? WHERE id = ?", (hash_password(password), user_id))


# --- Sessiya ----------------------------------------------------------------

def _secret(con: sqlite3.Connection) -> bytes:
    return con.execute("SELECT secret FROM app_secret WHERE id = 1").fetchone()[0].encode()


def _pw_tag(con: sqlite3.Connection, user_id: int) -> str:
    # parol o'zgarsa, eski sessiyalar bekor bo'ladi
    row = con.execute("SELECT pw_hash FROM users WHERE id = ?", (user_id,)).fetchone()
    return hashlib.sha256(row[0].encode()).hexdigest()[:16] if row else ""


def make_session(con: sqlite3.Connection, user_id: int) -> str:
    expires = int(time.time()) + SESSION_DAYS * 24 * 3600
    payload = f"{user_id}.{expires}.{_pw_tag(con, user_id)}"
    sig = hmac.new(_secret(con), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"


def read_session(con: sqlite3.Connection, value: str | None) -> int | None:
    if not value:
        return None
    try:
        user_id_s, expires_s, tag, sig = value.split(".")
        user_id, expires = int(user_id_s), int(expires_s)
    except ValueError:
        return None
    payload = f"{user_id}.{expires}.{tag}"
    good = hmac.new(_secret(con), payload.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(good, sig) or expires < time.time():
        return None
    if tag != _pw_tag(con, user_id):
        return None
    return user_id


# --- Parol tanlashdan himoya ------------------------------------------------

class LoginThrottle:
    """Bitta IP dan 10 daqiqada 5 ta xato urinishdan keyin 10 daqiqa blok."""

    def __init__(self, limit: int = 5, window: int = 600):
        self.limit, self.window = limit, window
        self.fails: dict[str, deque] = defaultdict(deque)

    def _trim(self, key: str) -> deque:
        q = self.fails[key]
        now = time.time()
        while q and q[0] < now - self.window:
            q.popleft()
        return q

    def blocked(self, key: str) -> bool:
        return len(self._trim(key)) >= self.limit

    def fail(self, key: str) -> None:
        self._trim(key).append(time.time())

    def reset(self, key: str) -> None:
        self.fails.pop(key, None)

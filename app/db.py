"""SQLite ma'lumotlar bazasi. Pul TEXT ko'rinishida saqlanadi (Decimal yo'qolmasin)."""
from __future__ import annotations

import os
import sqlite3
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from . import plans
from .domain.models import PricedLine, Rates
from .services.excel_reader import PriceRow
from .services.price_book import PriceItem

BASE_DIR = Path(__file__).resolve().parent.parent

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    company_name TEXT NOT NULL DEFAULT '',
    inn TEXT NOT NULL DEFAULT '',
    address TEXT NOT NULL DEFAULT '',
    phone TEXT NOT NULL DEFAULT '',
    bank TEXT NOT NULL DEFAULT '',
    director TEXT NOT NULL DEFAULT '',
    transport_pct TEXT NOT NULL DEFAULT '0',
    markup_pct TEXT NOT NULL DEFAULT '0',
    vat_pct TEXT NOT NULL DEFAULT '12'
);
CREATE TABLE IF NOT EXISTS prices (
    id INTEGER PRIMARY KEY,
    code TEXT NOT NULL DEFAULT '',
    name TEXT NOT NULL,
    unit TEXT NOT NULL,
    price TEXT NOT NULL,
    supplier TEXT NOT NULL DEFAULT '',
    price_date TEXT NOT NULL DEFAULT '',
    active INTEGER NOT NULL DEFAULT 1,
    uploaded_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS estimates (
    id INTEGER PRIMARY KEY,
    object_name TEXT NOT NULL,
    created_at TEXT NOT NULL,
    status TEXT NOT NULL,
    transport_pct TEXT NOT NULL,
    markup_pct TEXT NOT NULL,
    vat_pct TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS estimate_lines (
    id INTEGER PRIMARY KEY,
    estimate_id INTEGER NOT NULL REFERENCES estimates(id) ON DELETE CASCADE,
    pos INTEGER NOT NULL,
    section TEXT NOT NULL DEFAULT '',
    code TEXT NOT NULL DEFAULT '',
    name TEXT NOT NULL,
    unit TEXT NOT NULL,
    qty TEXT NOT NULL,
    price TEXT,
    source TEXT NOT NULL,
    matched_name TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT ''
);
INSERT OR IGNORE INTO settings (id) VALUES (1);
CREATE TABLE IF NOT EXISTS companies (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS company_settings (
    company_id INTEGER PRIMARY KEY REFERENCES companies(id) ON DELETE CASCADE,
    company_name TEXT NOT NULL DEFAULT '',
    inn TEXT NOT NULL DEFAULT '',
    address TEXT NOT NULL DEFAULT '',
    phone TEXT NOT NULL DEFAULT '',
    bank TEXT NOT NULL DEFAULT '',
    director TEXT NOT NULL DEFAULT '',
    transport_pct TEXT NOT NULL DEFAULT '0',
    markup_pct TEXT NOT NULL DEFAULT '0',
    vat_pct TEXT NOT NULL DEFAULT '12'
);
CREATE TABLE IF NOT EXISTS audits (
    id INTEGER PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    user_id INTEGER,
    filename TEXT NOT NULL,
    data BLOB NOT NULL,
    created_at TEXT NOT NULL,
    errors INTEGER NOT NULL DEFAULT 0,
    money_diff TEXT NOT NULL DEFAULT '0'
);
CREATE TABLE IF NOT EXISTS requests (
    id INTEGER PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
    user_id INTEGER,
    kind TEXT NOT NULL,
    audit_id INTEGER,
    phone TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'new'
);
"""

ROLES = ("prorab", "pto", "rahbar")


def _columns(con: sqlite3.Connection, table: str) -> set[str]:
    return {r[1] for r in con.execute(f"PRAGMA table_info({table})")}


def migrate(con: sqlite3.Connection) -> None:
    """Eski (bitta firmali) bazani ko'p firmali tuzilishga o'tkazish. Takror chaqirilsa zarar qilmaydi."""
    for table in ("prices", "estimates"):
        if "company_id" not in _columns(con, table):
            con.execute(f"ALTER TABLE {table} ADD COLUMN company_id INTEGER NOT NULL DEFAULT 1")
    user_cols = _columns(con, "users")
    if user_cols:
        if "company_id" not in user_cols:
            con.execute("ALTER TABLE users ADD COLUMN company_id INTEGER NOT NULL DEFAULT 1")
        if "role" not in user_cols:
            con.execute("ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'rahbar'")
        if "full_name" not in user_cols:
            con.execute("ALTER TABLE users ADD COLUMN full_name TEXT NOT NULL DEFAULT ''")
    has_company = con.execute("SELECT 1 FROM companies LIMIT 1").fetchone()
    has_old_data = (con.execute("SELECT 1 FROM prices LIMIT 1").fetchone()
                    or con.execute("SELECT 1 FROM estimates LIMIT 1").fetchone()
                    or (user_cols and con.execute("SELECT 1 FROM users LIMIT 1").fetchone()))
    if not has_company and has_old_data:
        old = dict(con.execute("SELECT * FROM settings WHERE id = 1").fetchone())
        con.execute("INSERT INTO companies (id, name, created_at) VALUES (1, ?, ?)",
                    (old["company_name"] or "Mening firmam", _now()))
        con.execute(f"INSERT INTO company_settings (company_id, {', '.join(SETTING_FIELDS)}) "
                    f"VALUES (1, {', '.join('?' for _ in SETTING_FIELDS)})", [old[f] for f in SETTING_FIELDS])
    # Tariflar: avvalgi firmalarga 30 kun to'liq ruxsat, avvalgi tekshiruvlar ochiq qoladi
    if "plan" not in _columns(con, "companies"):
        con.execute("ALTER TABLE companies ADD COLUMN plan TEXT NOT NULL DEFAULT 'free'")
        con.execute("ALTER TABLE companies ADD COLUMN plan_until TEXT NOT NULL DEFAULT ''")
        con.execute("UPDATE companies SET plan = 'firma', plan_until = ?", (plans.extended("", plans.PERIOD_DAYS),))
    if "unlocked" not in _columns(con, "audits"):
        con.execute("ALTER TABLE audits ADD COLUMN unlocked INTEGER NOT NULL DEFAULT 0")
        con.execute("UPDATE audits SET unlocked = 1")
    con.execute("CREATE INDEX IF NOT EXISTS ix_prices_company ON prices(company_id, active)")
    con.execute("CREATE INDEX IF NOT EXISTS ix_estimates_company ON estimates(company_id)")
    con.execute("CREATE INDEX IF NOT EXISTS ix_audits_company ON audits(company_id)")


def db_path() -> Path:
    return Path(os.environ.get("SMETA_DB", BASE_DIR / "data" / "smeta.db"))


def connect() -> sqlite3.Connection:
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def init_db() -> None:
    from . import auth
    with connect() as con:
        con.executescript(SCHEMA)
        auth.init(con)
        migrate(con)


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


# --- Sozlamalar -------------------------------------------------------------

SETTING_FIELDS = ["company_name", "inn", "address", "phone", "bank", "director",
                  "transport_pct", "markup_pct", "vat_pct"]


def create_company(con: sqlite3.Connection, name: str) -> int:
    cur = con.execute("INSERT INTO companies (name, created_at) VALUES (?, ?)", (name.strip(), _now()))
    con.execute("INSERT INTO company_settings (company_id, company_name) VALUES (?, ?)", (cur.lastrowid, name.strip()))
    return cur.lastrowid


def get_settings(con: sqlite3.Connection, company_id: int) -> dict:
    row = con.execute("SELECT * FROM company_settings WHERE company_id = ?", (company_id,)).fetchone()
    if row is None:
        con.execute("INSERT OR IGNORE INTO company_settings (company_id) VALUES (?)", (company_id,))
        row = con.execute("SELECT * FROM company_settings WHERE company_id = ?", (company_id,)).fetchone()
    return dict(row)


def save_settings(con: sqlite3.Connection, company_id: int, values: dict) -> None:
    get_settings(con, company_id)
    sets = ", ".join(f"{f} = ?" for f in SETTING_FIELDS)
    con.execute(f"UPDATE company_settings SET {sets} WHERE company_id = ?",
                [values[f] for f in SETTING_FIELDS] + [company_id])


def current_rates(con: sqlite3.Connection, company_id: int) -> Rates:
    s = get_settings(con, company_id)
    return Rates(Decimal(s["transport_pct"]), Decimal(s["markup_pct"]), Decimal(s["vat_pct"]))


# --- Narx bazasi ------------------------------------------------------------

def replace_prices(con: sqlite3.Connection, company_id: int, rows: list[PriceRow]) -> None:
    """Eski narxlar arxivga o'tadi (active = 0), yangilari faol bo'ladi."""
    now = _now()
    con.execute("UPDATE prices SET active = 0 WHERE active = 1 AND company_id = ?", (company_id,))
    con.executemany(
        "INSERT INTO prices (company_id, code, name, unit, price, supplier, price_date, active, uploaded_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)",
        [(company_id, r.code, r.name, r.unit, str(r.price), r.supplier, r.price_date, now) for r in rows],
    )


def active_prices(con: sqlite3.Connection, company_id: int) -> list[sqlite3.Row]:
    return con.execute("SELECT * FROM prices WHERE active = 1 AND company_id = ? ORDER BY name",
                       (company_id,)).fetchall()


def price_items(con: sqlite3.Connection, company_id: int) -> list[PriceItem]:
    return [PriceItem(r["code"], r["name"], r["unit"], Decimal(r["price"])) for r in active_prices(con, company_id)]


# --- Smetalar ---------------------------------------------------------------

def create_estimate(con: sqlite3.Connection, company_id: int, object_name: str, lines: list[PricedLine],
                    rates: Rates, status: str) -> int:
    cur = con.execute(
        "INSERT INTO estimates (company_id, object_name, created_at, status, transport_pct, markup_pct, vat_pct) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (company_id, object_name, _now(), status, str(rates.transport_pct), str(rates.markup_pct),
         str(rates.vat_pct)),
    )
    estimate_id = cur.lastrowid
    con.executemany(
        "INSERT INTO estimate_lines (estimate_id, pos, section, code, name, unit, qty, price, source, "
        "matched_name, note) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [(estimate_id, i, l.section, l.code, l.name, l.unit, str(l.qty),
          None if l.price is None else str(l.price), l.source, l.matched_name, l.note)
         for i, l in enumerate(lines, start=1)],
    )
    return estimate_id


def get_estimate(con: sqlite3.Connection, company_id: int, estimate_id: int) -> dict | None:
    row = con.execute("SELECT * FROM estimates WHERE id = ? AND company_id = ?",
                      (estimate_id, company_id)).fetchone()
    return dict(row) if row else None


def estimate_rates(estimate: dict) -> Rates:
    return Rates(Decimal(estimate["transport_pct"]), Decimal(estimate["markup_pct"]), Decimal(estimate["vat_pct"]))


def estimate_lines(con: sqlite3.Connection, estimate_id: int) -> list[PricedLine]:
    rows = con.execute("SELECT * FROM estimate_lines WHERE estimate_id = ? ORDER BY pos", (estimate_id,))
    return [PricedLine(section=r["section"], code=r["code"], name=r["name"], unit=r["unit"],
                       qty=Decimal(r["qty"]), price=None if r["price"] is None else Decimal(r["price"]),
                       source=r["source"], note=r["note"], matched_name=r["matched_name"], id=r["id"])
            for r in rows]


def set_line_price(con: sqlite3.Connection, estimate_id: int, line_id: int, price: Decimal) -> None:
    con.execute("UPDATE estimate_lines SET price = ?, source = 'manual' WHERE id = ? AND estimate_id = ?",
                (str(price), line_id, estimate_id))


def set_status(con: sqlite3.Connection, estimate_id: int, status: str) -> None:
    con.execute("UPDATE estimates SET status = ? WHERE id = ?", (status, estimate_id))


def list_estimates(con: sqlite3.Connection, company_id: int, limit: int = 50) -> list[sqlite3.Row]:
    return con.execute("SELECT * FROM estimates WHERE company_id = ? ORDER BY id DESC LIMIT ?",
                       (company_id, limit)).fetchall()


# --- Tekshiruvlar (yuklangan smetalar) --------------------------------------

def save_audit(con: sqlite3.Connection, company_id: int, user_id: int, filename: str, data: bytes,
               errors: int, money_diff: Decimal, unlocked: bool = False) -> int:
    cur = con.execute(
        "INSERT INTO audits (company_id, user_id, filename, data, created_at, errors, money_diff, unlocked) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (company_id, user_id, filename, data, _now(), errors, str(money_diff), int(unlocked)))
    # har firma uchun oxirgi 50 tasi saqlanadi; ochish so'ralgan yoki alohida sotib olinganlari o'chirilmaydi
    con.execute("DELETE FROM audits WHERE company_id = ? AND id NOT IN "
                "(SELECT id FROM audits WHERE company_id = ? ORDER BY id DESC LIMIT 50) AND id NOT IN "
                "(SELECT audit_id FROM requests WHERE audit_id IS NOT NULL AND status != 'rejected')",
                (company_id, company_id))
    return cur.lastrowid


def get_audit(con: sqlite3.Connection, company_id: int, audit_id: int):
    return con.execute("SELECT * FROM audits WHERE id = ? AND company_id = ?", (audit_id, company_id)).fetchone()


def list_audits(con: sqlite3.Connection, company_id: int, limit: int = 20) -> list[sqlite3.Row]:
    return con.execute("SELECT id, filename, created_at, errors, money_diff FROM audits WHERE company_id = ? "
                       "ORDER BY id DESC LIMIT ?", (company_id, limit)).fetchall()


# --- Tariflar va so'rovlar ---------------------------------------------------

def add_request(con: sqlite3.Connection, company_id: int, user_id: int, kind: str, audit_id: int | None,
                phone: str) -> None:
    """Bir xil so'rov ikki marta yuborilsa, yangisi qo'shilmaydi, faqat telefon yangilanadi."""
    old = con.execute("SELECT id FROM requests WHERE company_id = ? AND kind = ? AND audit_id IS ? AND status = 'new'",
                      (company_id, kind, audit_id)).fetchone()
    if old:
        con.execute("UPDATE requests SET phone = ? WHERE id = ?", (phone, old["id"]))
        return
    con.execute("INSERT INTO requests (company_id, user_id, kind, audit_id, phone, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (company_id, user_id, kind, audit_id, phone, _now()))


def pending_request(con: sqlite3.Connection, company_id: int, audit_id: int) -> bool:
    return con.execute("SELECT 1 FROM requests WHERE company_id = ? AND audit_id = ? AND status = 'new'",
                       (company_id, audit_id)).fetchone() is not None


def new_requests(con: sqlite3.Connection) -> list[sqlite3.Row]:
    return con.execute(
        "SELECT r.*, c.name AS company, u.username, u.full_name, a.filename, a.money_diff FROM requests r "
        "JOIN companies c ON c.id = r.company_id LEFT JOIN users u ON u.id = r.user_id "
        "LEFT JOIN audits a ON a.id = r.audit_id WHERE r.status = 'new' ORDER BY r.id").fetchall()


def all_companies(con: sqlite3.Connection) -> list[sqlite3.Row]:
    return con.execute(
        "SELECT c.*, (SELECT COUNT(*) FROM users u WHERE u.company_id = c.id) AS users, "
        "(SELECT COUNT(*) FROM audits a WHERE a.company_id = c.id) AS audits FROM companies c "
        "ORDER BY c.id DESC").fetchall()


def set_plan(con: sqlite3.Connection, company_id: int, plan: str, until: str) -> None:
    con.execute("UPDATE companies SET plan = ?, plan_until = ? WHERE id = ?", (plan, until, company_id))


def approve_request(con: sqlite3.Connection, request_id: int) -> bool:
    r = con.execute("SELECT * FROM requests WHERE id = ? AND status = 'new'", (request_id,)).fetchone()
    if r is None:
        return False
    if r["kind"] == "check":
        con.execute("UPDATE audits SET unlocked = 1 WHERE id = ? AND company_id = ?", (r["audit_id"], r["company_id"]))
    else:
        c = con.execute("SELECT plan, plan_until FROM companies WHERE id = ?", (r["company_id"],)).fetchone()
        # tarif almashsa, muddat bugundan boshlanadi (arzon tarif kunlari qimmatiga o'tib ketmasin)
        until = c["plan_until"] if c["plan"] == r["kind"] else ""
        set_plan(con, r["company_id"], r["kind"], plans.extended(until, plans.PERIOD_DAYS))
    con.execute("UPDATE requests SET status = 'done' WHERE id = ?", (request_id,))
    return True


def reject_request(con: sqlite3.Connection, request_id: int) -> None:
    con.execute("UPDATE requests SET status = 'rejected' WHERE id = ? AND status = 'new'", (request_id,))

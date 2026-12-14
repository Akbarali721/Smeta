"""SQLite ma'lumotlar bazasi. Pul TEXT ko'rinishida saqlanadi (Decimal yo'qolmasin)."""
from __future__ import annotations

import os
import sqlite3
from datetime import datetime
from decimal import Decimal
from pathlib import Path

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
"""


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
    with connect() as con:
        con.executescript(SCHEMA)


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


# --- Sozlamalar -------------------------------------------------------------

SETTING_FIELDS = ["company_name", "inn", "address", "phone", "bank", "director",
                  "transport_pct", "markup_pct", "vat_pct"]


def get_settings(con: sqlite3.Connection) -> dict:
    return dict(con.execute("SELECT * FROM settings WHERE id = 1").fetchone())


def save_settings(con: sqlite3.Connection, values: dict) -> None:
    sets = ", ".join(f"{f} = ?" for f in SETTING_FIELDS)
    con.execute(f"UPDATE settings SET {sets} WHERE id = 1", [values[f] for f in SETTING_FIELDS])


def current_rates(con: sqlite3.Connection) -> Rates:
    s = get_settings(con)
    return Rates(Decimal(s["transport_pct"]), Decimal(s["markup_pct"]), Decimal(s["vat_pct"]))


# --- Narx bazasi ------------------------------------------------------------

def replace_prices(con: sqlite3.Connection, rows: list[PriceRow]) -> None:
    """Eski narxlar arxivga o'tadi (active = 0), yangilari faol bo'ladi."""
    now = _now()
    con.execute("UPDATE prices SET active = 0 WHERE active = 1")
    con.executemany(
        "INSERT INTO prices (code, name, unit, price, supplier, price_date, active, uploaded_at) "
        "VALUES (?, ?, ?, ?, ?, ?, 1, ?)",
        [(r.code, r.name, r.unit, str(r.price), r.supplier, r.price_date, now) for r in rows],
    )


def active_prices(con: sqlite3.Connection) -> list[sqlite3.Row]:
    return con.execute("SELECT * FROM prices WHERE active = 1 ORDER BY name").fetchall()


def price_items(con: sqlite3.Connection) -> list[PriceItem]:
    return [PriceItem(r["code"], r["name"], r["unit"], Decimal(r["price"])) for r in active_prices(con)]


# --- Smetalar ---------------------------------------------------------------

def create_estimate(con: sqlite3.Connection, object_name: str, lines: list[PricedLine],
                    rates: Rates, status: str) -> int:
    cur = con.execute(
        "INSERT INTO estimates (object_name, created_at, status, transport_pct, markup_pct, vat_pct) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (object_name, _now(), status, str(rates.transport_pct), str(rates.markup_pct), str(rates.vat_pct)),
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


def get_estimate(con: sqlite3.Connection, estimate_id: int) -> dict | None:
    row = con.execute("SELECT * FROM estimates WHERE id = ?", (estimate_id,)).fetchone()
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


def list_estimates(con: sqlite3.Connection, limit: int = 50) -> list[sqlite3.Row]:
    return con.execute("SELECT * FROM estimates ORDER BY id DESC LIMIT ?", (limit,)).fetchall()

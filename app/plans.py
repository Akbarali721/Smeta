"""Tariflar: narxlar, muddatlar va qaysi amal pullik ekani — hammasi shu faylda."""
from __future__ import annotations

import os
import re
from datetime import date, timedelta

# Narxni o'zgartirish uchun faqat shu raqamlarni tahrirlang (so'm)
PRICE_CHECK = 39_000          # bitta smetaning xatolari va tuzatilgan fayli
PRICE_PTO = 249_000           # oyiga
PRICE_FIRMA = 699_000         # oyiga
PRICE_PRORAB_WEEK = 29_000    # "Brigada hisobi" — hali sotuvda emas
PRICE_PRORAB_MONTH = 79_000

FIRMA_MAX_USERS = 5
PERIOD_DAYS = 30

PLANS = ("free", "pto", "firma")
PLAN_LABELS = {"free": "Bepul", "pto": "PTO", "firma": "Firma"}
REQUEST_LABELS = {"check": "Bitta smeta", "pto": "PTO, 1 oy", "firma": "Firma, 1 oy"}

_KP = re.compile(r"^/smeta/\d+/kp$")


def today() -> str:
    return date.today().isoformat()


def is_active(plan: str, until: str) -> bool:
    return plan in ("pto", "firma") and until >= today()


def extended(until: str, days: int) -> str:
    """Muddat hali tugamagan bo'lsa, unga qo'shiladi; tugagan bo'lsa, bugundan boshlanadi."""
    start = max(until or "", today())
    return (date.fromisoformat(start) + timedelta(days=days)).isoformat()


def needs_plan(method: str, path: str) -> bool:
    """Pullik amallar: smeta va narx bazasini yaratish/o'zgartirish, KP. Eski ma'lumotni ko'rish bepul."""
    if _KP.match(path):
        return True
    return method == "POST" and (path in ("/smeta", "/narxlar") or path.startswith("/smeta/"))


def admin_login() -> str:
    return os.environ.get("SMETA_ADMIN", "").strip()


def is_admin(username: str) -> bool:
    return bool(admin_login()) and username.casefold() == admin_login().casefold()


def contact() -> str:
    """To'lov va savollar uchun aloqa (telefon yoki Telegram), "Tariflar" sahifasida ko'rinadi."""
    return os.environ.get("SMETA_CONTACT", "").strip()

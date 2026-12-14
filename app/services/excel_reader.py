"""Materiallar shablonini va narx ro'yxatini Excel'dan o'qish."""
from __future__ import annotations

import io
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill

from ..domain.models import Line

MAX_ROWS = 2000
MAX_BYTES = 5 * 1024 * 1024

ALLOWED_UNITS = ["t", "kg", "m", "m²", "m³", "dona", "l", "komplekt"]
UNIT_ALIASES = {
    "т": "t", "тн": "t", "тонна": "t",
    "кг": "kg",
    "м": "m", "п.м": "m", "пм": "m", "m.p": "m",
    "m2": "m²", "м2": "m²", "м²": "m²", "kv.m": "m²",
    "m3": "m³", "м3": "m³", "м³": "m³", "kub.m": "m³",
    "шт": "dona", "шт.": "dona", "dona.": "dona", "ta": "dona",
    "л": "l", "litr": "l",
    "компл": "komplekt", "компл.": "komplekt", "kompl": "komplekt", "к-т": "komplekt",
}

LINE_HEADERS = ["Bo'lim", "Material kodi", "Material nomi", "O'lchov birligi", "Miqdor", "Izoh"]
PRICE_HEADERS = ["Material kodi", "Material nomi", "O'lchov birligi", "Narx (so'm, QQSsiz)", "Yetkazib beruvchi", "Narx sanasi"]


class ExcelError(Exception):
    """Faylni umuman o'qib bo'lmaganda."""


@dataclass
class PriceRow:
    code: str
    name: str
    unit: str
    price: Decimal
    supplier: str
    price_date: str


def normalize_unit(raw: object) -> str:
    text = _text(raw).lower().replace(" ", "")
    if text in ALLOWED_UNITS:
        return text
    return UNIT_ALIASES.get(text, text)


def parse_decimal(raw: object) -> Decimal | None:
    if raw is None or raw == "":
        return None
    if isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float, Decimal)):
        return Decimal(str(raw))
    text = str(raw).strip().replace(" ", "").replace(" ", "").replace(",", ".")
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def _text(raw: object) -> str:
    if raw is None:
        return ""
    if isinstance(raw, float) and raw.is_integer():
        raw = int(raw)
    return str(raw).strip()


def _open_rows(data: bytes) -> list[tuple]:
    if len(data) > MAX_BYTES:
        raise ExcelError("Fayl 5 MB dan katta.")
    try:
        wb = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
    except Exception as exc:  # noqa: BLE001 - openpyxl turli xatolar chiqaradi
        raise ExcelError("Faylni o'qib bo'lmadi. Faqat .xlsx formatdagi Excel fayl yuklang.") from exc
    ws = wb.worksheets[0]
    rows = list(ws.iter_rows(min_row=2, values_only=True))
    wb.close()
    if len(rows) > MAX_ROWS:
        raise ExcelError(f"Faylda {MAX_ROWS} tadan ko'p qator bor.")
    return rows


def read_lines(data: bytes) -> tuple[list[Line], list[str]]:
    """Materiallar shablonini o'qiydi. Qaytaradi: (qatorlar, xatolar ro'yxati)."""
    rows = _open_rows(data)
    lines: list[Line] = []
    errors: list[str] = []
    for i, row in enumerate(rows, start=2):
        cells = list(row) + [None] * (6 - len(row))
        section, code, name, unit, qty, note = cells[:6]
        if all(_text(c) == "" for c in cells[:6]):
            continue
        row_errors = []
        if not _text(name):
            row_errors.append("material nomi bo'sh")
        unit_n = normalize_unit(unit)
        if not unit_n:
            row_errors.append("o'lchov birligi bo'sh")
        elif unit_n not in ALLOWED_UNITS:
            row_errors.append(f"o'lchov birligi \"{_text(unit)}\" ruxsat etilmagan ({', '.join(ALLOWED_UNITS)})")
        qty_d = parse_decimal(qty)
        if qty_d is None:
            row_errors.append("miqdor son emas yoki bo'sh")
        elif qty_d <= 0:
            row_errors.append("miqdor noldan katta bo'lishi kerak")
        if row_errors:
            errors.append(f"{i}-qator: " + "; ".join(row_errors))
            continue
        lines.append(Line(row=i, section=_text(section), code=_text(code), name=_text(name),
                          unit=unit_n, qty=qty_d, note=_text(note)))
    if not lines and not errors:
        errors.append("Faylda birorta ham material topilmadi (2-qatordan boshlab to'ldiring).")
    return lines, errors


def read_prices(data: bytes) -> tuple[list[PriceRow], list[str]]:
    """Narx ro'yxatini o'qiydi."""
    rows = _open_rows(data)
    result: list[PriceRow] = []
    errors: list[str] = []
    for i, row in enumerate(rows, start=2):
        cells = list(row) + [None] * (6 - len(row))
        code, name, unit, price, supplier, price_date = cells[:6]
        if all(_text(c) == "" for c in cells[:6]):
            continue
        row_errors = []
        if not _text(name):
            row_errors.append("material nomi bo'sh")
        unit_n = normalize_unit(unit)
        if unit_n not in ALLOWED_UNITS:
            row_errors.append(f"o'lchov birligi \"{_text(unit)}\" ruxsat etilmagan")
        price_d = parse_decimal(price)
        if price_d is None or price_d < 0:
            row_errors.append("narx son emas yoki manfiy")
        if row_errors:
            errors.append(f"{i}-qator: " + "; ".join(row_errors))
            continue
        if isinstance(price_date, (datetime, date)):
            price_date = price_date.strftime("%d.%m.%Y")
        result.append(PriceRow(code=_text(code), name=_text(name), unit=unit_n, price=price_d,
                               supplier=_text(supplier), price_date=_text(price_date)))
    if not result and not errors:
        errors.append("Narx ro'yxatida birorta ham qator topilmadi.")
    return result, errors


def _template(headers: list[str], widths: list[int], examples: list[list]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Materiallar" if headers is LINE_HEADERS else "Narxlar"
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F4E78")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for ex in examples:
        ws.append(ex)
    for col, w in zip("ABCDEF", widths):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = "A2"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def lines_template() -> bytes:
    return _template(LINE_HEADERS, [16, 16, 40, 14, 12, 30], [
        ["Poydevor", "ARM-A500-12", "Armatura A500C Ø12", "t", 4.85, "Kolonnalar uchun"],
        ["Poydevor", "BET-B25", "Beton B25 (M350)", "m³", 120, ""],
    ])


def prices_template() -> bytes:
    return _template(PRICE_HEADERS, [16, 40, 14, 20, 24, 14], [
        ["ARM-A500-12", "Armatura A500C Ø12", "t", 9800000, "Namuna MChJ", "01.12.2026"],
        ["BET-B25", "Beton B25 (M350)", "m³", 950000, "Namuna MChJ", "01.12.2026"],
    ])

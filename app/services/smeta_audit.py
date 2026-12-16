"""Tayyor ShNK (resurs usulidagi) smetani tekshirish.

Kutilgan tuzilish (ko'p tashkilotlarda shunday):
  № | Shifr / kod | Nomi | O'lch. | Miqdor: 1 birlikka | Miqdor: loyiha bo'yicha | Narx: 1 birlikka | Summa
Qator turlari:
  bo'lim     — "РАЗДЕЛ ..." / "Bo'lim ..."
  norma      — ish (masalan Е1606-007-01): birlik va miqdor bor, narx/summa yo'q
  resurs     — norma ostidagi qator, raqami "1.1", "11. 3": norma × hajm = loyiha miqdori
  pozitsiya  — alohida material/uskuna (С1-1, ЦЕНА): miqdor × narx = summa
  yakuniy    — birligi "СУМ": ВСЕГО ЗАТРАТ, ИТОГО ..., НДС va h.k.
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from openpyxl import load_workbook
from openpyxl.comments import Comment
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from ..domain.norms import REGION_RATES

MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 5000

SUB_NO = re.compile(r"^\s*\d+\s*\.\s*\d+\s*$")
SECTION = re.compile(r"^\s*(РАЗДЕЛ|раздел|Раздел|BO'LIM|Bo'lim|БЎЛИМ|Бўлим)\b")
LABOR_UNITS = {"ЧЕЛ-Ч", "ЧЕЛ.-Ч", "ЧЕЛ.Ч", "ЧЕЛ-ЧАС", "KISHI-SOAT", "КИШИ-СОАТ"}
SUM_UNITS = {"СУМ", "SO'M", "СЎМ", "СУМОВ"}
KG_UNITS = {"КГ", "KG"}


class AuditError(Exception):
    pass


@dataclass
class Finding:
    level: str                  # "error" | "warn" | "info"
    row: int | None
    pos: str
    name: str
    msg: str                    # o'zbekcha shablon (tarjima kaliti)
    params: dict = field(default_factory=dict)
    diff: Decimal | None = None  # summa bo'yicha farq (to'g'ri − faylda)
    fixes: list = field(default_factory=list)   # [(qator, ustun, yangi formula), ...]


@dataclass
class AuditResult:  # noqa: D101
    sheet: str
    rows: int
    works: int
    resources: int
    items: int
    labor_total: Decimal
    materials_total: Decimal
    file_total: Decimal | None
    findings: list[Finding]
    summary_rows: list = field(default_factory=list)   # yakuniy qatorlar raqamlari
    total_col: int = 0

    @property
    def errors(self):
        return [f for f in self.findings if f.level == "error"]

    @property
    def warnings(self):
        return [f for f in self.findings if f.level == "warn"]

    @property
    def infos(self):
        return [f for f in self.findings if f.level == "info"]

    @property
    def money_diff(self) -> Decimal:
        return sum((f.diff for f in self.errors if f.diff is not None), Decimal("0"))


def _num(v) -> Decimal | None:
    if v is None:
        return None
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        try:
            return Decimal(repr(v)) if isinstance(v, float) else Decimal(v)
        except InvalidOperation:
            return None
    s = str(v).strip().replace("\xa0", "").replace(" ", "").replace(",", ".")
    if not s:
        return None
    try:
        d = Decimal(s)
    except InvalidOperation:
        return None
    return d if d.is_finite() else None


def _txt(v) -> str:
    return "" if v is None else re.sub(r"\s+", " ", str(v)).strip()


def _fmt(d: Decimal | None) -> str:
    if d is None:
        return "—"
    q = d.quantize(Decimal("0.01")) if abs(d) >= 1 else d.normalize()
    s = f"{q:,.2f}" if abs(d) >= 1 else format(q, "f")
    if abs(d) >= 1:
        s = s.rstrip("0").rstrip(".") if "." in s else s
    return s.replace(",", " ").replace(".", ",")


def _close(a: Decimal, b: Decimal, rel: str = "0.005", abs_: str = "1") -> bool:
    return abs(a - b) <= max(Decimal(abs_), abs(b) * Decimal(rel))


def _find_layout(ws) -> tuple[int, int]:
    """(nomi ustuni, ma'lumot boshlanadigan qator)."""
    name_col = None
    header_row = None
    for r_idx, row in enumerate(ws.iter_rows(min_row=1, max_row=min(ws.max_row, 40), values_only=True), 1):
        for c_idx, v in enumerate(row, 1):
            t = _txt(v).lower()
            if t.startswith("наименование") or t.startswith("nomi") or t.startswith("ish va xarajatlar"):
                name_col, header_row = c_idx, r_idx
                break
        if name_col:
            break
    if not name_col:
        raise AuditError("Smeta sarlavhasi topilmadi: \"Наименование работ\" ustuni bo'lishi kerak.")
    start = header_row + 1
    # sarlavha ostidagi "1 2 3 4 ..." raqamlash qatorini o'tkazib yuboramiz
    for r_idx, row in enumerate(ws.iter_rows(min_row=header_row + 1, max_row=header_row + 6, values_only=True),
                                header_row + 1):
        nums = [v for v in row if v is not None and _txt(v) != ""]
        if len(nums) >= 4 and all(_txt(v).isdigit() for v in nums):
            ints = [int(_txt(v)) for v in nums]
            if ints == list(range(ints[0], ints[0] + len(ints))):
                start = r_idx + 1
                break
    return name_col, start


def audit_estimate(data: bytes) -> AuditResult:
    if len(data) > MAX_BYTES:
        raise AuditError("Fayl 5 MB dan katta.")
    try:
        wb = load_workbook(io.BytesIO(data), data_only=True, read_only=False)
    except Exception as exc:  # noqa: BLE001 — har qanday buzuq fayl
        raise AuditError("Faylni o'qib bo'lmadi. Faqat .xlsx formatdagi Excel fayl yuklang.") from exc
    ws = wb.worksheets[0]
    if ws.max_row > MAX_ROWS:
        raise AuditError(f"Faylda {MAX_ROWS} tadan ko'p qator bor.")
    name_col, start = _find_layout(ws)
    c_no, c_code, c_name, c_unit = name_col - 2, name_col - 1, name_col, name_col + 1
    c_q1, c_q2, c_price, c_total = name_col + 2, name_col + 3, name_col + 4, name_col + 5

    def cell(row, c):
        return row[c - 1] if 1 <= c <= len(row) else None

    L = get_column_letter
    parent_row: int | None = None

    findings: list[Finding] = []
    labor = materials = Decimal("0")
    works = resources = items = 0
    parent_qty: Decimal | None = None
    parent_name = ""
    labor_rates: set[Decimal] = set()
    seen_no: dict[str, int] = {}
    seen_sections: dict[str, int] = {}
    summary: list[tuple[int, str, Decimal | None, Decimal | None]] = []
    item_totals: list[tuple[int, str, Decimal]] = []

    for r_idx, row in enumerate(ws.iter_rows(min_row=start, values_only=True), start):
        no, code, name, unit = (_txt(cell(row, c)) for c in (c_no, c_code, c_name, c_unit))
        q1, q2, price, total = (_num(cell(row, c)) for c in (c_q1, c_q2, c_price, c_total))
        U = unit.upper().replace(" ", "")
        label = name or no
        if not label:
            continue
        if SECTION.match(no) or SECTION.match(name):
            title = (no + " " + name).strip()
            m = re.search(r"\d+", title)
            key = m.group(0) if m else re.sub(r"\W+", "", title.upper())
            if key in seen_sections:
                findings.append(Finding("warn", r_idx, "", title, "Bo'lim raqami takrorlangan ({row}-qatordagi bilan bir xil)",
                                        {"row": seen_sections[key]}))
            seen_sections[key] = r_idx
            continue
        if U in SUM_UNITS or (not unit and total is not None and not no and not code and
                              re.match(r"^(ИТОГО|ВСЕГО|НДС|JAMI|QQS)", name.upper())):
            summary.append((r_idx, name, q1, total))
            continue
        if not unit:
            continue
        is_sub = bool(SUB_NO.match(no))
        if not is_sub and price is None and total is None:
            # norma (ish) qatori
            works += 1
            parent_qty, parent_name, parent_row = q1, name, r_idx
            if not code:
                findings.append(Finding("warn", r_idx, no, name, "Ish qatorida ShNK norma kodi ko'rsatilmagan"))
            if no:
                if no in seen_no:
                    findings.append(Finding("warn", r_idx, no, name, "Tartib raqami {no} takrorlangan ({row}-qatorda ham bor)",
                                            {"no": no, "row": seen_no[no]}))
                seen_no[no] = r_idx
            continue
        if is_sub:
            resources += 1
            if parent_qty is not None and q1 is not None and q2 is not None:
                expected_q = q1 * parent_qty
                if not _close(q2, expected_q, rel="0.005", abs_="0.000001"):
                    fix = None
                    if price is not None:
                        fix = (expected_q * price - (total if total is not None else q2 * price)).quantize(Decimal("0.01"))
                    cell_fixes = [(r_idx, c_q2, f"={L(c_q1)}{r_idx}*{L(c_q1)}{parent_row}")]
                    if price is not None:
                        cell_fixes.append((r_idx, c_total, f"={L(c_price)}{r_idx}*{L(c_q2)}{r_idx}"))
                    findings.append(Finding("error", r_idx, no, name,
                                            "Loyiha miqdori noto'g'ri: norma {q1} × hajm {vol} = {exp}, faylda {got}",
                                            {"q1": _fmt(q1), "vol": _fmt(parent_qty), "exp": _fmt(expected_q),
                                             "got": _fmt(q2)}, fix, cell_fixes))
            if q2 is not None and price is not None and total is not None and not _close(total, q2 * price, rel="0.00001"):
                findings.append(Finding("error", r_idx, no, name, "Summa noto'g'ri: {q} × {p} = {exp}, faylda {got}",
                                        {"q": _fmt(q2), "p": _fmt(price), "exp": _fmt(q2 * price), "got": _fmt(total)},
                                        (q2 * price - total).quantize(Decimal("0.01")),
                                        [(r_idx, c_total, f"={L(c_price)}{r_idx}*{L(c_q2)}{r_idx}")]))
            if U in LABOR_UNITS:
                labor += total or Decimal("0")
                if price is not None:
                    labor_rates.add(price)
            else:
                materials += total or Decimal("0")
            if U in KG_UNITS and price is not None and price >= Decimal("1000000"):
                findings.append(Finding("warn", r_idx, no, name,
                                        "Birlik \"{unit}\", lekin narx {p} — tonna narxiga o'xshaydi. Birlikni tekshiring",
                                        {"unit": unit, "p": _fmt(price)}))
            continue
        # alohida pozitsiya (material yoki uskuna)
        items += 1
        materials += total or Decimal("0")
        if total is not None:
            item_totals.append((r_idx, no or name, total))
        if q1 is not None and price is not None and total is not None and not _close(total, q1 * price, rel="0.00001"):
            findings.append(Finding("error", r_idx, no, name, "Summa noto'g'ri: {q} × {p} = {exp}, faylda {got}",
                                    {"q": _fmt(q1), "p": _fmt(price), "exp": _fmt(q1 * price), "got": _fmt(total)},
                                    (q1 * price - total).quantize(Decimal("0.01")),
                                    [(r_idx, c_total, f"={L(c_q1)}{r_idx}*{L(c_price)}{r_idx}")]))
        if U in KG_UNITS and price is not None and price >= Decimal("1000000"):
            findings.append(Finding("warn", r_idx, no, name,
                                    "Birlik \"{unit}\", lekin narx {p} — tonna narxiga o'xshaydi. Birlikni tekshiring",
                                    {"unit": unit, "p": _fmt(price)}))

    if works == 0 and items == 0:
        raise AuditError("Faylda smeta qatorlari topilmadi. Resurs usulidagi ShNK smetasini yuklang.")

    labor = labor.quantize(Decimal("0.01"))
    materials = materials.quantize(Decimal("0.01"))
    file_total = _check_summary(summary, labor, materials, findings)
    _check_equipment(summary, item_totals, findings)

    for rate in sorted(labor_rates):
        nearest = min(REGION_RATES.items(), key=lambda kv: abs(kv[1] - rate))
        findings.append(Finding("info", None, "", "",
                                "Ish haqi stavkasi {rate} so'm/soat. ShNK bo'yicha (2026 III chorak): eng yaqini — {region} {nrate}; Toshkent shahri {tash}",
                                {"rate": _fmt(rate), "region": nearest[0], "nrate": _fmt(nearest[1]),
                                 "tash": _fmt(REGION_RATES["Toshkent shahri"])}))
    order = {"error": 0, "warn": 1, "info": 2}
    findings.sort(key=lambda f: (order[f.level], f.row or 0))
    return AuditResult(ws.title, ws.max_row, works, resources, items, labor, materials, file_total, findings,
                       [r for r, *_ in summary], c_total)


def _check_summary(summary, labor: Decimal, materials: Decimal, findings: list[Finding]) -> Decimal | None:
    """Yakuniy qatorlarni ketma-ket tekshirish: ИТОГО/ВСЕГО = oldingi jami + oradagi qatorlar."""
    if not summary:
        return None
    known: list[Decimal] = [labor, materials]
    anchor: Decimal | None = None
    pending = Decimal("0")
    components: list[tuple[int, str, Decimal]] = []
    first_total_row = None
    last_total = None

    def total_line(name: str) -> bool:
        return name.upper().startswith(("ИТОГО", "ВСЕГО", "JAMI"))

    for r_idx, name, pct, value in summary:
        n = name.upper()
        if value is None:
            continue
        if n.startswith("ВСЕГО ЗАТРАТ") or n.startswith("JAMI XARAJAT"):
            anchor, first_total_row = value, r_idx
            known.append(value)
            continue
        if anchor is not None and first_total_row is not None and pending == 0 and (
                "ТРУДА" in n or "ЭКСПЛУАТАЦИЯ" in n or "МАТЕРИАЛ" in n and "ВОЗВРАТ" not in n):
            components.append((r_idx, name, value))
            if "ТРУДА" in n and not _close(value, labor, rel="0.000001"):
                findings.append(Finding("error", r_idx, "", name, "Yakuniy qator: qatorlar bo'yicha {exp}, faylda {got}",
                                        {"exp": _fmt(labor), "got": _fmt(value)}, labor - value))
            if "МАТЕРИАЛ" in n and not _close(value, materials, rel="0.000001"):
                findings.append(Finding("error", r_idx, "", name, "Yakuniy qator: qatorlar bo'yicha {exp}, faylda {got}",
                                        {"exp": _fmt(materials), "got": _fmt(value)}, materials - value))
            continue
        if components:
            s = sum(v for _, _, v in components)
            if not _close(s, anchor, rel="0.000001"):
                findings.append(Finding("error", first_total_row, "", "ВСЕГО ЗАТРАТ",
                                        "Yakuniy qator: tarkibiy qismlar yig'indisi {exp}, faylda {got}",
                                        {"exp": _fmt(s), "got": _fmt(anchor)}))
            components = []
        if pct is not None and Decimal("0") < pct < Decimal("1"):
            if not any(_close(value, pct * base, rel="0.0001") for base in known + ([anchor] if anchor else [])):
                findings.append(Finding("error", r_idx, "", name,
                                        "Foiz hisobi mos kelmadi: {pct}% hech qaysi jami summaga to'g'ri kelmaydi",
                                        {"pct": _fmt(pct * 100)}))
        if total_line(name) and anchor is not None:
            expected = anchor + pending
            if not _close(value, expected, rel="0.000001"):
                findings.append(Finding("error", r_idx, "", name,
                                        "Yakuniy qator: oldingi jami + qo'shimchalar = {exp}, faylda {got}",
                                        {"exp": _fmt(expected), "got": _fmt(value)}, expected - value))
            anchor, pending = value, Decimal("0")
            last_total = value
        else:
            sign = -1 if ("МИНУС" in n or "ВОЗВРАТ" in n or "AYIR" in n) else 1
            pending += sign * value
        known.append(value)
    return last_total if last_total is not None else anchor


def _subset_matching(values: list[int], target: int) -> list[int] | None:
    """Yig'indisi target ga teng bo'lgan indekslar (meet-in-the-middle, ≤ 40 ta qiymat)."""
    if not values or len(values) > 40:
        return None
    half = len(values) // 2
    left, right = list(enumerate(values[:half])), list(enumerate(values[half:], half))

    def sums(part):
        out = {0: ()}
        for idx, v in part:
            for s_, path in list(out.items()):
                out.setdefault(s_ + v, path + (idx,))
        return out

    ls, rs = sums(left), sums(right)
    for s_, path in ls.items():
        rest = rs.get(target - s_)
        if rest is not None and (path or rest):
            return list(path + rest)
    return None


def _check_equipment(summary, item_totals, findings: list[Finding]) -> None:
    """ОБОРУДОВАНИЕ summasi materiallar ichidagi pozitsiyalardan iborat bo'lsa — ikki marta hisob xavfi."""
    equip = next(((r, n, v) for r, n, _p, v in summary
                  if v and "ОБОРУДОВАНИЕ" in n.upper() and "ТРАНСПОРТ" not in n.upper()), None)
    if not equip:
        return
    r_idx, name, value = equip
    idx = _subset_matching([int(t * 100) for _, _, t in item_totals], int(value * 100))
    if not idx:
        return
    rows = ", ".join(str(item_totals[i][0]) for i in sorted(idx))
    transport = next(((p, v) for _r, n, p, v in summary
                      if v and "ТРАНСПОРТ" in n.upper() and "ОБОРУДОВАН" in n.upper()), None)
    if transport:
        findings.append(Finding("warn", r_idx, "", name,
                                "Uskunalar ({rows}-qatorlar) materiallar summasiga ham kirgan; materiallarga transport qo'shilgan, "
                                "uskunaga esa yana alohida transport hisoblangan — ikki marta bo'lishi mumkin ({amount})",
                                {"rows": rows, "amount": _fmt(transport[1])}, -transport[1]))
    else:
        findings.append(Finding("warn", r_idx, "", name,
                                "Uskunalar ({rows}-qatorlar) materiallar summasiga ham kirgan — ikki marta hisoblanmaganini tekshiring",
                                {"rows": rows}))


YELLOW = PatternFill("solid", fgColor="FFF2A8")


def build_corrected(data: bytes, result: AuditResult, tr) -> tuple[bytes, int]:
    """Asl faylga tuzatishlarni yozadi: xato kataklarga to'g'ri formula, sariq rang, izoh.
    Oxiriga barcha topilmalar ro'yxati bilan yangi varaq qo'shiladi. (fayl, tuzatilgan kataklar soni)."""
    wb = load_workbook(io.BytesIO(data))
    ws = wb.worksheets[0]
    changed = 0
    for f in result.errors:
        for row, col, formula in f.fixes:
            c = ws.cell(row=row, column=col)
            old = c.value
            c.value = formula
            c.fill = YELLOW
            note = tr("Tuzatildi. Avval: {old}").format(old=old if old is not None else "—")
            c.comment = Comment(note + "\n" + tr(f.msg).format(**{k: tr(v) if isinstance(v, str) else v
                                                               for k, v in f.params.items()}), "Narxon")
            changed += 1
    constant_summary = [r for r in result.summary_rows
                        if isinstance(ws.cell(row=r, column=result.total_col).value, (int, float))
                        and ws.cell(row=r, column=result.total_col).value]
    report = wb.create_sheet(tr("Tekshiruv natijasi")[:31])
    report.append([tr("Daraja"), tr("Qator"), "№", tr("Nomi"), tr("Izoh"), tr("Farq, so'm")])
    for cell in report[1]:
        cell.font = Font(bold=True)
    level_name = {"error": tr("Xato"), "warn": tr("Tekshirish kerak"), "info": tr("Ma'lumot uchun")}
    for f in result.findings:
        params = {k: tr(v) if isinstance(v, str) else v for k, v in f.params.items()}
        report.append([level_name[f.level], f.row, f.pos, f.name, tr(f.msg).format(**params),
                       float(f.diff) if f.diff is not None else None])
        if f.level == "error":
            for cell in report[report.max_row]:
                cell.fill = YELLOW
    if constant_summary and changed:
        report.append([])
        report.append([tr("Diqqat: yakuniy qatorlar formulasiz yozilgan ({rows}-qatorlar). Ularni qo'lda qayta hisoblang.")
                       .format(rows=", ".join(map(str, constant_summary)))])
    for col, width in zip("ABCDEF", (16, 8, 8, 45, 90, 16)):
        report.column_dimensions[col].width = width
    wb.calculation.fullCalcOnLoad = True
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue(), changed

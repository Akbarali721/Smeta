"""Smetani formulali Excel faylga chiqarish."""
from __future__ import annotations

import io

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from ..domain.models import EstimateTotals, PricedLine, Rates
from ..domain.words import amount_in_words
from ..i18n import tr as _tr

THIN = Side(style="thin", color="999999")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
HEAD_FILL = PatternFill("solid", fgColor="1F4E78")
SECTION_FILL = PatternFill("solid", fgColor="DDEBF7")
MISSING_FILL = PatternFill("solid", fgColor="FCE4D6")
MONEY = '#,##0.00'
QTY = '#,##0.###'

SOURCE_LABELS = {
    "code": "kod bo'yicha", "name": "nom bo'yicha", "fuzzy": "o'xshash nom",
    "manual": "qo'lda kiritilgan", "missing": "topilmadi",
}


def build_estimate_xlsx(estimate: dict, settings: dict, lines: list[PricedLine],
                        totals: EstimateTotals, rates: Rates, lang: str = "uz") -> bytes:
    def T(text: str) -> str:
        return _tr(text, lang)

    wb = Workbook()
    ws = wb.active
    ws.title = T("Smeta")

    ws["A1"] = settings["company_name"] or T("Kompaniya nomi")
    ws["A1"].font = Font(bold=True, size=13)
    ws["A2"] = f"{T('LOKAL SMETA №')} {estimate['id']}"
    ws["A2"].font = Font(bold=True, size=14)
    ws["A3"] = f"{T('Obyekt:')} {estimate['object_name']}"
    ws["A4"] = f"{T('Sana:')} {estimate['created_at'][:10]}"

    headers = ["№"] + [T(h) for h in ("Bo'lim", "Material nomi", "O'lch. bir.", "Miqdor", "Narx (so'm)", "Summa (so'm)")]
    hr = 6
    for col, text in enumerate(headers, start=1):
        c = ws.cell(row=hr, column=col, value=text)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = HEAD_FILL
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = BOX

    row = hr + 1
    section_total_cells: list[str] = []
    n = 0
    sections: dict[str, list[PricedLine]] = {}
    for line in lines:
        sections.setdefault(line.section or T("Bo'limsiz"), []).append(line)

    for section, items in sections.items():
        ws.cell(row=row, column=2, value=section).font = Font(bold=True)
        for col in range(1, 8):
            ws.cell(row=row, column=col).fill = SECTION_FILL
            ws.cell(row=row, column=col).border = BOX
        row += 1
        first = row
        for line in items:
            n += 1
            values = [n, line.section, line.name, line.unit, float(line.qty),
                      None if line.price is None else float(line.price), f"=ROUND(E{row}*F{row},2)"]
            for col, v in enumerate(values, start=1):
                c = ws.cell(row=row, column=col, value=v)
                c.border = BOX
                if line.price is None:
                    c.fill = MISSING_FILL
            ws.cell(row=row, column=5).number_format = QTY
            ws.cell(row=row, column=6).number_format = MONEY
            ws.cell(row=row, column=7).number_format = MONEY
            ws.cell(row=row, column=3).alignment = Alignment(wrap_text=True)
            row += 1
        last = row - 1
        ws.cell(row=row, column=3, value=f"{T('Jami:')} {section}").font = Font(bold=True)
        c = ws.cell(row=row, column=7, value=f"=SUM(G{first}:G{last})")
        c.font = Font(bold=True)
        c.number_format = MONEY
        section_total_cells.append(f"G{row}")
        row += 2

    def total_row(label: str, formula: str, bold: bool = False) -> str:
        nonlocal row
        ws.cell(row=row, column=3, value=label).font = Font(bold=bold)
        c = ws.cell(row=row, column=7, value=formula)
        c.number_format = MONEY
        c.font = Font(bold=bold)
        ref = f"G{row}"
        row += 1
        return ref

    mat = total_row(T("Materiallar jami"), "=" + "+".join(section_total_cells) if section_total_cells else "=0", True)
    tr = total_row(f"{T('Transport xarajatlari')} {rates.transport_pct}%", f"=ROUND({mat}*{rates.transport_pct}/100,2)")
    mk = total_row(f"{T('Ustama')} {rates.markup_pct}%", f"=ROUND(({mat}+{tr})*{rates.markup_pct}/100,2)")
    vat = total_row(f"{T('QQS')} {rates.vat_pct}%", f"=ROUND(({mat}+{tr}+{mk})*{rates.vat_pct}/100,2)")
    total_row(T("UMUMIY JAMI"), f"=ROUND({mat}+{tr}+{mk}+{vat},0)", True)
    row += 1
    words_label = T("Jami summa so'z bilan:")
    ws.cell(row=row, column=1, value=f"{words_label} {amount_in_words(totals.total, lang)}")
    if totals.missing:
        row += 1
        ws.cell(row=row, column=1,
                value=T("DIQQAT: ba'zi materiallarning narxi topilmagan, smeta qoralama holatida.")).font = Font(
            bold=True, color="C00000")
    row += 3
    for label in ("Tuzdi:", "Tekshirdi:", "Tasdiqlayman:"):
        ws.cell(row=row, column=2, value=f"{T(label)} ____________________")
        row += 2

    for col, w in zip("ABCDEFG", [6, 16, 44, 10, 12, 16, 18]):
        ws.column_dimensions[col].width = w
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToHeight = 0

    ws2 = wb.create_sheet(T("Tekshirish kerak"))
    ws2.append(["№"] + [T(h) for h in ("Material nomi", "O'lch. bir.", "Narx manbai", "Bazadagi nom", "Narx (so'm)")])
    for cell in ws2[1]:
        cell.font = Font(bold=True)
    for i, line in enumerate(lines, start=1):
        if line.source in ("fuzzy", "manual", "missing"):
            ws2.append([i, line.name, line.unit, T(SOURCE_LABELS[line.source]), line.matched_name,
                        None if line.price is None else float(line.price)])
    for col, w in zip("ABCDEF", [6, 44, 10, 18, 44, 16]):
        ws2.column_dimensions[col].width = w

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()

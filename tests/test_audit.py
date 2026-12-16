import html
import io
import re
from decimal import Decimal as D

import pytest
from fastapi.testclient import TestClient

from tests.helpers import give_plan
from openpyxl import Workbook

from app.i18n import RU
from app.services.smeta_audit import AuditError, audit_estimate


def smeta_xlsx(body, summary):
    wb = Workbook()
    ws = wb.active
    ws.append(["ПОДРЯДЧИК: ООО Тест"])
    ws.append(["N п.п.", "Шифр", "Наименование работ и затрат", "Единица измерения", "Количество", None,
               "Сметная стоимость", None])
    ws.append([None, None, None, None, "на единицу", "по проекту", "на ед.", "общая"])
    ws.append([1, 2, 3, 4, 5, 6, 7, 8])
    for r in body + summary:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


GOOD_BODY = [
    ["РАЗДЕЛ 1. УЗЕЛ"],
    [1, "Е1606-007-01", "УСТРОЙСТВО УЗЛОВ", "ШТ", 9],
    ["1. 1", "00001", "ЗАТРАТЫ ТРУДА РАБОЧИХ-СТРОИТЕЛЕЙ", "ЧЕЛ-Ч", 5.68, 51.12, 54000, 2760480],
    ["1.2", "35567", "ОЧЕС ЛЬНЯНОЙ", "т", 0.01, 0.09, 98000, 8820],
    [2, "С1-1", "СЧЕТЧИК", "ШТ", 9, None, 1850000, 16650000],
]
LABOR, MAT = 2760480, 8820 + 16650000
GOOD_SUMMARY = [
    [None, None, "ВСЕГО ЗАТРАТ:", "СУМ", None, None, None, LABOR + MAT],
    [None, None, "ЗАТРАТЫ ТРУДА РАБОЧИХ-СТРОИТЕЛЕЙ", "СУМ", None, None, None, LABOR],
    [None, None, "ЭКСПЛУАТАЦИЯ МАШИН", "СУМ", None, None, None, 0],
    [None, None, "СТРОИТЕЛЬНЫЕ МАТЕРИАЛЫ", "СУМ", None, None, None, MAT],
    [None, None, "ТРАНСПОРТНЫЕ РАСХОДЫ", "СУМ", 0.012, None, None, MAT * 0.012],
    [None, None, "ИТОГО ПРЯМЫЕ ЗАТРАТЫ", "СУМ", None, None, None, LABOR + MAT * 1.012],
    [None, None, "НДС", "СУМ", 0.12, None, None, (LABOR + MAT * 1.012) * 0.12],
    [None, None, "ВСЕГО К ОПЛАТЕ С НДС", "СУМ", None, None, None, (LABOR + MAT * 1.012) * 1.12],
]


def test_clean_estimate_has_no_errors():
    r = audit_estimate(smeta_xlsx(GOOD_BODY, GOOD_SUMMARY))
    assert r.errors == [] and r.works == 1 and r.resources == 2 and r.items == 1
    assert r.labor_total == D("2760480.00")
    assert [f.level for f in r.findings] == ["info"]           # faqat stavka haqida ma'lumot


def test_detects_row_and_summary_errors():
    body = [row[:] for row in GOOD_BODY]
    body[3] = ["1.2", "35567", "ОЧЕС ЛЬНЯНОЙ", "т", 0.01, 0.01, 98000, 980]      # miqdor ×9 qilinmagan
    body[4] = [2, "С1-1", "СЧЕТЧИК", "ШТ", 9, None, 1850000, 1850000]           # summa ×9 qilinmagan
    body.append(["2. 1", "", "ЭЛЕКТРОДЫ", "КГ", 0.008, 0.05, 28500000, 1425000])
    summary = [row[:] for row in GOOD_SUMMARY]
    summary[-1][-1] += 1000                                                     # yakuniy summa buzilgan
    r = audit_estimate(smeta_xlsx(body, summary))
    msgs = [f.msg for f in r.errors]
    assert any(m.startswith("Loyiha miqdori") for m in msgs)
    assert sum(1 for m in msgs if m.startswith("Summa noto'g'ri")) == 1
    assert any(m.startswith("Yakuniy qator") for m in msgs)
    assert D("14800000.00") in [f.diff for f in r.errors]
    assert any("tonna" in f.msg for f in r.warnings)


def test_duplicate_numbers_and_missing_code():
    body = GOOD_BODY + [["РАЗДЕЛ 1. ЕЩЁ"], [1, "", "МОНТАЖ СТОЕК", "ТН", 6.2]]
    r = audit_estimate(smeta_xlsx(body, []))
    msgs = [f.msg for f in r.warnings]
    assert any("Bo'lim raqami" in m for m in msgs)
    assert any("norma kodi" in m for m in msgs)
    assert any("Tartib raqami" in m for m in msgs)


def test_not_an_estimate():
    wb = Workbook()
    wb.active.append(["a", "b"])
    buf = io.BytesIO()
    wb.save(buf)
    with pytest.raises(AuditError):
        audit_estimate(buf.getvalue())
    with pytest.raises(AuditError):
        audit_estimate(b"not excel")


def test_all_audit_messages_translated():
    import ast
    tree = ast.parse(open("app/services/smeta_audit.py", encoding="utf-8").read())
    texts = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id == "Finding" and len(node.args) >= 5 and isinstance(node.args[4], ast.Constant):
                texts.append(node.args[4].value)
            if node.func.id == "AuditError" and node.args and isinstance(node.args[0], ast.Constant):
                texts.append(node.args[0].value)
    assert len(texts) >= 12
    assert [t for t in texts if t not in RU] == []


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SMETA_DB", str(tmp_path / "test.db"))
    from app.main import app
    with TestClient(app) as c:
        monkeypatch.setenv("SMETA_ADMIN", "")
        c.post("/royxat", data={"company": "Test MChJ", "role": "rahbar", "username": "admin", "password": "parol12345", "password2": "parol12345"})
        give_plan()
        yield c


def test_audit_page(client):
    assert client.get("/tekshirish").status_code == 200
    body = [row[:] for row in GOOD_BODY]
    body[4] = [2, "С1-1", "СЧЕТЧИК", "ШТ", 9, None, 1850000, 1850000]
    r = client.post("/tekshirish", files={"file": ("s.xlsx", smeta_xlsx(body, []))})
    t = html.unescape(r.text)
    assert r.status_code == 200 and "1 ta xato topildi" in t and "14 800 000" in t
    client.cookies.set("lang", "ru")
    r = client.post("/tekshirish", files={"file": ("s.xlsx", smeta_xlsx(body, []))})
    t = html.unescape(r.text)
    assert "Найдено ошибок: 1" in t and "Неверная сумма" in t and "город Ташкент" in t
    r = client.post("/tekshirish", files={"file": ("x.xlsx", b"junk")})
    assert r.status_code == 400 and "Не удалось прочитать файл" in html.unescape(r.text)


def test_corrected_download(client):
    import openpyxl
    body = [row[:] for row in GOOD_BODY]
    body[4] = [2, "С1-1", "СЧЕТЧИК", "ШТ", 9, None, 1850000, 1850000]
    r = client.post("/tekshirish", files={"file": ("Obyekt A.xlsx", smeta_xlsx(body, []))})
    m = re.search(r'/tekshirish/(\d+)/tuzatilgan\.xlsx', r.text)
    assert m
    x = client.get(m.group(0))
    assert x.status_code == 200 and "tuzatilgan" in x.headers["content-disposition"]
    wb = openpyxl.load_workbook(io.BytesIO(x.content))
    ws = wb.worksheets[0]
    fixed = [c for row in ws.iter_rows() for c in row if c.comment]
    assert len(fixed) == 1 and fixed[0].value == f"=E{fixed[0].row}*G{fixed[0].row}"
    assert len(wb.sheetnames) == 2
    # tarix ro'yxatida ko'rinadi va qayta ochiladi
    assert "Obyekt A.xlsx" in client.get("/tekshirish").text
    assert client.get(f"/tekshirish/{m.group(1)}").status_code == 200

import html
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app import db, plans
from app.i18n import RU
from tests.helpers import give_plan
from tests.test_audit import GOOD_BODY, smeta_xlsx

PW = {"company": "Alfa", "role": "rahbar", "username": "alfa", "password": "parol12345", "password2": "parol12345"}


@pytest.fixture()
def c(tmp_path, monkeypatch):
    monkeypatch.setenv("SMETA_DB", str(tmp_path / "t.db"))
    monkeypatch.setenv("SMETA_ADMIN", "")
    from app.main import app
    with TestClient(app) as client:
        yield client


def bad_smeta():
    body = [row[:] for row in GOOD_BODY]
    body[4] = [2, "С1-1", "СЧЕТЧИК", "ШТ", 9, None, 1850000, 1850000]
    return {"file": ("Obyekt.xlsx", smeta_xlsx(body, []))}


def login(c, name):
    c.post("/chiqish")
    return c.post("/kirish", data={"username": name, "password": "parol12345"})


def test_calculator_is_public(c):
    r = c.get("/", params={"code": "06-01-031-03", "volume": "50", "measure": "m2", "offered": "300000"})
    t = html.unescape(r.text)
    assert r.status_code == 200 and "Umumiy narx" in t and "qimmat" in t and "Tayyor smetangiz bormi" in t
    assert r.headers["x-frame-options"] == "DENY"
    assert "39 000" in c.get("/tariflar").text
    assert c.post("/sorov", data={"kind": "pto", "phone": "901234567"},
                  follow_redirects=False).headers["location"].startswith("/kirish")


def test_free_audit_hides_details(c):
    c.post("/royxat", data=PW)
    for r in (c.post("/tekshirish", files=bad_smeta()), c.get("/tekshirish/1")):
        t = html.unescape(r.text)
        assert "1 ta xato topildi" in t and "14 800 000" in t     # bepul qism
        assert "Summa noto'g'ri" not in t and "СЧЕТЧИК" not in t and "tuzatilgan.xlsx" not in t
    r = c.get("/tekshirish/1/tuzatilgan.xlsx", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/tekshirish/1"


def test_paid_actions_blocked(c):
    c.post("/royxat", data=PW)
    for url in ("/smeta", "/narxlar", "/smeta/1/nusxa", "/smeta/1/narxlar"):
        r = c.post(url, follow_redirects=False)
        assert r.headers["location"] == "/tariflar?kerak=1", url
    assert c.get("/smeta/1/kp", follow_redirects=False).headers["location"] == "/tariflar?kerak=1"
    assert 'action="/smeta"' not in c.get("/smetalar").text
    give_plan("pto")
    assert 'action="/smeta"' in c.get("/smetalar").text
    with db.connect() as con:
        db.set_plan(con, 1, "pto", (date.today() - timedelta(days=1)).isoformat())
    assert c.post("/narxlar", follow_redirects=False).headers["location"] == "/tariflar?kerak=1"


def test_request_and_admin_unlock(c, monkeypatch):
    c.post("/royxat", data={**PW, "username": "egasi"})
    monkeypatch.setenv("SMETA_ADMIN", "Egasi")
    c.post("/chiqish")
    c.post("/royxat", data=PW)
    assert c.get("/admin").status_code == 404
    assert c.post("/admin/firma/2", data={"plan": "firma"}).status_code == 404
    c.post("/tekshirish", files=bad_smeta())
    c.post("/tekshirish", files=bad_smeta())
    assert c.post("/sorov", data={"kind": "check", "audit_id": 1, "phone": "12"}).status_code == 400
    assert c.post("/sorov", data={"kind": "check", "phone": "901234567"}).status_code == 400
    assert c.post("/sorov", data={"kind": "check", "audit_id": 99, "phone": "901234567"}).status_code == 404
    for _ in range(2):
        r = c.post("/sorov", data={"kind": "check", "audit_id": 1, "phone": "+998 90 123 45 67"})
    assert "So'rovingiz qabul qilindi" in html.unescape(r.text)
    login(c, "egasi")
    page = c.get("/admin").text
    assert page.count("/ochish") == 1 and "+998 90 123 45 67" in page
    c.post("/admin/sorov/1/ochish")
    login(c, "alfa")
    assert "Summa noto'g'ri" in html.unescape(c.get("/tekshirish/1").text)
    assert c.get("/tekshirish/1/tuzatilgan.xlsx").headers["content-type"].startswith("application/vnd")
    assert "Summa noto'g'ri" not in html.unescape(c.get("/tekshirish/2").text)   # faqat bitta fayl ochiladi
    c.post("/sorov", data={"kind": "pto", "phone": "901234567"})
    login(c, "egasi")
    c.post("/admin/sorov/2/ochish")
    c.post("/admin/sorov/2/ochish")            # ikki marta bosilsa, muddat ikki marta qo'shilmaydi
    with db.connect() as con:
        row = con.execute("SELECT plan, plan_until FROM companies WHERE id = 2").fetchone()
    assert tuple(row) == ("pto", (date.today() + timedelta(days=30)).isoformat())
    c.post("/admin/firma/2", data={"plan": "free", "days": 30})
    with db.connect() as con:
        assert con.execute("SELECT plan FROM companies WHERE id = 2").fetchone()[0] == "free"


def test_admin_name_is_reserved(c, monkeypatch):
    monkeypatch.setenv("SMETA_ADMIN", "egasi")
    assert c.post("/royxat", data={**PW, "username": "EGASI"}).status_code == 400


def test_staff_limits(c):
    c.post("/royxat", data=PW)
    def add(i):
        return c.post("/xodimlar", data={"username": f"x{i}", "role": "pto", "password": "parol12345",
                                         "password2": "parol12345"}, follow_redirects=False).status_code
    assert add(0) == 400
    give_plan("pto")
    assert add(0) == 400
    give_plan("firma")
    assert [add(i) for i in range(5)] == [303] * 4 + [400]


def test_unlocked_audit_survives_cleanup(c):
    c.post("/royxat", data=PW)
    c.post("/tekshirish", files=bad_smeta())
    c.post("/sorov", data={"kind": "check", "audit_id": 1, "phone": "901234567"})
    with db.connect() as con:
        for _ in range(60):
            db.save_audit(con, 1, 1, "x.xlsx", b"x", 0, 0)
        assert db.get_audit(con, 1, 1) and not db.get_audit(con, 1, 2)


def test_labels_translated():
    for text in (*plans.PLAN_LABELS.values(), *plans.REQUEST_LABELS.values(), "Telefon raqamini to'liq kiriting",
                 "Xodim qo'shish Firma tarifida ochiladi", "Firma tarifida 5 tagacha foydalanuvchi bo'ladi"):
        assert text in RU, text


def test_home_page(c):
    t = html.unescape(c.get("/").text)
    assert "Smetadagi xatoni topshirishdan oldin toping" in t and "39 000" in t
    for f in ("favicon.svg", "logo.svg", "logo-white.svg", "og.png"):
        assert c.get("/static/" + f).status_code == 200, f
    r = c.get("/?code=06-01-031-03&volume=50", follow_redirects=False)
    assert r.headers["location"] == "/shnk?code=06-01-031-03&volume=50"
    c.post("/royxat", data=PW)
    assert "Smetadagi xatoni" in html.unescape(c.get("/").text)
    assert login(c, "alfa").url.path == "/shnk"


def test_home_has_full_info_and_new_brand(c):
    for lang, brand_line in (("uz", "Narxon haqida"), ("ru", "О Narxon")):
        c.cookies.set("lang", lang)
        t = html.unescape(c.get("/").text)
        assert brand_line in t and "249 000" in t and "699 000" in t and t.count('href="/shnk?code=') == 20
    r = c.get("/shnk?code=09-03-015-01", follow_redirects=True)
    assert r.status_code == 200 and 'class="alert error"' not in r.text
    assert 'value="09-03-015-01" selected' in r.text

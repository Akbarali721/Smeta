import io

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook

from app import auth
from tests.helpers import give_plan

PW = {"company": "Alfa MChJ", "full_name": "Ali", "role": "rahbar",
      "username": "admin", "password": "parol12345", "password2": "parol12345"}


@pytest.fixture()
def raw(tmp_path, monkeypatch):
    monkeypatch.setenv("SMETA_DB", str(tmp_path / "test.db"))
    from app.main import app, signup_throttle, throttle
    throttle.fails.clear()
    signup_throttle.fails.clear()
    with TestClient(app) as c:
        yield c


def prices_file(name, price):
    wb = Workbook()
    ws = wb.active
    ws.append(["Material kodi", "Material nomi", "O'lchov birligi", "Narx (so'm, QQSsiz)", "Yetkazib beruvchi", "Narx sanasi"])
    ws.append(["K1", name, "t", price, "", ""])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_password_hash():
    h = auth.hash_password("salom12345")
    assert auth.verify_password("salom12345", h) and not auth.verify_password("boshqa", h)


def test_signup_and_login(raw):
    assert raw.get("/smetalar", follow_redirects=False).headers["location"].startswith("/kirish")
    assert raw.get("/sozlash", follow_redirects=False).headers["location"] == "/royxat"
    r = raw.post("/royxat", data={**PW, "password2": "boshqacha1"})
    assert r.status_code == 400
    r = raw.post("/royxat", data={**PW, "company": ""})
    assert r.status_code == 400
    r = raw.post("/royxat", data=PW, follow_redirects=False)
    assert r.status_code == 303 and "sid" in r.cookies
    assert raw.get("/").status_code == 200
    raw.cookies.clear()
    r = raw.post("/royxat", data=PW)                     # login band
    assert r.status_code == 400
    r = raw.post("/kirish", data={"username": "ADMIN", "password": "parol12345", "next": "/narxlar"},
                 follow_redirects=False)
    assert r.headers["location"] == "/narxlar"


def test_pages_need_login(raw):
    for url in ["/smetalar", "/narxlar", "/sozlamalar", "/tekshirish", "/smeta/1", "/admin"]:
        r = raw.get(url, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"].startswith("/kirish"), url
    assert raw.get("/static/style.css").status_code == 200
    assert raw.get("/royxat").status_code == 200


def test_roles_limit_sections(raw):
    raw.post("/royxat", data={**PW, "role": "prorab", "username": "prorab1"})
    for url in ["/tekshirish", "/smetalar", "/narxlar", "/smeta/1", "/shablon/narxlar.xlsx"]:
        r = raw.get(url, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"] == "/shnk", url
    page = raw.get("/shnk").text
    assert "/tekshirish" not in page and "/narxlar" not in page
    assert raw.post("/sozlamalar", data={}).status_code == 403
    r = raw.post("/xodimlar", data={}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/shnk"


def test_companies_are_isolated(raw):
    raw.post("/royxat", data=PW)
    give_plan(company_id=1)
    raw.post("/narxlar", files={"file": ("p.xlsx", prices_file("Armatura ALFA", 9500000))})
    assert "Armatura ALFA" in raw.get("/narxlar").text
    raw.post("/chiqish")
    raw.post("/royxat", data={**PW, "company": "Beta MChJ", "username": "beta"})
    give_plan(company_id=2)
    page = raw.get("/narxlar").text
    assert "Armatura ALFA" not in page
    raw.post("/narxlar", files={"file": ("p.xlsx", prices_file("Beton BETA", 850000))})
    assert "Beton BETA" in raw.get("/narxlar").text
    # boshqa firmaning tekshiruvi va smetasi ko'rinmaydi
    assert raw.get("/smeta/1").status_code == 404
    assert raw.get("/tekshirish/1").status_code == 404


def test_staff_management(raw):
    raw.post("/royxat", data=PW)
    give_plan()
    r = raw.post("/xodimlar", data={"full_name": "Vali", "username": "vali", "role": "pto",
                                   "password": "vali12345", "password2": "vali12345"}, follow_redirects=False)
    assert r.status_code == 303
    assert "vali" in raw.get("/sozlamalar").text
    r = raw.post("/xodimlar", data={"username": "vali", "role": "pto", "password": "vali12345",
                                   "password2": "vali12345"})
    assert r.status_code == 400
    raw.post("/chiqish")
    r = raw.post("/kirish", data={"username": "vali", "password": "vali12345"}, follow_redirects=False)
    assert r.status_code == 303
    assert raw.get("/tekshirish").status_code == 200        # PTO uchun ochiq
    r = raw.post("/xodimlar", data={}, follow_redirects=False)   # lekin xodim qo'sha olmaydi
    assert r.status_code == 303 and r.headers["location"] == "/shnk"


def test_tampered_cookie(raw):
    raw.post("/royxat", data=PW)
    uid, exp, tag, sig = raw.cookies.get("sid").split(".")
    raw.cookies.set("sid", f"{uid}.{int(exp) + 999999}.{tag}.{sig}")
    assert raw.get("/sozlamalar", follow_redirects=False).status_code == 303


def test_login_throttle(raw):
    raw.post("/royxat", data=PW)
    raw.cookies.clear()
    for _ in range(5):
        raw.post("/kirish", data={"username": "admin", "password": "xato"})
    assert raw.post("/kirish", data={"username": "admin", "password": "parol12345"}).status_code == 429


def test_change_password_invalidates_old_sessions(raw):
    raw.post("/royxat", data=PW)
    old = raw.cookies.get("sid")
    assert raw.post("/parol", data={"current": "xato", "password": "yangi12345", "password2": "yangi12345"}).status_code == 400
    r = raw.post("/parol", data={"current": "parol12345", "password": "yangi12345", "password2": "yangi12345"},
                 follow_redirects=False)
    assert r.status_code == 303 and raw.get("/").status_code == 200
    raw.cookies.set("sid", old)
    assert raw.get("/sozlamalar", follow_redirects=False).status_code == 303


def test_old_single_company_db_is_migrated(tmp_path, monkeypatch):
    import sqlite3
    path = tmp_path / "old.db"
    from app import db
    con = sqlite3.connect(path)
    con.executescript(db.SCHEMA.split("CREATE TABLE IF NOT EXISTS companies")[0])
    con.executescript(auth.SCHEMA)
    con.execute("UPDATE settings SET company_name = 'Eski firma' WHERE id = 1")
    con.execute("INSERT INTO users (username, pw_hash, created_at) VALUES ('old', ?, 'x')",
                (auth.hash_password("eski12345"),))
    con.execute("INSERT INTO prices (code, name, unit, price, uploaded_at) VALUES ('a', 'Eski narx', 't', '1', 'x')")
    con.commit()
    con.close()
    monkeypatch.setenv("SMETA_DB", str(path))
    from app.main import app, throttle
    throttle.fails.clear()
    with TestClient(app) as c:
        r = c.post("/kirish", data={"username": "old", "password": "eski12345"}, follow_redirects=False)
        assert r.status_code == 303
        assert "Eski narx" in c.get("/narxlar").text
        assert "Eski firma" in c.get("/sozlamalar").text
        # avvalgi firmaga 30 kunlik to'liq ruxsat beriladi
        with db.connect() as con2:
            assert con2.execute("SELECT plan FROM companies WHERE id = 1").fetchone()[0] == "firma"

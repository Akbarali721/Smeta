import pytest
from fastapi.testclient import TestClient

from app import auth

PW = {"username": "admin", "password": "parol12345", "password2": "parol12345"}


@pytest.fixture()
def raw(tmp_path, monkeypatch):
    monkeypatch.setenv("SMETA_DB", str(tmp_path / "test.db"))
    from app.main import app, throttle
    throttle.fails.clear()
    with TestClient(app) as c:
        yield c


def test_password_hash():
    h = auth.hash_password("salom12345")
    assert auth.verify_password("salom12345", h) and not auth.verify_password("boshqa", h)
    assert "salom" not in h


def test_first_run_setup_then_locked(raw):
    r = raw.get("/", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/sozlash"
    r = raw.post("/sozlash", data={**PW, "password2": "boshqacha1"})
    assert r.status_code == 400
    r = raw.post("/sozlash", data=PW, follow_redirects=False)
    assert r.status_code == 303 and "sid" in r.cookies
    assert raw.get("/").status_code == 200
    # ikkinchi admin yaratib bo'lmaydi
    raw.cookies.clear()
    r = raw.post("/sozlash", data={**PW, "username": "hacker"}, follow_redirects=False)
    assert r.headers["location"] == "/kirish"


def test_pages_need_login(raw):
    raw.post("/sozlash", data=PW)
    raw.cookies.clear()
    for url in ["/", "/smetalar", "/narxlar", "/sozlamalar", "/smeta/1", "/shablon/narxlar.xlsx"]:
        r = raw.get(url, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"].startswith("/kirish"), url
    r = raw.post("/narxlar", follow_redirects=False)
    assert r.status_code == 303
    assert raw.get("/static/style.css").status_code == 200


def test_login_logout_and_next(raw):
    raw.post("/sozlash", data=PW)
    raw.cookies.clear()
    r = raw.post("/kirish", data={"username": "admin", "password": "xato"})
    assert r.status_code == 401
    r = raw.post("/kirish", data={"username": "ADMIN", "password": "parol12345", "next": "/narxlar"},
                 follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/narxlar"
    r = raw.post("/kirish", data={"username": "admin", "password": "parol12345", "next": "//evil.com"},
                 follow_redirects=False)
    assert r.headers["location"] == "/"
    raw.post("/chiqish")
    assert raw.get("/", follow_redirects=False).status_code == 303


def test_tampered_cookie(raw):
    raw.post("/sozlash", data=PW)
    sid = raw.cookies.get("sid")
    uid, exp, tag, sig = sid.split(".")
    raw.cookies.set("sid", f"{uid}.{int(exp) + 999999}.{tag}.{sig}")
    assert raw.get("/", follow_redirects=False).status_code == 303


def test_throttle(raw):
    raw.post("/sozlash", data=PW)
    raw.cookies.clear()
    for _ in range(5):
        raw.post("/kirish", data={"username": "admin", "password": "xato"})
    r = raw.post("/kirish", data={"username": "admin", "password": "parol12345"})
    assert r.status_code == 429


def test_change_password_invalidates_old_sessions(raw):
    raw.post("/sozlash", data=PW)
    old = raw.cookies.get("sid")
    r = raw.post("/parol", data={"current": "xato", "password": "yangi12345", "password2": "yangi12345"})
    assert r.status_code == 400
    r = raw.post("/parol", data={"current": "parol12345", "password": "yangi12345", "password2": "yangi12345"},
                 follow_redirects=False)
    assert r.status_code == 303
    assert raw.get("/").status_code == 200          # yangi cookie bilan ishlaydi
    raw.cookies.set("sid", old)
    assert raw.get("/", follow_redirects=False).status_code == 303   # eski sessiya bekor

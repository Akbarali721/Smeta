from decimal import Decimal as D

import pytest
from fastapi.testclient import TestClient

from app.domain.norms import NORMS, REGION_RATES, calculate_work


def test_rebar_column_toshkent():
    # 06-01-026-05: 1091,50 kishi-soat va 7,99 t armatura 100 m³ uchun
    c = calculate_work("06-01-026-05", "Toshkent shahri", D("10"),
                       concrete_price=D("850000"), rebar_price=D("9500000"))
    assert c.workers_hours == D("109.15")
    assert c.labor_cost == D("6793897.67")          # 109,15 × 62 243,68
    beton, arm = c.materials
    assert beton.qty == D("10.15") and beton.amount == D("8627500.00")
    assert arm.qty == D("0.799") and arm.amount == D("7590500.00")
    assert c.total == D("23011897.67")
    assert c.unit_price == D("2301189.77")
    assert c.missing_prices == []


def test_metal_per_tonne_missing_price():
    c = calculate_work("09-03-012-01", "Andijon viloyati", D("2"))
    assert c.workers_hours == D("51.06")
    assert c.labor_cost == D("1305067.05")          # 51,06 × 25 559,48
    assert c.missing_prices == ["Po'lat konstruksiyalar"]
    assert c.total == c.labor_cost


def test_data_sane():
    assert len(NORMS) == 20 and len({n.code for n in NORMS}) == 20
    assert len(REGION_RATES) == 15
    for n in NORMS:
        assert n.workers > 0 and (n.concrete > 0 or n.steel > 0)


def test_bad_volume():
    with pytest.raises(ValueError):
        calculate_work("09-03-002-01", "Toshkent shahri", D("0"))


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SMETA_DB", str(tmp_path / "test.db"))
    from app.main import app
    with TestClient(app) as c:
        c.post("/royxat", data={"company": "Test MChJ", "role": "rahbar", "username": "admin", "password": "parol12345", "password2": "parol12345"})
        yield c


def test_page(client):
    r = client.get("/shnk")
    assert r.status_code == 200 and "06-01-026-05" in r.text
    r = client.get("/shnk", params={"region": "Toshkent shahri", "code": "06-01-026-05", "volume": "10", "measure": "m3",
                                   "concrete_price": "850 000", "rebar_price": "9500000", "steel_price": ""})
    assert r.status_code == 200
    assert "23 011 897,67" in r.text and "109,15" in r.text
    r = client.get("/shnk", params={"code": "06-01-026-05", "volume": "abc"})
    assert r.status_code == 400 and "Hajm" in r.text
    r = client.get("/shnk", params={"code": "06-01-026-05", "volume": "NaN"})
    assert r.status_code == 400


def test_home_is_calculator(client):
    r = client.get("/")
    import html
    assert r.status_code == 200 and "ShNK bo'yicha ish narxi" in html.unescape(r.text)
    r = client.get("/smetalar")
    assert r.status_code == 200 and "Yangi smeta" in r.text


def test_area_input(client):
    # 50 m² devor × 200 mm = 10 m³
    r = client.get("/", params={"region": "Toshkent shahri", "code": "06-01-031-03", "volume": "50",
                               "measure": "m2", "thickness": ""})
    assert r.status_code == 200
    assert "50 m² × 200 mm = 10 m³" in r.text and "Umumiy narx" in r.text
    r = client.get("/", params={"code": "06-01-034-01", "volume": "50", "measure": "m2", "thickness": ""})
    assert r.status_code == 400 and "qalinlikni" in r.text
    r = client.get("/", params={"code": "09-03-002-01", "volume": "2", "measure": "m2"})
    assert r.status_code == 200 and "2 t" in r.text


def test_title_clean(client):
    r = client.get("/shnk")
    assert "<title>ShNK kalkulyator — Narxon</title>" in r.text


def test_brigade_quote_math():
    from app.domain.norms import brigade_quote
    q = brigade_quote(D("1000000"), D("10"), "m³", D("25"), D("130000"))
    assert q.total == D("1250000.00") and q.unit_price == D("125000.00")
    assert q.offered_total == D("1300000.00") and q.diff_pct == D("4.0") and q.verdict == "me'yorida"
    assert brigade_quote(D("1000000"), D("10"), "m³", D("25"), D("200000")).verdict == "qimmat"
    assert brigade_quote(D("1000000"), D("10"), "m³", D("25"), D("90000")).verdict == "arzon"
    assert brigade_quote(D("1000000"), D("10"), "m³").verdict == ""


def test_brigade_page_per_m2(client):
    # 50 m² devor, 200 mm → ish haqi 10 369 797,09; +25% = 12 962 246,36; 1 m² = 259 244,93
    r = client.get("/", params={"region": "Toshkent shahri", "code": "06-01-031-03", "volume": "50",
                               "measure": "m2", "markup": "25", "offered": "300000"})
    assert r.status_code == 200
    assert "12 962 246,36" in r.text and "259 244,93" in r.text
    assert "qimmat" in r.text and "+15.7%" in r.text
    r = client.get("/", params={"code": "06-01-031-03", "volume": "50", "markup": "-5"})
    assert r.status_code == 400 and "ustamasi" in r.text


def test_metal_measured_in_tonnes(client):
    r = client.get("/", params={"code": "09-03-002-01", "volume": "3", "measure": "t"})
    assert r.status_code == 200
    assert '<option value="t" selected>' in r.text and "3 t" in r.text
    r = client.get("/", params={"code": "06-01-031-03", "volume": "3", "measure": "t"})
    assert r.status_code == 400
    client.cookies.set("lang", "ru")
    r = client.get("/", params={"code": "09-03-002-01", "volume": "3", "measure": "t"})
    assert "т (тонна)" in r.text and "3 т" in r.text

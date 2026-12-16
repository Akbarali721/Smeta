import io

import pytest
from fastapi.testclient import TestClient

from tests.helpers import give_plan
from openpyxl import Workbook, load_workbook


def xlsx(rows):
    wb = Workbook()
    ws = wb.active
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SMETA_DB", str(tmp_path / "test.db"))
    from app.main import app
    with TestClient(app) as c:
        monkeypatch.setenv("SMETA_ADMIN", "")
        c.post("/royxat", data={"company": "Test MChJ", "role": "rahbar", "username": "admin", "password": "parol12345", "password2": "parol12345"})
        give_plan()
        yield c


def upload_prices(client):
    data = xlsx([
        ["kod", "nom", "birlik", "narx", "yetk", "sana"],
        ["ARM-12", "Арматура А500С Ø12", "т", 9800000, "A", "01.12.2026"],
        ["BET-B25", "Beton B25 (M350)", "m3", "950 000", "B", "01.12.2026"],
    ])
    r = client.post("/narxlar", files={"file": ("p.xlsx", data)}, follow_redirects=False)
    assert r.status_code == 303


def test_full_flow(client):
    upload_prices(client)
    client.post("/sozlamalar", data={"company_name": "Test MChJ", "inn": "", "address": "", "phone": "",
                                     "bank": "", "director": "", "transport_pct": "3", "markup_pct": "10",
                                     "vat_pct": "12"})
    lines = xlsx([
        ["Bo'lim", "Kod", "Nom", "Birlik", "Miqdor", "Izoh"],
        ["Poydevor", "", "Armatura A500C d12", "t", "4,85", ""],
        ["Poydevor", "BET-B25", "Beton", "m³", 120, ""],
        ["Devor", "", "G'isht M100", "dona", 5000, ""],
    ])
    r = client.post("/smeta", data={"object_name": "Test obyekt"}, files={"file": ("m.xlsx", lines)},
                    follow_redirects=False)
    assert r.status_code == 303
    url = r.headers["location"]
    page = client.get(url).text
    assert "o&#39;xshash nom" in page or "o'xshash nom" in page
    assert "Qoralama" in page

    # KP qoralamada ruxsat etilmaydi
    assert client.get(url + "/kp?client=X").status_code == 400

    # topilmagan narxni kiritish
    import re
    missing_id = re.search(r'name="price_(\d+)" inputmode="decimal" value=""', page).group(1)
    client.post(url + "/narxlar", data={f"price_{missing_id}": "1200"})
    page = client.get(url).text
    assert "Hisoblangan" in page

    x = client.get(url + "/smeta.xlsx")
    wb = load_workbook(io.BytesIO(x.content))
    assert wb["Smeta"]["A1"].value == "Test MChJ"

    kp = client.get(url + "/kp", params={"client": "Mijoz MChJ", "days": 10})
    assert kp.status_code == 200
    assert "TIJORAT TAKLIFI" in kp.text and "Mijoz MChJ" in kp.text

    assert client.post(url + "/tasdiqlash", follow_redirects=False).status_code == 303
    assert client.post(url + "/narxlar", data={f"price_{missing_id}": "1"}).status_code == 400


def test_bad_file_shows_errors(client):
    bad = xlsx([["a"], ["", "", "", "kv", "-1", ""]])
    r = client.post("/smeta", data={"object_name": "X"}, files={"file": ("m.xlsx", bad)})
    assert r.status_code == 400
    assert "2-qator" in r.text
    r = client.post("/smeta", data={"object_name": "X"}, files={"file": ("m.xlsx", b"not excel")})
    assert r.status_code == 400

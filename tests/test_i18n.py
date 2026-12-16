import glob
import re
from decimal import Decimal as D

import pytest
from fastapi.testclient import TestClient

from tests.helpers import give_plan

from app.domain.words import amount_in_words
from app.i18n import RU, tr


def test_every_template_string_translated():
    missing = []
    for f in glob.glob("app/templates/*.html"):
        s = open(f, encoding="utf-8").read()
        for m in re.finditer(r'''_\((["'])((?:\\.|(?!\1).)*)\1\)''', s):
            text = m.group(2).replace('\\"', '"')
            if text not in RU:
                missing.append((f, text))
    assert missing == []


def test_labels_translated():
    from app.domain.norms import REGION_RATES, RATES_PERIOD
    from app.main import STATUS_LABELS
    from app.services.exporters import SOURCE_LABELS
    for text in [*REGION_RATES, RATES_PERIOD, *STATUS_LABELS.values(), *SOURCE_LABELS.values()]:
        assert text in RU, text


def test_dynamic_errors():
    assert tr("5-qator: material nomi bo'sh; miqdor son emas yoki bo'sh", "ru") == \
        "Строка 5: не указано наименование материала; количество не число или пусто"
    assert tr('o\'lchov birligi "kv" ruxsat etilmagan (t, kg)', "ru") == "единица измерения «kv» не допускается (t, kg)"
    assert tr("Hudud", "uz") == "Hudud"


def test_words_ru():
    assert amount_in_words(D("21000"), "ru") == "Двадцать одна тысяча сумов"
    assert amount_in_words(D("2"), "ru") == "Два сума"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SMETA_DB", str(tmp_path / "test.db"))
    from app.main import app
    with TestClient(app) as c:
        monkeypatch.setenv("SMETA_ADMIN", "")
        c.post("/royxat", data={"company": "Test MChJ", "role": "rahbar", "username": "admin", "password": "parol12345", "password2": "parol12345"})
        give_plan()
        yield c


def test_switch_and_pages(client):
    r = client.get("/til/ru", headers={"referer": "http://testserver/narxlar"}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/narxlar"
    client.cookies.set("lang", "ru")
    for url, word in [("/", "Найдите ошибку в смете"), ("/shnk", "Стоимость работ по ШНК"), ("/smetalar", "Новая смета"),
                      ("/narxlar", "База цен"), ("/sozlamalar", "Реквизиты компании")]:
        r = client.get(url)
        assert r.status_code == 200 and word in r.text, url
        assert 'lang="ru"' in r.text
    r = client.get("/", params={"region": "Toshkent shahri", "code": "06-01-031-03", "volume": "50",
                               "measure": "m2", "offered": "300000"})
    assert "Железобетонные стены высотой до 3 м" in r.text
    assert "50 м² × 200 мм = 10 м³" in r.text and "дорого" in r.text and "город Ташкент" in r.text
    r = client.get("/", params={"code": "06-01-031-03", "volume": "abc"})
    assert "Объём должен быть числом больше нуля" in r.text
    assert client.get("/til/xx").status_code == 404


def test_open_redirect_blocked(client):
    r = client.get("/til/uz", headers={"referer": "http://evil.example//evil.example/x"}, follow_redirects=False)
    assert r.headers["location"] == "/"


def test_exporter_strings_translated():
    src = open("app/services/exporters.py", encoding="utf-8").read()
    texts = re.findall(r'''T\((["'])((?:(?!\1).)*)\1\)''', src)
    texts += [(None, t) for t in re.findall(r'''"([^"]+)"''', src.split("for h in (")[1].split(")")[0])]
    texts += [(None, t) for t in re.findall(r'''"([^"]+)"''', src.split("for h in (")[2].split(")")[0])]
    texts += [(None, t) for t in ("Tuzdi:", "Tekshirdi:", "Tasdiqlayman:")]
    missing = [t for _, t in texts if t not in RU]
    assert missing == []

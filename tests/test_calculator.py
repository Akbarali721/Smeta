from decimal import Decimal

from app.domain.calculator import calculate, client_price
from app.domain.models import PricedLine, Rates
from app.domain.words import amount_in_words, number_to_words


def line(section, qty, price, source="code"):
    return PricedLine(section=section, code="", name="x", unit="t", qty=Decimal(qty),
                      price=None if price is None else Decimal(price), source=source)


def test_totals_are_exact():
    lines = [line("Poydevor", "4.85", "9800000"), line("Poydevor", "120", "950000"), line("Devor", "0.1", "0.2")]
    t = calculate(lines, Rates(Decimal(3), Decimal(10), Decimal(12)))
    assert t.status == "calculated"
    assert t.sections["Poydevor"] == Decimal("161530000.00")
    assert t.sections["Devor"] == Decimal("0.02")
    assert t.materials == Decimal("161530000.02")
    assert t.transport == Decimal("4845900.00")
    assert t.markup == Decimal("16637590.00")
    assert t.vat == Decimal("21961618.80")
    assert t.total == Decimal("204975109")


def test_missing_price_keeps_draft_and_is_not_zero():
    t = calculate([line("A", "1", "100"), line("A", "2", None, "missing")], Rates())
    assert t.status == "draft"
    assert len(t.missing) == 1
    assert t.materials == Decimal("100.00")


def test_client_price_includes_transport_and_markup():
    assert client_price(Decimal("1000"), Rates(Decimal(3), Decimal(10), Decimal(12))) == Decimal("1133.00")


def test_words():
    assert number_to_words(0) == "nol"
    assert number_to_words(1205) == "bir ming ikki yuz besh"
    assert number_to_words(204975109) == "ikki yuz to'rt million to'qqiz yuz yetmish besh ming bir yuz to'qqiz"
    assert amount_in_words(Decimal("15")) == "O'n besh so'm"

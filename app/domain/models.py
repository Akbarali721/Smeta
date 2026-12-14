"""Biznes logika uchun ma'lumot turlari. Pul faqat Decimal turida."""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")
SOM = Decimal("1")


def money(value: Decimal) -> Decimal:
    """Tiyingacha yaxlitlash (2 xona)."""
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass
class Line:
    """Excel'dan o'qilgan bitta material qatori."""

    row: int
    section: str
    code: str
    name: str
    unit: str
    qty: Decimal
    note: str = ""


@dataclass
class PricedLine:
    """Narxi topilgan (yoki topilmagan) material qatori."""

    section: str
    code: str
    name: str
    unit: str
    qty: Decimal
    price: Decimal | None
    source: str  # "code" | "name" | "fuzzy" | "manual" | "missing"
    note: str = ""
    matched_name: str = ""
    id: int | None = None

    @property
    def amount(self) -> Decimal:
        if self.price is None:
            return Decimal(0)
        return money(self.qty * self.price)


@dataclass
class Rates:
    """Foizlar: 3 degani 3%."""

    transport_pct: Decimal = Decimal(0)
    markup_pct: Decimal = Decimal(0)
    vat_pct: Decimal = Decimal(0)


@dataclass
class EstimateTotals:
    status: str  # "draft" | "calculated"
    sections: dict[str, Decimal] = field(default_factory=dict)
    materials: Decimal = Decimal(0)
    transport: Decimal = Decimal(0)
    markup: Decimal = Decimal(0)
    vat: Decimal = Decimal(0)
    total: Decimal = Decimal(0)
    missing: list[PricedLine] = field(default_factory=list)

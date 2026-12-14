"""Smeta hisoblash yadrosi. Bazaga ham, veb-saytga ham bog'liq emas."""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from .models import SOM, EstimateTotals, PricedLine, Rates, money

HUNDRED = Decimal(100)


def calculate(lines: list[PricedLine], rates: Rates) -> EstimateTotals:
    """Bo'limlar bo'yicha jami, transport, ustama va QQSni hisoblaydi.

    Narxi topilmagan qator bo'lsa, smeta "draft" holatida qoladi:
    topilmagan narx hech qachon nol deb olinmaydi.
    """
    missing = [line for line in lines if line.price is None]

    sections: dict[str, Decimal] = {}
    for line in lines:
        key = line.section or "Bo'limsiz"
        sections[key] = sections.get(key, Decimal(0)) + line.amount

    materials = sum(sections.values(), Decimal(0))
    transport = money(materials * rates.transport_pct / HUNDRED)
    markup = money((materials + transport) * rates.markup_pct / HUNDRED)
    vat = money((materials + transport + markup) * rates.vat_pct / HUNDRED)
    total = (materials + transport + markup + vat).quantize(SOM, rounding=ROUND_HALF_UP)

    return EstimateTotals(
        status="draft" if missing else "calculated",
        sections=sections,
        materials=materials,
        transport=transport,
        markup=markup,
        vat=vat,
        total=total,
        missing=missing,
    )


def client_price(price: Decimal, rates: Rates) -> Decimal:
    """Tijorat taklifi uchun mijoz narxi: transport va ustama ichida, QQSsiz."""
    factor = (1 + rates.transport_pct / HUNDRED) * (1 + rates.markup_pct / HUNDRED)
    return money(price * factor)

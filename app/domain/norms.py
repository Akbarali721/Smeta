"""ShNK (smeta-resurs normalari) bo'yicha ish narxini hisoblash.

Manba:
  SRN 4.02.06-24  Quyma beton va temir-beton konstruksiyalar (o'lchov: 100 m³)
  SRN 4.02.09-25  Metall konstruksiyalar (o'lchov: 1 t)
Normalarning majburiyligi 2023-yil 1-yanvardan bekor qilingan (VMQ 577, 06.10.2022),
ular tavsiyaviy asos sifatida ishlatiladi.

Har bir norma uchun faqat asosiy resurslar olingan:
  workers    — qurilish ishchilarining mehnat sarfi, kishi-soat (resurs kodi 1)
  machinists — mashinistlarning mehnat sarfi, kishi-soat (resurs kodi 2)
  concrete   — beton, m³ (45027)
  rebar      — armatura, t (44011)
  steel      — po'lat konstruksiyalar, t (50781)
Opalubka yog'ochi, mix, sim, elektrod kabi mayda materiallar va mashina-soatlar kiritilmagan.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from .models import money

D = Decimal


@dataclass(frozen=True)
class Norm:
    code: str
    group: str          # "beton" yoki "metall"
    name: str
    unit: str           # foydalanuvchi kiritadigan hajm birligi: "m³" yoki "t"
    base: Decimal       # norma qancha birlik uchun berilgan (100 m³ yoki 1 t)
    workers: Decimal
    machinists: Decimal
    concrete: Decimal = D("0")
    rebar: Decimal = D("0")
    steel: Decimal = D("0")
    source: str = ""
    thickness_mm: int | None = None   # m² dan m³ ga o'tkazish uchun odatiy qalinlik

    def title(self, lang: str = "uz") -> str:
        return NAMES_RU.get(self.code, self.name) if lang == "ru" else self.name


B100 = D("100")
T1 = D("1")
SRN06 = "SRN 4.02.06-24"
SRN09 = "SRN 4.02.09-25"

NORMS: list[Norm] = [
    # --- Beton va temir-beton (SRN 4.02.06), 100 m³ uchun ---
    Norm("06-01-001-01", "beton", "Betonlashga tayyorgarlik (betonli tayyorlov qatlami)", "m³", B100,
         D("180"), D("18.13"), concrete=D("102"), source=SRN06, thickness_mm=100),
    Norm("06-01-001-06", "beton", "Ustunlar ostiga temir-beton poydevor, hajmi 5 m³ gacha", "m³", B100,
         D("610.06"), D("26.82"), concrete=D("101.5"), rebar=D("3.3"), source=SRN06),
    Norm("06-01-001-08", "beton", "Ustunlar ostiga temir-beton poydevor, hajmi 25 m³ gacha", "m³", B100,
         D("342.20"), D("19.93"), concrete=D("101.5"), rebar=D("2.8"), source=SRN06),
    Norm("06-01-001-16", "beton", "Temir-beton poydevor plitasi, silliq", "m³", B100,
         D("220.66"), D("28.78"), concrete=D("101.5"), rebar=D("8.1"), source=SRN06, thickness_mm=500),
    Norm("06-01-001-22", "beton", "Lentali temir-beton poydevor, kengligi 1000 mm gacha", "m³", B100,
         D("446.04"), D("30.64"), concrete=D("101.5"), rebar=D("6.6"), source=SRN06),
    Norm("06-01-024-03", "beton", "Yerto'la/tayanch temir-beton devori, balandligi 3 m gacha, qalinligi 300 mm gacha",
         "m³", B100, D("1051.83"), D("41.58"), concrete=D("101.5"), rebar=D("10.12"), source=SRN06, thickness_mm=300),
    Norm("06-01-026-05", "beton", "Temir-beton kolonna (yog'och opalubka), balandligi 4 m gacha, perimetri 3 m gacha",
         "m³", B100, D("1091.50"), D("96.51"), concrete=D("101.5"), rebar=D("7.99"), source=SRN06),
    Norm("06-01-031-03", "beton", "Temir-beton devor, balandligi 3 m gacha, qalinligi 200 mm", "m³", B100,
         D("1666.00"), D("104.86"), concrete=D("101.5"), rebar=D("20.4"), source=SRN06, thickness_mm=200),
    Norm("06-01-034-01", "beton", "Poydevor to'sinlari", "m³", B100,
         D("1309.00"), D("61.01"), concrete=D("101.5"), rebar=D("8.5"), source=SRN06),
    Norm("06-01-034-02", "beton", "Oraliq yopma va bog'lovchi to'sinlar, to'sin balandligi 500 mm gacha", "m³", B100,
         D("1749.30"), D("95.85"), concrete=D("101.5"), rebar=D("16.7"), source=SRN06),
    Norm("06-01-035-01", "beton", "Belbog' (armopoyas), opalubkada", "m³", B100,
         D("1016.26"), D("72.31"), concrete=D("101.5"), rebar=D("12.5"), source=SRN06),
    Norm("06-01-041-01", "beton", "To'sinsiz oraliq yopma (plita), qalinligi 200 mm gacha, balandlikda 6 m gacha", "m³", B100,
         D("951.08"), D("31.17"), concrete=D("101.5"), rebar=D("7.66"), source=SRN06, thickness_mm=200),
    # --- Metall konstruksiyalar (SRN 4.02.09), 1 t uchun ---
    Norm("09-03-002-01", "metall", "Po'lat ustun (bino balandligi 25 m gacha), og'irligi 1 t gacha", "t", T1,
         D("10.47"), D("2.22"), steel=D("1"), source=SRN09),
    Norm("09-03-002-02", "metall", "Po'lat ustun (bino balandligi 25 m gacha), og'irligi 3 t gacha", "t", T1,
         D("6.44"), D("1.40"), steel=D("1"), source=SRN09),
    Norm("09-03-002-10", "metall", "Ko'p qavatli bino ustunlari, balandligi 25 m gacha", "t", T1,
         D("6.07"), D("2.32"), steel=D("1"), source=SRN09),
    Norm("09-03-002-12", "metall", "Ko'p qavatli binoda to'sinlar, rigellar (bino balandligi 25 m gacha)", "t", T1,
         D("18.25"), D("2.88"), steel=D("1"), source=SRN09),
    Norm("09-03-012-01", "metall", "Stropila fermalari, oraliq 24 m gacha, og'irligi 3 t gacha", "t", T1,
         D("25.53"), D("4.92"), steel=D("1"), source=SRN09),
    Norm("09-03-014-01", "metall", "Bog'lamalar va tirgaklar (burchak/profildan), bino 25 m gacha", "t", T1,
         D("63.28"), D("4.01"), steel=D("1"), source=SRN09),
    Norm("09-03-015-01", "metall", "Progonlar (ferma qadami 12 m gacha), bino 25 m gacha", "t", T1,
         D("15.79"), D("1.75"), steel=D("1"), source=SRN09),
    Norm("09-03-030-01", "metall", "List, riflyonka va panjarali po'latdan tushamali maydonchalar va to'siqlar", "t", T1,
         D("39.13"), D("4.91"), steel=D("1"), source=SRN09),
]
NORMS_BY_CODE = {n.code: n for n in NORMS}

NAMES_RU: dict[str, str] = {
    "06-01-001-01": "Устройство бетонной подготовки",
    "06-01-001-06": "Железобетонные фундаменты под колонны объёмом до 5 м³",
    "06-01-001-08": "Железобетонные фундаменты под колонны объёмом до 25 м³",
    "06-01-001-16": "Железобетонная фундаментная плита, гладкая",
    "06-01-001-22": "Ленточные железобетонные фундаменты шириной до 1000 мм",
    "06-01-024-03": "Железобетонные стены подвалов / подпорные стены высотой до 3 м, толщиной до 300 мм",
    "06-01-026-05": "Железобетонные колонны (деревянная опалубка) высотой до 4 м, периметром до 3 м",
    "06-01-031-03": "Железобетонные стены высотой до 3 м, толщиной 200 мм",
    "06-01-034-01": "Фундаментные балки",
    "06-01-034-02": "Балки перекрытий и обвязочные, высотой балки до 500 мм",
    "06-01-035-01": "Пояса (армопояс) в опалубке",
    "06-01-041-01": "Безбалочные перекрытия (плита) толщиной до 200 мм, на высоте до 6 м",
    "09-03-002-01": "Стальные колонны (здания высотой до 25 м) массой до 1 т",
    "09-03-002-02": "Стальные колонны (здания высотой до 25 м) массой до 3 т",
    "09-03-002-10": "Колонны многоэтажных зданий высотой до 25 м",
    "09-03-002-12": "Балки, ригели многоэтажных зданий (высотой до 25 м)",
    "09-03-012-01": "Стропильные фермы пролётом до 24 м, массой до 3 т",
    "09-03-014-01": "Связи и распорки (из уголков/профилей), здания высотой до 25 м",
    "09-03-015-01": "Прогоны (шаг ферм до 12 м), здания высотой до 25 м",
    "09-03-030-01": "Площадки с настилом из листовой, рифлёной и решётчатой стали, ограждения",
}

# Qurilish ishchilarining o'rtacha soatlik ish haqi, 2026-yil III chorak, ijtimoiy soliq 12% bilan (so'm/soat).
# Har chorakda yangilang.
RATES_PERIOD = "2026-yil III chorak"
REGION_RATES: dict[str, Decimal] = {
    "O'zbekiston bo'yicha o'rtacha": D("46462.21"),
    "Qoraqalpog'iston Respublikasi": D("30040.64"),
    "Andijon viloyati": D("25559.48"),
    "Buxoro viloyati": D("34359.45"),
    "Jizzax viloyati": D("35672.74"),
    "Qashqadaryo viloyati": D("33767.05"),
    "Navoiy viloyati": D("59761.46"),
    "Namangan viloyati": D("27973.55"),
    "Samarqand viloyati": D("32256.47"),
    "Surxondaryo viloyati": D("27250.16"),
    "Sirdaryo viloyati": D("32359.53"),
    "Toshkent viloyati": D("58385.57"),
    "Farg'ona viloyati": D("24294.61"),
    "Xorazm viloyati": D("34721.72"),
    "Toshkent shahri": D("62243.68"),
}
DEFAULT_REGION = "Toshkent shahri"


@dataclass(frozen=True)
class Resource:
    name: str
    unit: str
    qty: Decimal
    price: Decimal | None      # birlik narxi; None — kiritilmagan
    amount: Decimal | None


@dataclass(frozen=True)
class WorkCalc:
    norm: Norm
    region: str
    rate: Decimal
    volume: Decimal
    workers_hours: Decimal
    machinists_hours: Decimal
    labor_cost: Decimal
    materials: list[Resource]
    materials_cost: Decimal
    missing_prices: list[str]
    total: Decimal
    unit_price: Decimal


def _qty(value: Decimal) -> Decimal:
    return value.quantize(D("0.0001"))


def calculate_work(code: str, region: str, volume: Decimal,
                   concrete_price: Decimal | None = None,
                   rebar_price: Decimal | None = None,
                   steel_price: Decimal | None = None) -> WorkCalc:
    norm = NORMS_BY_CODE[code]
    if region not in REGION_RATES:
        raise KeyError(region)
    if volume <= 0:
        raise ValueError("Hajm noldan katta bo'lishi kerak")
    rate = REGION_RATES[region]
    k = volume / norm.base
    workers_hours = _qty(norm.workers * k)
    machinists_hours = _qty(norm.machinists * k)
    labor_cost = money(workers_hours * rate)

    materials: list[Resource] = []
    missing: list[str] = []
    for name, unit, per_base, price in (
        ("Beton (sinfi loyiha bo'yicha)", "m³", norm.concrete, concrete_price),
        ("Armatura", "t", norm.rebar, rebar_price),
        ("Po'lat konstruksiyalar", "t", norm.steel, steel_price),
    ):
        if per_base == 0:
            continue
        qty = _qty(per_base * k)
        amount = money(qty * price) if price is not None else None
        if price is None:
            missing.append(name)
        materials.append(Resource(name, unit, qty, price, amount))
    materials_cost = money(sum((m.amount for m in materials if m.amount is not None), D("0")))
    total = money(labor_cost + materials_cost)
    return WorkCalc(norm, region, rate, volume, workers_hours, machinists_hours, labor_cost,
                    materials, materials_cost, missing, total, money(total / volume))


DEFAULT_MARKUP = D("25")
FAIR_BAND = D("15")   # ShNK narxidan ±15% — me'yorida


@dataclass(frozen=True)
class BrigadeQuote:
    markup_pct: Decimal
    labor_cost: Decimal          # ShNK bo'yicha ish haqi
    markup_amount: Decimal
    total: Decimal               # brigada narxi = ish haqi + ustama
    unit: str                    # foydalanuvchi kiritgan birlik (m², m³ yoki t)
    unit_price: Decimal          # 1 birlik uchun brigada narxi
    offered: Decimal | None      # taklif qilingan narx, 1 birlik uchun
    offered_total: Decimal | None
    diff_pct: Decimal | None     # (taklif − ShNK) / ShNK × 100
    verdict: str                 # "" | "me'yorida" | "qimmat" | "arzon"


def brigade_quote(labor_cost: Decimal, amount: Decimal, unit: str,
                  markup_pct: Decimal = DEFAULT_MARKUP, offered: Decimal | None = None) -> BrigadeQuote:
    if amount <= 0:
        raise ValueError("Hajm noldan katta bo'lishi kerak")
    if markup_pct < 0:
        raise ValueError("Ustama manfiy bo'lmaydi")
    markup_amount = money(labor_cost * markup_pct / 100)
    total = money(labor_cost + markup_amount)
    unit_price = money(total / amount)
    offered_total = diff = None
    verdict = ""
    if offered is not None:
        offered_total = money(offered * amount)
        if unit_price > 0:
            diff = ((offered - unit_price) / unit_price * 100).quantize(D("0.1"))
            verdict = "me'yorida" if abs(diff) <= FAIR_BAND else ("qimmat" if diff > 0 else "arzon")
    return BrigadeQuote(markup_pct, labor_cost, markup_amount, total, unit, unit_price,
                        offered, offered_total, diff, verdict)

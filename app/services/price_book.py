"""Materialni narx bazasidan topish: kod -> nom -> o'xshash nom."""
from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from difflib import SequenceMatcher

from ..domain.models import Line, PricedLine

FUZZY_THRESHOLD = 0.85

_CYR = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo", "ж": "j", "з": "z",
    "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r",
    "с": "s", "т": "t", "у": "u", "ф": "f", "х": "x", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sh",
    "ъ": "", "ы": "i", "ь": "", "э": "e", "ю": "yu", "я": "ya", "ў": "o", "қ": "q", "ғ": "g", "ҳ": "h",
}


def normalize_name(name: str) -> str:
    """Kirill/lotin farqini, Ø belgisini va bo'shliqlarni bir xil qiladi."""
    text = name.lower()
    for sym in ("ø", "⌀", "∅"):
        text = text.replace(sym, " d")
    text = "".join(_CYR.get(ch, ch) for ch in text)
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


@dataclass
class PriceItem:
    code: str
    name: str
    unit: str
    price: Decimal


class PriceBook:
    def __init__(self, items: list[PriceItem]):
        self.items = items
        self.by_code = {i.code.strip().lower(): i for i in items if i.code.strip()}
        self.by_name = {(normalize_name(i.name), i.unit): i for i in items}
        self._norm = [(normalize_name(i.name), i) for i in items]

    def find(self, line: Line) -> tuple[PriceItem | None, str]:
        if line.code and line.code.strip().lower() in self.by_code:
            item = self.by_code[line.code.strip().lower()]
            if item.unit == line.unit:
                return item, "code"
        key = (normalize_name(line.name), line.unit)
        if key in self.by_name:
            return self.by_name[key], "name"
        best, best_score = None, 0.0
        target = key[0]
        for norm, item in self._norm:
            if item.unit != line.unit:
                continue
            score = SequenceMatcher(None, target, norm).ratio()
            if score > best_score:
                best, best_score = item, score
        if best is not None and best_score >= FUZZY_THRESHOLD:
            return best, "fuzzy"
        return None, "missing"

    def price_lines(self, lines: list[Line]) -> list[PricedLine]:
        result = []
        for line in lines:
            item, source = self.find(line)
            result.append(PricedLine(
                section=line.section, code=line.code, name=line.name, unit=line.unit, qty=line.qty,
                price=item.price if item else None, source=source, note=line.note,
                matched_name=item.name if item else "",
            ))
        return result

"""Summani o'zbek tilida so'z bilan yozish (butun so'm)."""
from __future__ import annotations

from decimal import Decimal

ONES = ["", "bir", "ikki", "uch", "to'rt", "besh", "olti", "yetti", "sakkiz", "to'qqiz"]
TENS = ["", "o'n", "yigirma", "o'ttiz", "qirq", "ellik", "oltmish", "yetmish", "sakson", "to'qson"]
SCALES = ["", "ming", "million", "milliard", "trillion"]


def _three(n: int) -> list[str]:
    words: list[str] = []
    hundreds, rest = divmod(n, 100)
    tens, ones = divmod(rest, 10)
    if hundreds:
        words += [ONES[hundreds], "yuz"]
    if tens:
        words.append(TENS[tens])
    if ones:
        words.append(ONES[ones])
    return words


def number_to_words(value: Decimal | int) -> str:
    n = int(Decimal(value))
    if n == 0:
        return "nol"
    negative = n < 0
    n = abs(n)
    groups: list[int] = []
    while n:
        n, g = divmod(n, 1000)
        groups.append(g)
    words: list[str] = []
    for i in range(len(groups) - 1, -1, -1):
        g = groups[i]
        if not g:
            continue
        words += _three(g)
        if SCALES[i]:
            words.append(SCALES[i])
    text = " ".join(words)
    return ("minus " + text) if negative else text


def amount_in_words(value: Decimal, lang: str = "uz") -> str:
    if lang == "ru":
        return amount_in_words_ru(value)
    text = number_to_words(value)
    return text[0].upper() + text[1:] + " so'm"


# --- Ruscha -------------------------------------------------------------------
RU_ONES_M = ["", "один", "два", "три", "четыре", "пять", "шесть", "семь", "восемь", "девять"]
RU_ONES_F = ["", "одна", "две", "три", "четыре", "пять", "шесть", "семь", "восемь", "девять"]
RU_TEENS = ["десять", "одиннадцать", "двенадцать", "тринадцать", "четырнадцать", "пятнадцать",
            "шестнадцать", "семнадцать", "восемнадцать", "девятнадцать"]
RU_TENS = ["", "", "двадцать", "тридцать", "сорок", "пятьдесят", "шестьдесят", "семьдесят",
           "восемьдесят", "девяносто"]
RU_HUNDREDS = ["", "сто", "двести", "триста", "четыреста", "пятьсот", "шестьсот", "семьсот",
               "восемьсот", "девятьсот"]
# (1, 2–4, 5+) shakllari; tisyacha — ayol jinsi
RU_SCALES = [None, ("тысяча", "тысячи", "тысяч"), ("миллион", "миллиона", "миллионов"),
             ("миллиард", "миллиарда", "миллиардов"), ("триллион", "триллиона", "триллионов")]


def _ru_plural(n: int, forms: tuple[str, str, str]) -> str:
    n100, n10 = n % 100, n % 10
    if 11 <= n100 <= 14:
        return forms[2]
    if n10 == 1:
        return forms[0]
    if 2 <= n10 <= 4:
        return forms[1]
    return forms[2]


def _ru_three(n: int, feminine: bool) -> list[str]:
    words: list[str] = []
    hundreds, rest = divmod(n, 100)
    if hundreds:
        words.append(RU_HUNDREDS[hundreds])
    if 10 <= rest <= 19:
        words.append(RU_TEENS[rest - 10])
    else:
        tens, ones = divmod(rest, 10)
        if tens:
            words.append(RU_TENS[tens])
        if ones:
            words.append((RU_ONES_F if feminine else RU_ONES_M)[ones])
    return words


def number_to_words_ru(value: Decimal | int) -> str:
    n = int(Decimal(value))
    if n == 0:
        return "ноль"
    negative = n < 0
    n = abs(n)
    groups: list[int] = []
    while n:
        n, g = divmod(n, 1000)
        groups.append(g)
    words: list[str] = []
    for i in range(len(groups) - 1, -1, -1):
        g = groups[i]
        if not g:
            continue
        words += _ru_three(g, feminine=(i == 1))
        if RU_SCALES[i]:
            words.append(_ru_plural(g, RU_SCALES[i]))
    text = " ".join(words)
    return ("минус " + text) if negative else text


def amount_in_words_ru(value: Decimal) -> str:
    n = int(Decimal(value))
    text = number_to_words_ru(n)
    return text[0].upper() + text[1:] + " " + _ru_plural(abs(n), ("сум", "сума", "сумов"))

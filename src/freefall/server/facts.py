"""Dates and units, worked out here: the model has no calendar and makes
mistakes with numbers."""

from __future__ import annotations

import re
from datetime import date, timedelta

from .answers import _JOURS, _MOIS

_MONTHS = "january february march april may june july august september october november december".split()
_FEASTS = {
    "christmas": (12, 25), "xmas": (12, 25), "noël": (12, 25), "noel": (12, 25), "christmas eve": (12, 24), "new year": (1, 1), "new years": (1, 1), "new year's": (1, 1),
    "new year's day": (1, 1), "le nouvel an": (1, 1), "new year's eve": (12, 31), "halloween": (10, 31), "valentine's day": (2, 14), "la saint-valentin": (2, 14),
}  # fmt: skip
_DAY = rf"(?P<day>\d{{1,2}})(?:st|nd|rd|th|er)?(?: of)? (?P<month>{'|'.join(_MONTHS + _MOIS)})|(?P<month2>{'|'.join(_MONTHS)})(?: the)? (?P<day2>\d{{1,2}})(?:st|nd|rd|th)?"
_UNTIL = re.compile(rf"(?:how (?P<unit>many days|many weeks|long)(?: is it| are there| do we have| is there)?(?: left)? (?:until|till|before|to)|(?:dans )?combien (?:de jours|de temps)(?: reste[- ]t[- ]il| il reste)? (?:avant|jusqu'(?:à|au))) (?:the )?(?:(?P<feast>{'|'.join(sorted(_FEASTS, key=len, reverse=True))})|{_DAY})")
_WHEN = re.compile(r"(?:what (?:day|date) (?:is it|is|will it be|was it|was) (?P<a>tomorrow|yesterday)|what(?:'s| is) (?P<b>tomorrow|yesterday)(?:'s date)?|(?:tomorrow|yesterday)'s date|quel jour (?:on sera|serons[- ]nous|sera[- ]t[- ]on|on est|c'est) (?P<c>demain))")

_UNITS = {  # name: (kind, how many of the first of its kind)
    "millimeters": ("length", 0.001, r"mm|millim(?:eter|etre|ètre)s?"), "centimeters": ("length", 0.01, r"cm|centim(?:eter|etre|ètre)s?"),
    "meters": ("length", 1.0, r"m|m(?:eter|etre|ètre)s?"), "kilometers": ("length", 1000.0, r"km|kilom(?:eter|etre|ètre)s?"),
    "inches": ("length", 0.0254, r"in|inch(?:es)?|pouces?"), "feet": ("length", 0.3048, r"ft|feet|foot|pieds?"), "yards": ("length", 0.9144, r"yards?"), "miles": ("length", 1609.344, r"miles?|mi"),
    "grams": ("mass", 1.0, r"g|gram(?:me)?s?"), "kilograms": ("mass", 1000.0, r"kg|kilos?|kilogram(?:me)?s?"), "pounds": ("mass", 453.59237, r"lbs?|pounds?|livres?"), "ounces": ("mass", 28.349523, r"oz|ounces?|onces?"),
    "milliliters": ("volume", 0.001, r"ml|millilit(?:er|re)s?"), "liters": ("volume", 1.0, r"l|lit(?:er|re)s?"), "gallons": ("volume", 3.785411784, r"gal|gallons?"), "cups": ("volume", 0.2365882, r"cups?"),
    "degrees Celsius": ("heat", 0.0, r"(?:degrees? )?(?:c|celsius)|degr[ée]s? celsius"), "degrees Fahrenheit": ("heat", 0.0, r"(?:degrees? )?(?:f|fahrenheit)|degr[ée]s? fahrenheit"),
}  # fmt: skip
_CONVERT = (
    re.compile(r"(?:convert |convertis |what(?:'s| is) |how much is )?(?P<n>-?\d{1,9}(?:[.,]\d{1,4})?|an?|one|un|une) ?(?P<a>[^\W\d_][^\d]*?) (?:to|in|into|en) (?P<b>[^\d]+)"),
    re.compile(r"how many (?P<b>[^\d]+?) (?:are|is)(?: there)?(?: in)? (?P<n>-?\d{1,9}(?:[.,]\d{1,4})?|an?|one) ?(?P<a>[^\W\d_][^\d]*)"),
    re.compile(r"combien (?:de |d')(?P<b>[^\d]+?) (?:dans|font|fait) (?P<n>\d{1,9}(?:[.,]\d{1,4})?|un|une) ?(?P<a>[^\W\d_][^\d]*)"),
)


def _unit(said: str) -> str | None:
    return next((name for name, (_, _, called) in _UNITS.items() if re.fullmatch(called, said.strip())), None)


def _number(x: float) -> str:
    return f"{x:,.0f}" if abs(x - round(x)) < 0.0005 else f"{x:,.2f}" if abs(x) >= 1 else f"{x:.4g}"


def convert(phrase: str) -> str | None:
    for pattern in _CONVERT:
        m = pattern.fullmatch(phrase)
        if m is None or (a := _unit(m["a"])) is None or (b := _unit(m["b"])) is None or a == b or _UNITS[a][0] != _UNITS[b][0]:
            continue
        n = float(m["n"].replace(",", ".")) if m["n"][-1].isdigit() else 1.0
        if _UNITS[a][0] == "heat":
            to = n * 9 / 5 + 32 if a == "degrees Celsius" else (n - 32) * 5 / 9
        else:
            to = n * _UNITS[a][1] / _UNITS[b][1]
        return f"{_number(n)} {a} is {_number(to)} {b}."
    return None


def day(phrase: str, today: date) -> str | None:
    if m := _WHEN.fullmatch(phrase):
        then = today + timedelta(days=-1 if "yesterday" in phrase else 1)
        if m["c"]:
            return f"Demain, c'est le {_JOURS[then.weekday()]} {then.day} {_MOIS[then.month - 1]} {then.year}."
        return f"{'Yesterday was' if then < today else 'Tomorrow is'} {then:%A}, {then:%B} {then.day}, {then.year}."
    m = _UNTIL.fullmatch(phrase)
    if m is None:
        return None
    if m["feast"]:
        month, number = _FEASTS[m["feast"]]
    else:
        name, number = m["month"] or m["month2"], int(m["day"] or m["day2"])
        month = (_MONTHS.index(name) if name in _MONTHS else _MOIS.index(name)) + 1
    try:
        then = date(today.year, month, number)
        if then < today:
            then = date(today.year + 1, month, number)
    except ValueError:
        return None  # "February 30"
    left = (then - today).days
    if m["unit"] is None:
        return "C'est aujourd'hui !" if not left else f"Dans {left} jour{'s' * (left > 1)} : le {_JOURS[then.weekday()]} {then.day} {_MOIS[then.month - 1]}."
    if not left:
        return "That is today!"
    weeks = f", about {left / 7:.0f} weeks" if m["unit"] == "many weeks" else ""
    return f"{left} day{'s' * (left != 1)}{weeks}: it is on {then:%A}, {then:%B} {then.day}."


def answer(phrase: str) -> str | None:
    return convert(phrase) or day(phrase, date.today())

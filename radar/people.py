"""Ilu osób dotyczy wyciek: liczba od AI (radar/form.py) albo z tytułu i opisu („390 tys. osób”).

Liczba musi stać we wpisie obok słowa o ludziach lub kontach. Kwoty, karty i dokumenty się nie liczą.
"""
from __future__ import annotations

import re
from collections import Counter

from .cases import clip
from .models import Item

_NUMBER = re.compile(r"(?<![\d.,])(\d{1,3}(?:[ \u00a0.]\d{3})+|\d+(?:,\d{1,2})?)(?![\d])\s*(tys\w*|mln|milion\w*)?", re.I)
_HALF = re.compile(r"\bpół miliona\b", re.I)
_WHO = (r"(?:osób|osoby|osobom|ludzi|klient\w*|użytkownik\w*|kont|kontach|pacjent\w*|pracownik\w*|polaków|pasażer\w*|abonent\w*"
        r"|uczestnik\w*|obywatel\w*|podatnik\w*|poszkodowan\w*|podróżn(?:ych|ym|i)|turyst\w*|cudzoziemc\w*|mieszkańc\w*|wiernych"
        r"|kandydat\w*|student\w*|uczni\w*|czytelnik\w*|gości)\b")
_COUNT = re.compile(r"((?<![\d.,])(?:\d{1,3}(?:[ \u00a0.]\d{3})+|\d{1,9}(?:,\d{1,2})?)\s*(?:tys\w*\.?|mln|milion\w*)?|\bpół miliona|\bmilion)"
                    r"\s+(?:[^\W\d]+ ){0,2}?" + _WHO, re.I)
SMALLEST = 1000             # „24 klientów” z tytułu to za często przypadek; mniejszą liczbę może podać AI
BIGGEST = 8_000_000_000


def numbers(text: str) -> list[int]:
    """„1,6 mln” → 1600000, „16 993” → 16993, „pół miliona” → 500000."""
    out = [500_000] * len(_HALF.findall(text))
    for n, unit in _NUMBER.findall(text):
        value = float(re.sub(r"[ \u00a0.]", "", n).replace(",", "."))
        out.append(round(value * (1000 if unit.lower().startswith("tys") else 1_000_000 if unit else 1)))
    return out


def in_text(text: str) -> int | None:
    for m in _COUNT.finditer(text[:600]):
        n = 1_000_000 if m[1].lower() == "milion" else (numbers(m[1]) or [0])[0]
        if SMALLEST <= n <= BIGGEST:
            return n
    return None


def of_item(i: Item) -> int | None:
    a = i.extra.get("ai") or {}
    if i.kind not in ("news", "reported") or i.kind == "news" and (a.get("cat") != "incydent" or a.get("prob")):
        return None
    n = a.get("people")
    if type(n) is int and 0 < n <= BIGGEST:
        return n
    return in_text(i.title) or in_text(clip(i.summary, 600))


def of_items(items: list[Item]) -> int | None:
    """Liczba, którą podaje najwięcej wpisów sprawy; przy remisie z najnowszego (items są od najnowszych)."""
    found = [n for i in items if (n := of_item(i))]
    return Counter(found).most_common(1)[0][0] if found else None


def label(n: int) -> str:
    """1600000 → „1,6 mln”, 390000 → „390 tys.”, 16993 → „16 993”."""
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}".rstrip("0").rstrip(".").replace(".", ",") + " mln"
    if n >= 1000 and n % 1000 == 0:
        return f"{n // 1000} tys."
    return f"{n:,}".replace(",", " ")

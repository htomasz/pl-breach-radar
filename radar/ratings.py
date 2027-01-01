"""Oceny ustalone ręcznie (radar/ratings.json): wygrywają z AI i nic nie kosztują.

Jeden wiersz na wpis, klucz to jego id z items.json:
  typ      wyciek | atak | dalej (dalszy ciąg znanej sprawy) | kara | nie (to nie zdarzenie)
  sprawy   id wpisu, od którego zaczęła się sprawa (nowa sprawa wskazuje samą siebie); może być kilka
  firma    poszkodowana firma, po przecinku, gdy jest ich kilka
  nazwa    nagłówek sprawy bez nazwy firmy („Lekarz ukarany przez UODO”)
  pewne    false = „prawdopodobnie ta sprawa”: wpis jest w wątku, ale nie na stronie firmy
  dane     rodzaje danych z leak.KINDS zamiast tych od AI; [] = nie potwierdzono, że cokolwiek wyciekło
  tytul    tylko dla czytającego plik, radar go nie używa

Plik powstał 2026-12-22 z ręcznego przejrzenia wszystkich wpisów. Pomyłkę AI poprawia się, dopisując tu wiersz.
"""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path

from .ai import VERSION, attack_type
from .cases import Case, text_of
from .leak import KINDS
from .models import Item

log = logging.getLogger(__name__)

PATH = Path(__file__).with_name("ratings.json")
TYPES = ("wyciek", "atak", "dalej", "kara", "nie")
_ID = re.compile(r"^[0-9a-f]{16}$")


def load(path: Path = PATH) -> dict[str, dict]:
    """Tylko poprawne wiersze; literówka w pliku nie zatrzymuje radaru."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        log.warning("%s: %s, działam bez ręcznych ocen", path.name, type(e).__name__)
        return {}
    out = {}
    for k, r in data.items() if isinstance(data, dict) else []:
        cases = r.get("sprawy", []) if isinstance(r, dict) else None
        if (_ID.match(k) and isinstance(cases, list) and all(isinstance(c, str) and _ID.match(c) for c in cases)
                and r.get("typ") in TYPES and all(isinstance(r.get(f, ""), str) for f in ("firma", "nazwa"))
                and isinstance(r.get("dane", []), list) and all(isinstance(d, str) and d in KINDS for d in r.get("dane", []))):
            out[k] = r
        else:
            log.warning("ratings.json: pomijam błędny wiersz %r", str(k)[:20])
    return out


def rating(i: Item, r: dict, root: Item | None = None) -> dict:
    """Wiersz z pliku w tym samym kształcie co ocena AI (radar/ai.py → _verdict). root: pierwszy wpis sprawy."""
    old, typ, event = i.extra.get("ai") or {}, r["typ"], r["typ"] != "nie"
    case = Case(root.id) if root is not None and (root.extra.get("ai") or {}).get("cases") else None
    if case:
        case.items.append(root)
    return {"v": VERSION, "typ": typ, "cat": "incydent" if event else "inne", "firm": r.get("firma") or None,
            "date": old.get("date") if event else None, "attack": attack_type(typ, text_of(i), case),
            "data": list(r.get("dane", old.get("data") or [])) if event else [], "by": "reczna",
            **({"data_set": True} if event and "dane" in r else {}),
            **({"cases": r.get("sprawy") or [i.id]} if event else {}), **({"name": r["nazwa"]} if event and r.get("nazwa") else {}),
            **({"prob": True} if event and r.get("pewne") is False else {}),
            # liczba osób ustalona wcześniej z artykułu zostaje; znacznik „niepewne” znika, bo ocenił to człowiek
            **({"people": old["people"]} if event and old.get("people") else {})}


def apply(items: list[Item], rows: dict[str, dict] | None = None) -> list[Item]:
    """Wpisuje ręczne oceny do wpisów i zwraca te, które się zmieniły. Drugi raz nie zmienia już niczego."""
    rows = load() if rows is None else rows
    by_id, changed = {i.id: i for i in items}, []
    # dalszy ciąg na końcu: jego rodzaj ataku bierze się z początku sprawy
    for i in sorted((i for i in items if i.id in rows and i.kind == "news"), key=lambda i: rows[i.id]["typ"] == "dalej"):
        r = rows[i.id]
        new = rating(i, r, by_id.get((r.get("sprawy") or [""])[0]))
        if i.extra.get("ai") != new:
            i.extra["ai"] = new
            i.extra.pop("ai_fail", None)
            changed.append(i)
    return changed

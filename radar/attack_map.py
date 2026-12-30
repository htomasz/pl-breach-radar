"""Mapa ataków na stronie głównej: dane (mapa.json) i zwinięty panel pod polem szukania.

Jedna sprawa = jeden punkt, w kraju ofiary (radar/country.py), w dniu swojego najstarszego wpisu (także z archiwum i z powtórek).
Sprawa zaczęta przed tymi 30 dniami, o której nadal się pisze, jest na mapie, ale nie na wykresie nowych spraw.
Nie liczymy samych kar ani deklaracji z leak site'ów (niepotwierdzone). Panel jest w index.html, a skrypt (mapa.js),
kontury (mapa-kontury.json) i dane przeglądarka pobiera dopiero po rozwinięciu, więc strona główna nie zwalnia.
"""
from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path

from .country import country_of, names
from .group import members_of, threads_of
from .models import Item
from .page import ver
from .pages import pl
from .weekly import PL

FILE = "mapa.json"
FILES = ("mapa.js", "mapa-kontury.json")


def _counts(grp: list[Item]) -> bool:
    """Czy to incydent: jest zgłoszenie albo artykuł o wycieku lub ataku, a nie sama kara czy deklaracja przestępców."""
    if any(i.kind == "reported" for i in grp):
        return True
    types = {(i.extra.get("ai") or {}).get("typ") for i in grp if i.kind == "news"}
    return bool(types & {"wyciek", "atak"}) or ("dalej" in types and "kara" not in types)


def _day(i: Item) -> str:
    return f"{i.published_dt.astimezone(PL):%Y-%m-%d}"


def _start(grp: list[Item], history: dict[str, Item]) -> str:
    """Dzień najstarszego wpisu sprawy. Jej początek (ai.cases) bywa już w archiwum albo jest powtórką, której strona nie pokazuje."""
    roots = {c[0] for i in grp if len(c := (i.extra.get("ai") or {}).get("cases") or []) == 1}
    return min(map(_day, [*grp, *(history[r] for r in roots if r in history)]))


def build(items: list[Item], groups: dict[str, str], sectors_of, firms=None, days: int = 30, now: datetime | None = None,
          history: dict[str, Item] | None = None) -> dict:
    """{"days": [pierwszy, ostatni], "cases": [{"c": kod, "d": dzień, "s": [branże], "n": nazwa}], "unknown": ile bez kraju}.

    sectors_of(nazwa wątku albo "", wpisy) → id branż."""
    last = (now or datetime.now(timezone.utc)).astimezone(PL).date()
    first = last - timedelta(days=days - 1)
    rows = [(name, grp) for name, grp in members_of(items, groups).items()]
    rows += [("", [i]) for i in items if not threads_of(i, groups)]
    cases, unknown = [], 0
    for name, grp in rows:
        if not _counts(grp):
            continue
        firm = name or next((f for i in grp if (f := (i.extra.get("ai") or {}).get("firm"))), None)
        cc = country_of(grp, firm, firms)
        if not cc:
            unknown += 1
            continue
        d = min(_start(grp, history or {}), last.isoformat())
        cases.append({"c": cc, "d": d, "s": sectors_of(name, grp), "n": name})
    cases.sort(key=lambda c: (c["d"], c["n"]))
    return {"days": [first.isoformat(), last.isoformat()], "cases": cases, "unknown": unknown}


def write(data: dict, out: Path) -> None:
    (out / FILE).write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def panel(data: dict | None) -> str:
    """Zwinięty pasek; w środku lista krajów, którą po rozwinięciu zastępuje mapa. Bez skryptu zostaje lista."""
    cases = (data or {}).get("cases") or []
    if not cases:
        return ""
    n = Counter(c["c"] for c in cases)
    home, abroad = n["PL"], len(cases) - n["PL"]
    table = ", ".join(f"{escape(names()[cc])} {k}" for cc, k in n.most_common())
    none = f" Bez ustalonego kraju: {int(data['unknown'])}." if data.get("unknown") else ""
    script, shapes = (f"{f}?v={ver(f)}" for f in FILES)
    return (f'<details class="panel" id="p-map" data-js="{script}" data-shapes="{shapes}" data-cases="{FILE}"><summary>'
            f'<span class="dchev">▶</span><span>Mapa<span class="wide"> i wykres</span> ataków</span> <span class="dim"><span class="wide">ostatnie 30 dni: </span>'
            f'{home} w Polsce, {abroad} za granicą</span></summary><div class="pbody"><div id="map" aria-live="off"></div>'
            f'<p class="dim" id="maplist">{len(cases)} {pl(len(cases), "sprawa", "sprawy", "spraw")} według kraju ofiary: {table}.{none}</p>'
            '<p class="dim">Kraj to siedziba firmy albo miejsce, o którym pisze artykuł. To sprawy opisane głównie w polskich mediach, '
            'a nie wszystkie ataki na świecie. Bez kar i bez niepotwierdzonych wpisów przestępców.</p></div></details>')

"""Pomiar kontroli przed publikacją (radar/judge.py) na newsach z 25–27.12.2026 (tests/ocena/kontrola.json).

    python -m radar.evaluate --wzor kontrola        # GEMINI_API_KEY, a do drugiego głosu CF_ACCOUNT_ID i CF_AI_TOKEN

Odtwarza kolejne przebiegi radaru: „bylo” to ocena, którą AI dało wtedy naprawdę, więc głównego modelu nie pytamy drugi raz.
Potem działają dzisiejsze reguły i kontrola, a wynik porównujemy z poprawną oceną (ustalił Claude 27.12.2026 razem
z ręcznymi ocenami z radar/ratings.json). Najważniejsza miara: ile prawdziwych zdarzeń by zniknęło. Niczego nie zapisuje.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path

from . import ai, form, judge, prompt
from .cases import Cases, text_of
from .models import Item, parse_iso

GOLD = Path(__file__).resolve().parent.parent / "tests" / "ocena" / "kontrola.json"
SAME_RUN = timedelta(minutes=10)


def load(path: Path = GOLD) -> list[tuple[Item, dict]]:
    out = []
    for g in json.loads(path.read_text(encoding="utf-8")):
        i = Item("ocena", g["z"], g["t"], f"https://example.org/{g['id']}", g["d"], summary=g.get("s", ""))
        i.id = g["id"]
        if g.get("via"):            # wpis z Google News: opis to tylko nazwa redakcji
            i.url, i.summary = f"https://news.google.com/{g['id']}", f"via {g['via']}"
        if g.get("o"):
            i.extra["orig_title"] = g["o"]
        out.append((i, g))
    return out


def _true(i: Item, g: dict) -> Item:
    new = Item(**{**i.to_dict(), "extra": dict(i.extra)})
    event = g["typ"] != "nie"
    new.extra["ai"] = {**ai._verdict(g["typ"], ai.attack_type(g["typ"], text_of(i)), g.get("sprawy") or [], g.get("firma"), [], "ai",
                                     g.get("pewne") is False and event), "checked": True}
    return new


def runs(rows: list[tuple[Item, dict]]) -> list[list[tuple[Item, dict]]]:
    """Wpisy do sprawdzenia, podzielone na przebiegi radaru, w których przyszły."""
    out: list[list[tuple[Item, dict]]] = []
    last = None
    for i, g in sorted((r for r in rows if not r[1].get("historia")), key=lambda r: (r[1]["f"], r[0].id)):
        when = parse_iso(g["f"])
        if last is None or when - last > SAME_RUN:
            out.append([])
        out[-1].append((i, g))
        last = when
    return out


def _then(i: Item, g: dict, cases: Cases) -> dict:
    """Ocena z tamtego przebiegu, przepuszczona przez dzisiejsze reguły o znanych firmach."""
    b = g["bylo"]
    if b["by"] == "ai" and (rule := ai.by_rule(i, cases)):
        return rule             # dziś rozstrzygają to reguły, zanim radar zapyta AI
    old = {**ai._verdict(b["typ"], b.get("attack", "inne"), b.get("cases") or [], b.get("firm"), b.get("data") or [], b["by"],
                         bool(b.get("prob"))), **({"unsure": True} if b.get("unsure") else {})}
    case = cases.of_firm(b["firm"], i.published_dt) if b["typ"] == "dalej" and len(b.get("cases") or []) == 1 and b.get("firm") else None
    moved = b["typ"] == "dalej" and b.get("firm") and len(b.get("cases") or []) == 1 and i.id not in b["cases"] and not case     # „KFC Japan” to dziś osobna sprawa
    if moved or case and i.id not in b["cases"] and (case.key not in b["cases"] or cases.new_event(i, case)):
        q = prompt.Question(prompt.Prompt("", ""), [i], [])
        return form.resolve(i, form.Answer("zdarzenie", firm=b["firm"], data=",".join(b.get("data") or [])), q, cases)
    return old


def _place(typ: str, cases: list[str], own: str) -> frozenset[str]:
    """Gdzie wpis stoi: ukryty (pusty zbiór), osobno (sam) albo w sprawie."""
    return frozenset() if typ == "nie" else frozenset(cases or [own])


@dataclass
class Result:
    n: int = 0
    asked: int = 0
    silent: int = 0             # Gemini nie odpowiedziało: tych wpisów pomiar nie obejmuje
    before: int = 0
    after: int = 0
    lost: list[str] = field(default_factory=list)       # prawdziwe zdarzenia, które by zniknęły ze strony
    lines: list[str] = field(default_factory=list)      # wpisy, które stoją inaczej niż wtedy albo źle
    today: list[str] = field(default_factory=list)      # wpisy z 27.12


def measure(rows: list[tuple[Item, dict]], cfg: dict, session) -> Result:
    out, title = Result(), {i.id: i.title for i, _ in rows}
    past = [_true(i, g) for i, g in rows if g.get("historia")]

    def show(place: frozenset[str], own: str) -> str:
        return ("ukryty" if not place else "osobno" if place == {own} else
                "w sprawie: " + "; ".join(title.get(c, "?")[:45] for c in sorted(place - {own})))

    for group in runs(rows):
        now = max(parse_iso(g["f"]) for _, g in group)
        rated = [p for p in past if p.published_dt <= now]
        batch = []
        for i, g in sorted(group, key=lambda r: r[0].published_dt):
            i.extra["ai"] = _then(i, g, Cases([*rated, *batch]))
            batch.append(i)
        ai.rejoin(batch, rated)
        waiting = {i.id for i in judge.pending(batch, Cases([*rated, *batch]))}
        judge.check(batch, rated, {**cfg, "enabled": True, "judge": True}, session)
        for i, g in group:
            a = i.extra["ai"]
            then = _place(g["bylo"]["typ"], g["bylo"].get("cases") or [], i.id)
            new, good = _place(a["typ"], a.get("cases") or [], i.id), _place(g["typ"], g.get("sprawy") or [], i.id)
            out.n += 1
            out.asked += i.id in waiting
            out.silent += i.id in waiting and not a.get("checked")
            was_ok, ok = bool(then & good) or then == good, bool(new & good) or new == good
            out.before += not was_ok
            out.after += not ok
            if good and not new:
                out.lost.append(i.title)
            mark = "✓" if ok else "✗"
            line = f"{mark} {i.title[:90]}\n    było: {show(then, i.id)}; teraz: {show(new, i.id)}" + (", niepewne" if a.get("unsure") else "") + \
                   ("" if ok else f"; ma być: {show(good, i.id)}")
            if new != then or not ok:
                out.lines.append(line)
            day = g["d"][:10]
            if day == "2026-12-27":
                out.today.append(line)
        past += [_true(i, g) for i, g in group]
    return out


def table(r: Result) -> str:
    return "\n".join(["| | wynik |", "|---|---|", f"| wpisy | {r.n} |", f"| pytane w kontroli | {r.asked} |",
                      f"| bez odpowiedzi | {r.silent} |", f"| błędy przed | {r.before} |", f"| błędy po | {r.after} |",
                      f"| ukryte prawdziwe zdarzenia | {len(r.lost)} |"])

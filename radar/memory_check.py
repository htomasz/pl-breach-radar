"""Pomiar pamięci podobnych spraw (radar/memory.py): te same wpisy oceniane bez niej i z nią.

    python -m radar.evaluate --wzor pamiec          # CF_ACCOUNT_ID i CF_AI_TOKEN; Actions → ocena AI → „pamiec”

Dwa zestawy z poprawnymi ocenami:
- „wzorzec”: tests/ocena/wpisy.json (90 wpisów do 22.12.2026),
- „trudne”: wpisy z 25–30.12.2026 bez nazwy ofiary w tytule, o które radar naprawdę pytał AI albo które trzeba było poprawić
  ręcznie (kontrola.json i pamiec.json). Oceny z pamiec.json to stan radaru z 30.12 przejrzany przez Claude; wpisy niejednoznaczne pominięto.
Mierzone jest AI z ai.model i ai.second, bez reguł z radar/cases.py, które część tych wpisów rozstrzygają same.

Uczciwość: „Wcześniej” nie pokazuje mierzonemu wpisowi ocen tej samej sprawy ani wpisów z TOO_CLOSE wokół niego, bo wtedy test
podpowiadałby odpowiedź. Niczego nie zapisuje i niczego nie włącza. Nie rusza, gdy dziś zabrakłoby na to neuronów.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path

import requests

from . import ai, evaluate, form, memory, ratings
from .archive import Archive
from .budget import Budget, neurons, tokens
from .cases import Cases
from .group import split_firms
from .models import Item

ROOT = Path(__file__).resolve().parent.parent
TOO_CLOSE = timedelta(days=3)
SAFE = ("nowe widoczne", "nieukryte")       # tych miar pamięć nie może pogorszyć
MIN_GAIN = 4                                # mniejsza różnica bywa przypadkiem: ten sam model daje raz tak, raz inaczej
CEILING = 9500                              # z 10 000 darmowych neuronów na dobę


def _named(g: dict) -> bool:
    title = Item("ocena", g["z"], g["t"], "", g["d"])
    return any(ai.valid_firm(n, title) for n in split_firms(g.get("firma")))


def load_hard() -> list[tuple[Item, dict]]:
    folder = ROOT / "tests" / "ocena"
    old = [g if not g.get("historia") and g["bylo"]["by"] == "ai" and not _named(g) else {**g, "historia": True}
           for g in json.loads((folder / "kontrola.json").read_text(encoding="utf-8"))]
    return evaluate._rows(old + json.loads((folder / "pamiec.json").read_text(encoding="utf-8")))


SETS = {"wzorzec": evaluate.load, "trudne": load_hard}


def manual(data: Path = ROOT / "data") -> list[Item]:
    """Wpisy z ręczną oceną razem z ich treścią, ze stanu i z archiwum."""
    raw = json.loads((data / "items.json").read_text(encoding="utf-8"))
    raw = raw if isinstance(raw, list) else raw.get("items", raw)
    items = {i.id: i for i in [*Archive(data / "archive").items(), *(Item.from_dict(d) for d in (raw.values() if isinstance(raw, dict) else raw))]}
    ratings.apply(list(items.values()))
    return [i for i in items.values() if i.kind == "news" and (i.extra.get("ai") or {}).get("by") == "reczna"]


def fair(golds: dict[str, dict]):
    """skip dla Memory: przykład z tej samej sprawy albo z tych samych dni to gotowa odpowiedź."""
    def skip(i: Item, old: Item) -> bool:
        return (abs(i.published_dt - old.published_dt) <= TOO_CLOSE
                or bool(set(golds.get(i.id, {}).get("sprawy") or []) & set(old.extra["ai"].get("cases") or [])))
    return skip


def hints(rows: list, mem, size: int) -> tuple[int, int]:
    """Ile razy właściwa sprawa była wśród podpowiedzi „Podobne” przy dalszym ciągu. Bez pytania AI."""
    gold, hit, n = {i.id: g for i, g in rows}, 0, 0
    for batch, before in evaluate.parts(rows, size):
        cases = Cases(before, mem)
        for i in batch:
            if gold[i.id]["typ"] == "dalej" and (want := set(gold[i.id]["sprawy"]) & set(cases.all)):
                n += 1
                hit += any(c.key in want for c in cases.similar(i, form._lead(i)))
    return hit, n


def estimate(cfg: dict, mem, size: int) -> int:
    """Neurony na oba przebiegi, z zapasem: wejście z długości tekstu, wyjście jak przy pełnym formularzu."""
    total = 0.0
    for load in SETS.values():
        for batch, before in evaluate.parts(load(), size):
            for m in (None, mem):
                text = form.build(batch, Cases(before, m)).text
                total += neurons(cfg.get("model") or ai.DEFAULT_MODEL, tokens(form.SYSTEM) + tokens(text), 20 * len(batch))
    return round(total)


@dataclass
class Arm:
    total: dict[str, tuple[int, int]] = field(default_factory=dict)
    good: dict[str, bool] = field(default_factory=dict)         # id → wszystkie pola się zgadzają
    done: int = 0
    n: int = 0


def ask(rows: list, cfg: dict, session, mem) -> Arm:
    done = evaluate.measure(rows, {**cfg, "_form": form, "_memory": mem, "_backup": None}, session)
    todo = evaluate.asked(rows)
    return Arm(evaluate.score(rows)[0], {i.id: bool(i.extra.get("ai")) and all(evaluate.check(i, g).values()) for i, g in todo}, done, len(todo))


def verdict(pairs: list[tuple[Arm, Arm]]) -> str:
    if any(a.done < a.n for pair in pairs for a in pair):
        return "Test niepełny: AI nie odpowiedziało na wszystko. Z tych liczb nie ma wniosku."
    if worse := [k for k in SAFE if sum(new.total[k][0] for _, new in pairs) < sum(old.total[k][0] for old, _ in pairs)]:
        return f"Nie włączać: z pamięcią gorzej wypada „{'”, „'.join(worse)}”, czyli prawdziwe zdarzenie mogłoby zniknąć."
    gain = sum(sum(new.good.values()) - sum(old.good.values()) for old, new in pairs)
    if gain >= MIN_GAIN:
        return f"Lepiej z pamięcią: o {gain} poprawnych wpisów więcej, a żadne zdarzenie więcej nie zniknęło. Można włączyć."
    return f"Bez wyraźnej różnicy ({gain:+d} poprawnych wpisów, liczy się dopiero {MIN_GAIN}). Nie warto włączać."


def table(results: dict[str, tuple[Arm, Arm]], found: dict[str, tuple]) -> str:
    out = ["| | bez pamięci | z pamięcią |", "|---|---|---|"]
    for name, (old, new) in results.items():
        out.append(f"| {name}: wpis w całości dobrze | {sum(old.good.values())}/{old.n} | {sum(new.good.values())}/{new.n} |")
        out += [f"| {name}: {k} | {old.total[k][0]}/{old.total[k][1]} | {new.total[k][0]}/{new.total[k][1]} |" for k in old.total]
        a, b = found[name]
        out.append(f"| {name}: właściwa sprawa w podpowiedziach | {a[0]}/{a[1]} | {b[0]}/{b[1]} |")
    return "\n".join(out)


def main(cfg: dict) -> int:
    session = requests.Session()
    budget = cfg["_budget"] = Budget(ROOT / "data" / "ai-usage.json", {"daily_neurons": CEILING, "reserve_new": 0})
    start, golds = budget.used, {i.id: g for load in SETS.values() for i, g in load()}
    if (vectors := memory.cloudflare(session)) is None or ai.cloudflare(cfg, session) is None:
        print("Brak CF_ACCOUNT_ID / CF_AI_TOKEN albo zła nazwa modelu.")
        return 2
    size = max(1, min(int(cfg.get("batch", 15)), 25))
    cost = estimate(cfg, None, size)        # z góry, jeszcze bez przykładów z pamięci
    if start + 1.1 * cost > CEILING:
        print(f"Test potrzebuje ok. {round(1.1 * cost)} neuronów, a radar zużył dziś już {start:.0f} z 10 000. Uruchom go rano, po 1:00 (2:00 latem).")
        return 2
    mem = memory.Memory(None, vectors, budget, fair(golds))
    everything = list({i.id: i for load in SETS.values() for i, _ in load()}.values())
    mem.sync(everything, manual(), within=timedelta(days=3650))
    if lack := sum(i.id not in mem.prints for i in everything):
        print(f"Brakuje {lack} odcisków, więc test nie ma sensu. Spróbuj później.")
        return 1
    results, found, changed = {}, {}, []
    for name, load in SETS.items():
        rows = load(), load()
        results[name] = old, new = ask(rows[0], cfg, session, None), ask(rows[1], cfg, session, mem)
        found[name] = hints(load(), None, size), hints(load(), mem, size)
        changed += [f"{'poprawione' if new.good[i.id] else 'zepsute'} [{name}] {i.title[:100]}" for i, _ in evaluate.asked(rows[0]) if old.good[i.id] != new.good[i.id]]
        wrong = evaluate.score(rows[1])[1]
        print(f"\n{name}, pomyłki z pamięcią:", *(f"- {w}" for w in wrong or ["brak"]), sep="\n")
    text = "\n\n".join([table(results, found), f"**Wniosek:** {verdict(list(results.values()))}", f"Zużyte neurony: ok. {round(budget.used - start)}"])
    print("\nZmienione wpisy:", *(changed or ["brak"]), "", text, sep="\n")
    evaluate._summary(f"### Pamięć podobnych spraw\n\n{text}\n")
    return int(any(a.done < a.n for pair in results.values() for a in pair))

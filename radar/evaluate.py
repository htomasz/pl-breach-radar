"""Pomiar trafności AI na wpisach ocenionych ręcznie (tests/ocena/wpisy.json).

    python -m radar.evaluate                        # model z config.yaml
    python -m radar.evaluate --model @cf/…/…        # inny model, bez zmiany ustawień radaru
    python -m radar.evaluate --model gemini-3.5-flash-lite     # zapas (GEMINI_API_KEY, ok. 7 zapytań)
    python -m radar.evaluate --wzor 2               # nowszy wzór pytania (radar/form.py); „oba” = jeden po drugim
    python -m radar.evaluate --wzor kontrola        # kontrola przed publikacją (radar/judge.py), ok. 15 zapytań do Gemini
    python -m radar.evaluate --wzor pamiec          # te same wpisy bez pamięci i z pamięcią (radar/memory_check.py)

Potrzebuje CF_ACCOUNT_ID i CF_AI_TOKEN (Gemini: GEMINI_API_KEY). Mierzy zawsze jeden model, bez reguł z radar/cases.py
i bez przechodzenia na zapas. Niczego nie zapisuje i nie zmienia strony. Zużywa ok. 1000 neuronów na wzór z dziennego limitu.

Wzorzec (oceny ustalił Claude 2026-12-22, ta sama praca co radar/ratings.json): wiersz z „historia” to wcześniejszy wpis,
z którego powstaje lista znanych spraw; pozostałe wpisy ocenia model, a przed każdą paczką zna on poprawną historię.

Dodatek (tests/ocena/opisy.json, z 2026-12-24): wpisy z nazwą ofiary dopiero w opisie i liczby osób. Ma osobne wyniki, a leży
w osobnym pliku, bo zmiana wpisy.json uruchamia w radarze samoczynne porównanie modeli (radar/compare.py).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import requests
import yaml

from . import ai, form, gemini, replay
from .cases import text_of
from .group import firm_key, split_firms
from .models import Item

ROOT = Path(__file__).resolve().parent.parent
GOLD = ROOT / "tests" / "ocena" / "wpisy.json"
EXTRA = ROOT / "tests" / "ocena" / "opisy.json"
PATTERNS = {"1": None, "2": form}       # None = poprzedni wzór (radar/prompt.py)


def load(path: Path = GOLD) -> list[tuple[Item, dict]]:
    """Wszystkie wiersze wzorca, od najstarszego. Wpisy do oceny to te bez „historia”."""
    return _rows(json.loads(path.read_text(encoding="utf-8")))


def load_extra() -> tuple[list[tuple[Item, dict]], dict]:
    """(wiersze dodatku, dla których cały główny wzorzec jest historią; {id: ile osób})"""
    extra = json.loads(EXTRA.read_text(encoding="utf-8"))
    past = [{**g, "historia": True} for g in json.loads(GOLD.read_text(encoding="utf-8"))]
    return _rows(past + extra["wpisy"]), extra["osoby"]


def _rows(data: list[dict]) -> list[tuple[Item, dict]]:
    out = []
    for g in data:
        it = Item("ocena", g["z"], g["t"], f"https://example.org/{g['id']}", g["d"], summary=g.get("s", ""))
        it.id = g["id"]
        if g.get("o"):
            it.extra["orig_title"] = g["o"]
        out.append((it, g))
    return sorted(out, key=lambda r: (r[0].published_dt, r[0].id))


def asked(rows: list[tuple[Item, dict]]) -> list[tuple[Item, dict]]:
    return [(i, g) for i, g in rows if not g.get("historia")]


def _true(it: Item, g: dict) -> Item:
    """Kopia wpisu z poprawną oceną."""
    new = Item(**it.to_dict())
    event = g["typ"] != "nie"
    new.extra = {**it.extra, "ai": {
        "v": ai.VERSION, "typ": g["typ"], "cat": "incydent" if event else "inne", "firm": g.get("firma"), "date": None,
        "attack": ai.attack_type(g["typ"], text_of(it)), "data": g.get("dane") or [], "by": "reczna",
        **({"cases": g["sprawy"]} if event else {}), **({"name": g["nazwa"]} if g.get("nazwa") else {}),
        **({"prob": True} if g.get("pewne") is False else {})}}
    return new


def parts(rows: list[tuple[Item, dict]], size: int) -> list[tuple[list[Item], list[Item]]]:
    """[(paczka, poprawnie ocenione wpisy sprzed niej)]"""
    todo = [i for i, _ in asked(rows)]
    out = []
    for k in range(0, len(todo), size):
        batch = todo[k:k + size]
        ids = {i.id for i in batch}
        # sprawa, która zaczęła się w trakcie paczki, też musi być na liście (radar pytałby o te wpisy w osobnych przebiegach)
        roots = {c for i, g in rows if i.id in ids for c in g.get("sprawy", [])}
        out.append((batch, [_true(i, g) for i, g in rows if i.id not in ids
                            and (i.published_dt <= batch[0].published_dt or i.id in roots)]))
    return out


def measure(rows: list[tuple[Item, dict]], cfg: dict, session, stats: Counter | None = None) -> int:
    """Pyta model o wpisy wzorca, paczka po paczce. Zwraca liczbę ocenionych."""
    stats, done = Counter() if stats is None else stats, 0
    size = max(1, min(int(cfg.get("batch", 15)), 25))
    for batch, before in parts(rows, size):
        ai.classify_items(batch, {**cfg, "max_per_run": size}, session, rated=before, stats=stats, rules=False)
        done += sum(bool(i.extra.get("ai")) for i in batch)     # razem z bliźniakami, które przepisały gotową ocenę
        if stats["przerwane"]:
            break
    return done


def _firms(name: str | None) -> set[tuple[str, ...]]:
    return {firm_key(p) for p in split_firms(name)}


def check(it: Item, gold: dict) -> dict[str, bool]:
    """Które pola się zgadzają. „nowe widoczne” to najważniejsza miara: nowy wyciek nie może zniknąć ani trafić pod cudzą
    sprawę. Osobno „powtórki zwinięte”: dalszy ciąg rozpoznany jako dalszy ciąg właściwej sprawy."""
    a, typ = it.extra.get("ai") or {}, gold["typ"]
    # bliźniak pierwszego wpisu sprawy (ten sam artykuł w Google News) przepisuje jego ocenę, więc ma typ początku sprawy
    copied = typ == "dalej" and a.get("typ") in ("wyciek", "atak") and it.id not in (a.get("cases") or [it.id])
    out = {"typ": a.get("typ") == typ or copied and a["cases"] == gold["sprawy"]}
    new = typ in ("wyciek", "atak")
    if new:
        out["nowe widoczne"] = a.get("typ") in ("wyciek", "atak") or a.get("cases") == [it.id]
        # nazwy, której nie ma we wpisie („znana drogeria”), model nie może podać
        if names := [n for n in split_firms(gold.get("firma")) if ai.valid_firm(n, it)]:
            out["firma"] = _firms(a.get("firm")) == _firms(", ".join(names))
    elif typ == "dalej":
        out["powtórki zwinięte"] = bool(set(a.get("cases") or []) & set(gold["sprawy"]))
    if typ != "nie":
        out["nieukryte"] = bool(a) and not ai.hidden(it, ("poradnik", "reklama", "inne"))
        if "dane" in gold:          # tylko wpisy, w których pada nazwa jakichś danych
            out["dane"] = sorted(a.get("data") or []) == sorted(gold["dane"])
    return out


def score(rows: list[tuple[Item, dict]]) -> tuple[dict[str, tuple[int, int]], list[str]]:
    """({pole: (trafione, wszystkie)}, opis pomyłek)"""
    total: dict[str, list[int]] = {}
    wrong, name = [], {g["id"]: g.get("firma") or g["t"][:40] for _, g in rows}
    for it, gold in asked(rows):
        a = it.extra.get("ai")
        res = check(it, gold)
        for k, ok in res.items():
            t = total.setdefault(k, [0, 0])
            t[0] += ok
            t[1] += 1
        if bad := [k for k, ok in res.items() if not ok]:
            def show(typ, cases, firm, data):
                old = ", ".join(name.get(c, "?") for c in cases or [] if c != it.id)
                return f"{typ} / {old or '-'} / {firm or '-'} / {','.join(data or []) or '-'}"
            got = show(a.get("typ"), a.get("cases"), a.get("firm"), a.get("data")) if a else "brak odpowiedzi"
            want = show(gold["typ"], gold.get("sprawy"), gold.get("firma"), gold.get("dane"))
            wrong.append(f"{it.title[:80]}\n    źle: {', '.join(bad)}; model: {got}; wzorzec: {want}")
    return {k: (a, b) for k, (a, b) in total.items()}, wrong


def names_found(rows: list[tuple[Item, dict]]) -> tuple[int, int]:
    """Dodatek: ile wpisów z nazwą ofiary w tekście dostało właściwą nazwę, także przy dalszym ciągu sprawy."""
    todo = [(i, g) for i, g in asked(rows) if g.get("firma")]
    return sum(_firms((i.extra.get("ai") or {}).get("firm")) in (_firms(g["firma"]), _firms(g.get("pelna") or g["firma"])) for i, g in todo), len(todo)


def people_found(rows: list[tuple[Item, dict]], people: dict) -> tuple[int, int]:
    """Ile razy liczba osób się zgadza; null we wzorcu = liczba we wpisie to pieniądze albo coś innego, ma zostać puste."""
    todo = [(i, people[i.id]) for i, _ in asked(rows) if i.id in people]
    return sum((i.extra.get("ai") or {}).get("people") in (want if isinstance(want, list) else [want]) for i, want in todo), len(todo)


@dataclass
class Result:
    main: dict[str, tuple[int, int]]
    extra: dict[str, tuple[int, int]]
    wrong: list[str]
    done: int
    n: int
    neurons: int


def run(pattern: str, cfg: dict, session) -> Result:
    """Jeden wzór na głównym zestawie i na dodatku. Główny idzie w tych samych paczkach co zawsze, żeby dało się go
    porównać z wcześniejszymi pomiarami."""
    usage: Counter = Counter()
    cfg = {**cfg, "_form": PATTERNS[pattern], "_usage": usage}
    rows, (more, people) = load(), load_extra()
    done = measure(rows, cfg, session)
    if done == len(asked(rows)):        # po odmowie nie pytamy dalej
        done += measure(more, cfg, session)
    (main, wrong), (extra, wrong2) = score(rows), score(more)
    extra = {**extra, "nazwa z opisu": names_found(more)}
    if pattern == "2":                  # pierwszy wzór o to nie pyta
        a, b = people_found(rows, people), people_found(more, people)
        extra["ile osób"] = (a[0] + b[0], a[1] + b[1])
    return Result(main, extra, wrong + [f"[dodatek] {w}" for w in wrong2], done, len(asked(rows)) + len(asked(more)), round(usage["neurons"]))


def table(results: dict[str, Result]) -> str:
    """Tabela Markdown: wiersz = miara, kolumna = wzór."""
    def cell(v: tuple[int, int] | None) -> str:
        return f"{v[0]}/{v[1]} ({100 * v[0] / v[1]:.0f}%)" if v and v[1] else "nie pyta"

    out = ["| | " + " | ".join(f"wzór {k}" for k in results) + " |", "|---" * (len(results) + 1) + "|"]
    for part, title in (("main", ""), ("extra", "dodatek: ")):
        for k in dict.fromkeys(k for r in results.values() for k in getattr(r, part)):
            out.append(f"| {title}{k} | " + " | ".join(cell(getattr(r, part).get(k)) for r in results.values()) + " |")
    out.append("| ocenione wpisy | " + " | ".join(f"{r.done}/{r.n}" for r in results.values()) + " |")
    out.append("| neurony | " + " | ".join(str(r.neurons or "brak danych") for r in results.values()) + " |")
    return "\n".join(out)


def _summary(text: str) -> None:
    """Podsumowanie przebiegu w Actions: same liczby, bez tytułów z internetu."""
    if path := os.getenv("GITHUB_STEP_SUMMARY"):
        with open(path, "a", encoding="utf-8") as f:
            f.write(text)


def check_judge(cfg: dict) -> int:
    """Pomiar kontroli przed publikacją. 1 = coś prawdziwego by zniknęło albo Gemini nie na wszystko odpowiedziało."""
    cfg["_backup"] = gemini.Gemini.build({**(cfg.get("fallback") or {}), "enabled": True, "max_requests_per_run": 60})
    if cfg["_backup"] is None:
        print("Brak GEMINI_API_KEY.")
        return 2
    r = replay.measure(replay.load(), cfg, requests.Session())
    head = f"Kontrola: {cfg['_backup'].model}, drugi głos: {cfg.get('second') if ai.credentials() else 'brak kluczy Cloudflare'}"
    print(head, replay.table(r), sep="\n\n")
    for name, lines in (("Prawdziwe zdarzenia, które by zniknęły", r.lost), ("Zmienione albo błędne", r.lines), ("Wszystkie wpisy z 27.12", r.today)):
        print(f"\n{name}:", *(lines or ["brak"]), sep="\n")
    _summary(f"### Kontrola przed publikacją\n\n{head}\n\n{replay.table(r)}\n")
    return int(bool(r.lost or r.silent))


def main() -> int:
    p = argparse.ArgumentParser(prog="radar.evaluate", description="Trafność AI na wpisach ocenionych ręcznie")
    p.add_argument("-c", "--config", default=str(ROOT / "config.yaml"))
    p.add_argument("--model", default="", help="model Workers AI, np. @cf/meta/llama-3.3-70b-instruct-fp8-fast")
    p.add_argument("--wzor", default="1", choices=[*PATTERNS, "oba", "kontrola", "pamiec"], help="2 = używany w radarze (radar/form.py), 1 = poprzedni")
    a = p.parse_args()
    cfg = dict((yaml.safe_load(Path(a.config).read_text(encoding="utf-8")) or {}).get("ai") or {})
    cfg["enabled"] = True
    if a.wzor == "kontrola":
        return check_judge(cfg)
    if a.wzor == "pamiec":
        from . import memory_check       # tu, bo sam korzysta z tego pliku
        return memory_check.main(cfg)
    if a.model:
        cfg["model"] = a.model
        cfg.pop("second", None)     # podany model mierzymy sam; bez niego cały układ z config.yaml
    if gemini.MODEL.match(str(cfg.get("model") or "")):
        cfg["_backup"] = gemini.Gemini.build({**(cfg.get("fallback") or {}), "enabled": True, "model": cfg["model"],
                                              "max_requests_per_run": 50})
    if ai.connect(cfg, requests.Session()) is None:
        print("Brak CF_ACCOUNT_ID / CF_AI_TOKEN (dla Gemini: GEMINI_API_KEY) albo zła nazwa modelu.")
        return 2
    results = {k: run(k, cfg, requests.Session()) for k in (PATTERNS if a.wzor == "oba" else [a.wzor])}
    two = f" + {cfg['second']} (sprawdza NIE)" if cfg.get("second") else ""
    head = f"Model: {cfg.get('model') or ai.DEFAULT_MODEL}{two}, wersja ocen: {ai.VERSION}"
    print(head, table(results), sep="\n\n")
    for k, r in results.items():
        print(f"\nWzór {k}, pomyłki:" if r.wrong else f"\nWzór {k}: bez pomyłek.")
        print("\n".join(f"- {w}" for w in r.wrong))
    _summary(f"### Ocena AI\n\n{head}\n\n{table(results)}\n")
    return 0 if all(r.done == r.n for r in results.values()) else 1


if __name__ == "__main__":
    import logging
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    sys.exit(main())

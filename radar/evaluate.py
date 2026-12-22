"""Pomiar trafności AI na wpisach ocenionych ręcznie (tests/ocena/wpisy.json).

    python -m radar.evaluate                        # model z config.yaml
    python -m radar.evaluate --model @cf/…/…        # inny model, bez zmiany ustawień radaru
    python -m radar.evaluate --model gemini-3.5-flash-lite     # zapas (GEMINI_API_KEY, ok. 6 zapytań)

Potrzebuje CF_ACCOUNT_ID i CF_AI_TOKEN (Gemini: GEMINI_API_KEY). Mierzy zawsze jeden model, bez przechodzenia na zapas. Niczego nie zapisuje i nie zmienia strony. Zużywa ok. 1000 neuronów
z dziennego limitu. We wzorcu lista oznacza kilka dopuszczalnych odpowiedzi (np. poradnik albo inne).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import requests
import yaml

from . import ai, gemini
from .firms import split_firms
from .group import firm_key
from .models import Item

ROOT = Path(__file__).resolve().parent.parent
GOLD = ROOT / "tests" / "ocena" / "wpisy.json"


def load(path: Path = GOLD) -> list[tuple[Item, dict]]:
    out = []
    for n, g in enumerate(json.loads(path.read_text(encoding="utf-8"))):
        it = Item("ocena", "Ocena", g["t"], f"https://example.org/{n}", f"{g['d']}T12:00:00+00:00", summary=g.get("s", ""))
        if g.get("o"):
            it.extra["orig_title"] = g["o"]
        out.append((it, g))
    return out


def _firms(name: str | None) -> set[tuple[str, ...]]:
    return {firm_key(p) for p in split_firms(name)}


def check(answer: dict | None, gold: dict) -> dict[str, bool]:
    """Które pola się zgadzają. Firma i typ ataku liczą się tylko przy incydentach — reszta jest ukryta."""
    a = answer or {}
    out = {"kategoria": a.get("cat") in gold["cat"]}
    if gold["cat"] == ["incydent"]:
        it = Item("ocena", "Ocena", gold["t"], "", f"{gold['d']}T12:00:00+00:00", summary=gold.get("s", ""))
        it.extra["ai"] = a
        out["widoczne"] = not ai.hidden(it, ("poradnik", "reklama", "inne"))    # ukryta sprawa to najgorszy błąd
        out["firma"] = any(_firms(a.get("firm")) == _firms(f) for f in gold["firm"])
        out["atak"] = a.get("attack") in gold["attack"]
        if "data" in gold:          # tylko wpisy, w których pada nazwa jakichś danych
            out["dane"] = sorted(a.get("data") or []) == sorted(gold["data"])
    return out


def score(rows: list[tuple[Item, dict]]) -> tuple[dict[str, tuple[int, int]], list[str]]:
    """({pole: (trafione, wszystkie)}, opis pomyłek)"""
    total: dict[str, list[int]] = {}
    wrong = []
    for it, gold in rows:
        a = it.extra.get("ai")
        res = check(a, gold)
        for k, ok in res.items():
            t = total.setdefault(k, [0, 0])
            t[0] += ok
            t[1] += 1
        if bad := [k for k, ok in res.items() if not ok]:
            got = f"{a['cat']} / {a['firm'] or '-'} / {a['attack']} / {','.join(a.get('data') or []) or '-'}" if a else "brak odpowiedzi"
            want = " / ".join("|".join(x or "-" for x in gold[k]) for k in ("cat", "firm", "attack"))
            want += " / " + (",".join(gold["data"]) or "-" if "data" in gold else "dowolne")
            wrong.append(f"{it.title[:80]}\n    źle: {', '.join(bad)}; model: {got}; wzorzec: {want}")
    return {k: (a, b) for k, (a, b) in total.items()}, wrong


def main() -> int:
    p = argparse.ArgumentParser(prog="radar.evaluate", description="Trafność AI na wpisach ocenionych ręcznie")
    p.add_argument("-c", "--config", default=str(ROOT / "config.yaml"))
    p.add_argument("--model", default="", help="model Workers AI, np. @cf/meta/llama-3.3-70b-instruct-fp8-fast")
    a = p.parse_args()
    cfg = dict((yaml.safe_load(Path(a.config).read_text(encoding="utf-8")) or {}).get("ai") or {})
    cfg["enabled"] = True
    if a.model:
        cfg["model"] = a.model
    if gemini.MODEL.match(str(cfg.get("model") or "")):
        cfg["_backup"] = gemini.Gemini.build({**(cfg.get("fallback") or {}), "enabled": True, "model": cfg["model"],
                                              "max_requests_per_run": 50})
    if ai.connect(cfg, requests.Session()) is None:
        print("Brak CF_ACCOUNT_ID / CF_AI_TOKEN (dla Gemini: GEMINI_API_KEY) albo zła nazwa modelu.")
        return 2
    rows = load()
    cfg["max_per_run"] = len(rows)
    done = ai.classify_items([it for it, _ in rows], cfg, requests.Session())
    total, wrong = score(rows)
    print(f"Model: {cfg.get('model') or ai.DEFAULT_MODEL}, wersja promptu: {ai.VERSION}")
    print(f"Ocenione: {done} z {len(rows)}")
    for k, (ok, n) in total.items():
        print(f"{k:10} {ok:3} / {n:3}  ({100 * ok / n:.0f}%)")
    print("\nPomyłki:" if wrong else "\nBez pomyłek.")
    print("\n".join(f"- {w}" for w in wrong))
    return 0 if done == len(rows) else 1


if __name__ == "__main__":
    import logging
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    sys.exit(main())

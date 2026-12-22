"""Samoczynne porównanie modeli Workers AI na wpisach ocenionych ręcznie (tests/ocena/wpisy.json).

Rusza na końcu zwykłego przebiegu, dopiero gdy nie ma już zaległych ocen i mieści się w dziennym bezpieczniku;
jeden model na przebieg. Wynik: data/ai-models.json. Każdy model sprawdzany jest raz dla danej wersji promptu
i wzorca. Modelu radaru NIE zmienia: robi to człowiek w config.yaml → ai.model.
"""
from __future__ import annotations

import hashlib
import logging
import time
from collections import Counter
from pathlib import Path

import requests

from . import ai, evaluate
from .budget import Budget, neurons, tokens
from .meta import _load, _save, safe_error
from .models import utcnow_iso

log = logging.getLogger(__name__)

MAX_TRIES = 3
MAX_SECONDS = 300      # job ma 20 minut; wolny model nie może zatrzymać publikacji strony


def estimate(model: str, rows: list, batch: int) -> float:
    todo = evaluate.parts(rows, batch)
    text = sum(len(ai.prompt.build(b, ai.Cases(before)).text) + len(ai.prompt.SYSTEM) for b, before in todo)
    extra = ai.OPTIONS.get(model, {}).get("extra_tokens", 0)
    return neurons(model, tokens(" " * text), sum(ai.prompt.max_tokens(len(b)) + extra for b, _ in todo) // 2)


def measure(model: str, cfg: dict, budget: Budget, session: requests.Session, rows: list) -> dict:
    """Jeden model na całym wzorcu. Rzuca wyjątek, gdy model nie odpowiedział na wszystko przez błąd API."""
    usage: Counter = Counter()
    stats: Counter = Counter()
    conf = {**cfg, "enabled": True, "model": model, "_budget": budget, "_backlog": True,
            "_stage": ai.COMPARE, "_usage": usage, "_backup": None, "_deadline": time.monotonic() + MAX_SECONDS}
    evaluate.measure(rows, conf, session, stats)
    todo = [it for it, _ in evaluate.asked(rows)]
    if stats["przerwane"]:
        raise RuntimeError(f"przerwane po {sum(bool(it.extra.get('ai')) for it in todo)} z {len(todo)} wpisów")
    total, wrong = evaluate.score(rows)
    return {"wynik": {k: list(v) for k, v in total.items()}, "wpisy": len(todo),
            "bez_odpowiedzi": sum(not it.extra.get("ai") for it in todo),
            "paczki": {k: stats[k] for k in ("zwrócone", "zły_kod", "zły_numer", "inne_linie", "firma_odrzucona", "zła_sprawa", "osobno", "scalone")},
            "tokeny": [usage["in"], usage["out"]], "tokeny_szacowane": bool(usage["estimated"]),
            "neurony": round(usage["neurons"]), "sekundy": round(usage["ms"] / 1000), "pomylki": wrong}


def run(cfg: dict, budget: Budget, path: Path, session: requests.Session, backlog: int) -> str | None:
    """Sprawdza najwyżej jeden model. Zwraca jego nazwę, gdy powstał wynik."""
    models = [m for m in cfg.get("compare") or [] if isinstance(m, str) and ai._MODEL.match(m) and ".." not in m]
    if not cfg.get("enabled") or not models or backlog or ai.credentials() is None or not evaluate.GOLD.exists():
        return None
    key = f"{ai.VERSION}-{hashlib.sha256(evaluate.GOLD.read_bytes()).hexdigest()[:12]}"
    data = _load(path)
    if not isinstance(data, dict) or data.get("wersja") != key:
        data = {"wersja": key, "modele": {}}
    for model in models:
        prev = data["modele"].get(model) or {}
        if "wynik" in prev or prev.get("proby", 0) >= MAX_TRIES:
            continue
        rows = evaluate.load()
        if not budget.allows(estimate(model, rows, int(cfg.get("batch", 15))), backlog=True):
            log.info("AI: porównanie modeli czeka na wolny limit neuronów")
            return None
        try:
            data["modele"][model] = {**measure(model, cfg, budget, session, rows), "kiedy": utcnow_iso()}
        except Exception as e:      # porównanie to dodatek — nie może zepsuć przebiegu
            data["modele"][model] = {"proby": prev.get("proby", 0) + 1, "blad": safe_error(e)[:200]}
            log.warning("AI: porównanie %s nieudane (%s)", model, type(e).__name__)
        _save(path, data)
        return model if "wynik" in data["modele"][model] else None
    return None

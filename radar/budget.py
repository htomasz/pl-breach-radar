"""Dzienny bezpiecznik zużycia Workers AI (data/ai-usage.json).

Cloudflare daje 10 000 neuronów dziennie za darmo (reset o 00:00 UTC). Radar zatrzymuje się wcześniej, na
ai.daily_neurons z config.yaml, a zaległości i porównanie modeli dodatkowo zostawiają ai.reserve_new neuronów
dla nowych wpisów. Zużycie liczymy z tokenów podanych w odpowiedzi; gdy ich brak, z długości tekstu (z zapasem).
Po wyczerpaniu nic się nie psuje: nowe wpisy grupują reguły, a ocena AI czeka do następnego dnia.
"""
from __future__ import annotations

import logging
import math
from datetime import datetime, timezone
from pathlib import Path

from .meta import _load, _save

log = logging.getLogger(__name__)

# neurony za milion tokenów (wejście, wyjście): developers.cloudflare.com/workers-ai/platform/pricing, 2026-12-30
PRICES: dict[str, tuple[int, int]] = {
    "@cf/meta/llama-3.3-70b-instruct-fp8-fast": (26668, 204805),
    "@cf/openai/gpt-oss-120b": (31818, 68182),
    "@cf/openai/gpt-oss-20b": (18182, 27273),
    "@cf/google/gemma-4-26b-a4b-it": (9091, 27273),
    "@cf/qwen/qwen3-30b-a3b-fp8": (4625, 30475),
    "@cf/baai/bge-m3": (1075, 0),
    "@cf/mistralai/mistral-small-3.1-24b-instruct": (31876, 50488),
}
UNKNOWN_PRICE = (130_000, 445_000)     # model spoza tabeli liczymy jak najdroższy
KEEP_DAYS = 30


class LimitReached(RuntimeError):
    pass


def tokens(text: str) -> int:
    """Z zapasem: polski tekst to zwykle ok. 3 znaków na token."""
    return math.ceil(len(text) / 2.5)


def neurons(model: str, tok_in: int, tok_out: int) -> float:
    a, b = PRICES.get(model, UNKNOWN_PRICE)
    return (tok_in * a + tok_out * b) / 1_000_000


class Budget:
    def __init__(self, path: Path | None, cfg: dict | None = None):
        cfg = cfg or {}
        self.path = Path(path) if path else None
        self.limit = max(0, int(cfg.get("daily_neurons", 8000)))
        self.reserve = max(0, int(cfg.get("reserve_new", 1500)))
        data = _load(self.path) if self.path else {}
        self.days: dict[str, float] = {k: float(v) for k, v in data.items()
                                       if isinstance(v, (int, float))} if isinstance(data, dict) else {}

    @staticmethod
    def today() -> str:
        return f"{datetime.now(timezone.utc):%Y-%m-%d}"

    @property
    def used(self) -> float:
        return self.days.get(self.today(), 0.0)

    def allows(self, cost: float, backlog: bool = False) -> bool:
        return self.used + cost <= self.limit - (self.reserve if backlog else 0)

    def add(self, cost: float) -> None:
        self.days[self.today()] = round(self.used + cost, 1)

    def save(self) -> None:
        if self.path and self.days:
            self.days = dict(sorted(self.days.items())[-KEEP_DAYS:])
            _save(self.path, self.days)
            log.info("AI: dzisiejsze zużycie %.0f z %d neuronów (bezpiecznik)", self.used, self.limit)

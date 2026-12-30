"""Pamięć podobnych spraw (config.yaml → ai.memory): do pytania o nowy wpis radar dokłada to, co już wie.

Darmowy model (MODEL) zamienia tytuł i opis na „odcisk znaczenia”: listę liczb, podobną dla tekstów o podobnym sensie. Samo
porównywanie odcisków to zwykły kod, bez AI. Pytanie dostaje dzięki temu:
- „Podobne”: sprawy z ostatnich 14 dni bliskie znaczeniem, a nie tylko słowami (Cases.similar),
- „Wcześniej”: do PAST podobnych wpisów z ręczną oceną (radar/ratings.json) i tę ocenę.

To tylko podpowiedź. Odpowiedź AI sprawdza ten sam kod co bez pamięci (radar/ai.py → resolve), wpis bez nazwy firmy dostaje
„prawdopodobnie”, a drugi model (ai.second) nie widzi „Wcześniej”, więc zły przykład sam nie ukryje prawdziwego wycieku.

Odciski leżą w data/ai-memory.json (1 KB na wpis): wpisy z ostatnich DAYS dni i ręcznie ocenione. Plik można usunąć, powstanie od
nowa. Każdy błąd (limit, sieć, zepsuty plik) znaczy: radar pyta AI tak, jak bez pamięci.

Bezpieczeństwo: do Cloudflare idą tylko publiczne tytuły i opisy newsów, te same co w pytaniu. Tekst wpisu nie wchodzi do pliku.
Tytuł w „Wcześniej” jest niezaufany: jedna linia bez znaków sterujących pytaniem, a wyglądający na polecenie jest pomijany.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import logging
import math
import time
from array import array
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Callable

import requests

from . import ai
from .budget import Budget, neurons, tokens
from .cases import ACTIVE, SAME_WAVE, clip
from .meta import _load
from .models import Item
from .prompt import suspicious

log = logging.getLogger(__name__)

MODEL = "@cf/baai/bge-m3"       # wielojęzyczny; zmiana = wszystkie odciski od nowa
DIM = 1024
DAYS = ACTIVE + SAME_WAVE       # tyle wstecz sprawa może być „bieżąca”
BATCH = 50                      # tekstów w jednym zapytaniu
MAX_SECONDS = 60                # na cały etap; reszta w następnym przebiegu
PAST = 3                        # przykładów z ręczną oceną przy wpisie
CLOSE = 0.6                     # mniej podobny przykład nie trafia do pytania (wartość wstępna, sprawdza ją pomiar)


def text(i: Item) -> str:
    return f"{i.title[:300]}. {clip(i.summary)}".strip()


def pack(vector) -> str | None:
    """Lista liczb → 1 KB tekstu: długość 1, każda liczba w jednym bajcie. None, gdy to nie jest poprawny odcisk."""
    if not isinstance(vector, list) or len(vector) != DIM or not all(type(x) in (int, float) and math.isfinite(x) for x in vector):
        return None
    top = max(map(abs, vector))
    return base64.b64encode(array("b", [round(127 * x / top) for x in vector]).tobytes()).decode() if top else None


def unpack(value: str) -> array | None:
    try:
        raw = array("b", base64.b64decode(value, validate=True))
    except (ValueError, TypeError, binascii.Error):
        return None
    return raw if len(raw) == DIM and any(raw) else None


@dataclass
class Print:
    """Odcisk jednego wpisu. mark: skrót tekstu, z którego powstał; po zmianie tekstu odcisk liczy się od nowa."""
    mark: str
    value: str
    vector: array
    size: float


def _print(mark, value) -> Print | None:
    v = unpack(value) if isinstance(mark, str) else None
    return Print(mark, value, v, math.sqrt(math.sumprod(v, v))) if v else None


def _mark(i: Item) -> str:
    return hashlib.sha256(text(i).encode()).hexdigest()[:12]


def cloudflare(session: requests.Session) -> Callable[[list[str]], list] | None:
    """f(teksty) → odciski w tej samej kolejności. None bez sekretów."""
    if not (creds := ai.credentials()):
        return None

    def ask(texts: list[str]) -> list:
        r = session.post(f"https://api.cloudflare.com/client/v4/accounts/{creds[0]}/ai/run/{MODEL}",
                         headers={"Authorization": f"Bearer {creds[1]}"}, json={"text": texts}, timeout=30, allow_redirects=False)
        if r.status_code != 200:
            raise ai.ApiError(r.status_code, ai._error_code(r))     # tylko numer, bez treści odpowiedzi
        body = r.json()
        result = body.get("result") if isinstance(body, dict) and body.get("success") else None
        data = result.get("data") if isinstance(result, dict) else None
        if not isinstance(data, list) or len(data) != len(texts):
            raise ValueError("odpowiedź bez odcisków")
        return data
    return ask


class Memory:
    def __init__(self, path: Path | None, ask: Callable[[list[str]], list], budget: Budget | None = None,
                 skip: Callable[[Item, Item], bool] = lambda i, old: False):
        """skip(wpis, przykład): czego nie pokazywać w „Wcześniej” (pomiar: ocen tej samej sprawy)."""
        self.path, self.ask, self.budget, self.skip = path, ask, budget, skip
        self.prints: dict[str, Print] = {}
        self.examples: list[Item] = []
        self.types: dict[str, str] = {}
        self.neurons = 0.0
        self._scores: dict[tuple[str, str], float] = {}
        data = _load(path) if path else {}
        rows = data.get("odciski") if isinstance(data, dict) and data.get("model") == MODEL else None
        for key, row in rows.items() if isinstance(rows, dict) else []:
            if isinstance(row, list) and len(row) == 2 and (p := _print(*row)):
                self.prints[key] = p

    @classmethod
    def build(cls, cfg: dict, path: Path, session: requests.Session) -> "Memory | None":
        """None = wyłączona albo bez sekretów Cloudflare: pytania są dokładnie takie jak bez pamięci."""
        if not cfg.get("enabled") or cfg.get("memory") is not True or not (ask := cloudflare(session)):
            return None
        return cls(path, ask, cfg.get("_budget"))

    def sync(self, items: list[Item], rated: list[Item], within: timedelta = DAYS) -> int:
        """Liczy brakujące odciski. items: newsy ze stanu, rated: ręcznie ocenione, także z archiwum. Zwraca liczbę nowych."""
        news = [i for i in items if i.kind == "news"]
        newest = max((i.published_dt for i in news), default=None)
        self.examples = [i for i in rated if i.kind == "news" and (i.extra.get("ai") or {}).get("by") == "reczna" and not suspicious(i)]
        self.types = {i.id: i.extra["ai"]["typ"] for i in self.examples}
        need = {i.id: i for i in [*sorted((i for i in news if newest - i.published_dt <= within), key=lambda i: i.published_dt, reverse=True),
                                  *self.examples]}
        self.prints = {k: p for k, p in self.prints.items() if k in need and p.mark == _mark(need[k])}
        self._scores.clear()
        todo, n, start = [i for k, i in need.items() if k not in self.prints], 0, time.monotonic()
        for k in range(0, len(todo), BATCH):
            batch = todo[k:k + BATCH]
            cost = neurons(MODEL, sum(tokens(text(i)) for i in batch), 0)
            if time.monotonic() - start > MAX_SECONDS or self.budget and not self.budget.allows(cost, backlog=True):
                break
            try:
                got = self.ask([text(i) for i in batch])
            except Exception as e:      # dodatek: bez odcisków radar pyta AI jak dotąd
                log.warning("AI: pamięć niedostępna (%s)", ai.reason(e))
                break
            self.neurons += cost
            if self.budget:
                self.budget.add(cost)
            for i, vector in zip(batch, got):
                if (value := pack(vector)) and (p := _print(_mark(i), value)):
                    self.prints[i.id] = p
                    n += 1
        log.info("AI: pamięć, odcisków %d, nowych %d, brakuje %d", len(self.prints), n, len(need) - len(self.prints))
        return n

    def save(self) -> None:
        if not self.path or not self.prints:
            return
        # jeden wpis = jedna linia w stałej kolejności, żeby commit z danymi zawierał tylko to, co doszło
        lines = [f" {json.dumps(k)}: {json.dumps([p.mark, p.value])}" for k, p in sorted(self.prints.items())]
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(f'{{"model": {json.dumps(MODEL)}, "odciski": {{\n' + ",\n".join(lines) + "\n}}\n", encoding="utf-8")

    def score(self, a: Item, b: Item) -> float | None:
        """Podobieństwo znaczenia, najwyżej 1. None = brak odcisku."""
        key = (a.id, b.id)
        if key not in self._scores:
            x, y = self.prints.get(a.id), self.prints.get(b.id)
            if not x or not y:
                return None
            self._scores[key] = math.sumprod(x.vector, y.vector) / (x.size * y.size)
        return self._scores[key]

    def rank(self, i: Item, cases: list) -> list:
        """Sprawy od najbliższej znaczeniem: liczy się najbardziej podobny artykuł. Bez spraw, których nie da się porównać."""
        best = {}
        for c in cases:
            got = [s for x in c.items if x.id != i.id and (s := self.score(i, x)) is not None]
            if got:
                best[c.key] = max(got)
        return sorted((c for c in cases if c.key in best), key=lambda c: (-best[c.key], c.key))

    def past(self, i: Item) -> list[Item]:
        """Najbardziej podobne wpisy z ręczną oceną; ten sam tytuł z dwóch źródeł tylko raz."""
        near = [(s, x) for x in self.examples if x.id != i.id and (s := self.score(i, x)) is not None and s >= CLOSE and not self.skip(i, x)]
        out: dict[str, Item] = {}
        for _, x in sorted(near, key=lambda r: (-r[0], r[1].id)):
            out.setdefault(x.title.casefold(), x)
            if len(out) == PAST:
                break
        return list(out.values())

    def verdict(self, x: Item) -> str:
        """Typ przykładu, a przy dalszym ciągu kary „kara”."""
        a = x.extra["ai"]
        return "kara" if a["typ"] == "dalej" and any(self.types.get(k) == "kara" for k in a.get("cases") or []) else a["typ"]

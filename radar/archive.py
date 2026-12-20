"""Archiwum wpisów starszych niż retencja: data/archive/RRRR-MM.json (po miesiącu publikacji).

Trafiają tu tylko wpisy, które wypadły ze strony przez retencję (nie te odrzucone filtrem
ani CISA KEV z krótszym max_age_days). Format jest celowo chudy: bez pól, których strona
archiwum nie pokazuje. Plik miesiąca to posortowana lista — git dobrze ją diffuje.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path

from .models import Item

_MONTH = re.compile(r"^\d{4}-\d{2}$")
FIELDS = ("id", "source", "source_name", "title", "url", "published", "kind")


def _slim(i: Item) -> dict:
    d = {k: getattr(i, k) for k in FIELDS}
    d["summary"] = (i.summary or "")[:300]
    extra = {k: i.extra[k] for k in ("orig_title", "domain", "group", "sector") if i.extra.get(k)}
    if extra:
        d["extra"] = extra
    return d


class Archive:
    def __init__(self, path: Path):
        self.path = Path(path)

    def months(self) -> list[str]:
        if not self.path.is_dir():
            return []
        return sorted(p.stem for p in self.path.glob("*.json") if _MONTH.match(p.stem))

    def load(self, month: str) -> list[dict]:
        if not _MONTH.match(month):
            raise ValueError(month)
        try:
            return json.loads((self.path / f"{month}.json").read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            return []

    def add(self, items: list[Item]) -> int:
        """Dopisuje wpisy (bez duplikatów po id). Zwraca liczbę nowych w archiwum."""
        by_month: dict[str, list[Item]] = {}
        for i in items:
            by_month.setdefault(i.published[:7], []).append(i)
        added = 0
        for month, its in by_month.items():
            if not _MONTH.match(month):
                continue
            rows = {d["id"]: d for d in self.load(month)}
            for i in its:
                if i.id not in rows:
                    added += 1
                rows[i.id] = _slim(i)
            self._save(month, sorted(rows.values(), key=lambda d: d["published"], reverse=True))
        return added

    def items(self, months: list[str] | None = None) -> list[Item]:
        out = []
        for m in months if months is not None else self.months():
            out += [Item.from_dict(d) for d in self.load(m)]
        return out

    def _save(self, month: str, rows: list[dict]) -> None:
        self.path.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(rows, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.path / f"{month}.json")

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .models import Item


class Store:
    """Stan w jednym pliku JSON — działa i lokalnie, i w GitHub Actions (commit pliku)."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.items: dict[str, Item] = {}
        if self.path.exists():
            for d in json.loads(self.path.read_text(encoding="utf-8")):
                it = Item.from_dict(d)
                self.items[it.id] = it

    def add(self, items: list[Item]) -> list[Item]:
        """Dodaje wpisy, zwraca tylko nowe."""
        new = []
        for it in items:
            if it.id not in self.items:
                self.items[it.id] = it
                new.append(it)
        return new

    def upsert(self, items: list[Item]) -> list[Item]:
        """Jak add, ale aktualizuje istniejące (edycja pliku zgłoszenia) z zachowaniem first_seen."""
        new = []
        for it in items:
            old = self.items.get(it.id)
            if old:
                it.first_seen = old.first_seen
            else:
                new.append(it)
            self.items[it.id] = it
        return new

    def expired(self, retention_days: int) -> list[Item]:
        """Wpisy, które prune() zaraz usunie — do archiwum."""
        cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
        return [v for v in self.items.values() if v.published_dt < cutoff]

    def prune(self, retention_days: int) -> int:
        cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
        old = [k for k, v in self.items.items() if v.published_dt < cutoff]
        for k in old:
            del self.items[k]
        return len(old)

    def retain(self, keep) -> int:
        """Usuwa wpisy, dla których keep(item) zwraca False (np. po zmianie filtra)."""
        drop = [k for k, v in self.items.items() if not keep(v)]
        for k in drop:
            del self.items[k]
        return len(drop)

    def sorted(self, limit: int | None = None) -> list[Item]:
        out = sorted(self.items.values(), key=lambda i: i.published_dt, reverse=True)
        return out[:limit] if limit else out

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = [i.to_dict() for i in self.sorted()]
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.path)

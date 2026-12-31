"""Trwałe archiwum: data/archive/RRRR-MM.json (po miesiącu publikacji), z kompletem pól.

Zasada: wpis znika ze stanu (data/items.json) dopiero wtedy, gdy jest już zapisany w pliku miesiąca.
Ta sama klasa obsługuje data/rejected/ — wpisy odrzucone po zmianie słów kluczowych; nie trafiają
na stronę, a gdy filtr znów je przepuszcza, wracają.
Na stronę (public/archive/) idzie chuda wersja: public_row().
"""
from __future__ import annotations

import json
import logging
import os
import re
import tempfile
from pathlib import Path

from .models import Item

log = logging.getLogger(__name__)

_MONTH = re.compile(r"^\d{4}-\d{2}$")
FIELDS = ("id", "source", "source_name", "title", "url", "published", "kind")


def public_row(i: Item) -> dict:
    """Pola potrzebne wyszukiwarce archive.html — bez pól roboczych."""
    d = {k: getattr(i, k) for k in FIELDS}
    reported = i.kind == "reported"      # opis zgłoszenia pisze człowiek i jest krótki (sources.load_reported): cały, z linkami
    d["summary"] = (i.summary or "")[:None if reported else 500]
    extra = {k: i.extra[k] for k in ("orig_title", "domain", "group", "sector") if i.extra.get(k)}
    if reported and i.extra.get("links"):
        extra["links"] = i.extra["links"]
    if extra:
        d["extra"] = extra
    if (cat := (i.extra.get("ai") or {}).get("cat")) in ("poradnik", "reklama", "inne"):
        d["cat"] = cat
    return d


def _merge(old: dict, new: dict) -> dict:
    """Ten sam wpis pobrany drugi raz nie kasuje tego, co już wiemy (ocena AI, tłumaczenie, dłuższy opis)."""
    out = {**old, **{k: v for k, v in new.items() if v not in ("", None)}}
    out["extra"] = {**(old.get("extra") or {}), **(new.get("extra") or {})}
    out["summary"] = max(old.get("summary") or "", new.get("summary") or "", key=len)
    out["first_seen"] = min(filter(None, (old.get("first_seen"), new.get("first_seen"))), default="")
    if out["extra"].get("orig_title"):       # świeżo pobrany oryginał EN nie zastępuje tłumaczenia
        src = new if (new.get("extra") or {}).get("orig_title") else old
        out["title"], out["summary"] = src["title"], src.get("summary") or ""
    return out


class Archive:
    def __init__(self, path: Path):
        self.path = Path(path)

    def months(self) -> list[str]:
        if not self.path.is_dir():
            return []
        return sorted(p.stem for p in self.path.glob("*.json") if _MONTH.match(p.stem))

    def _read(self, month: str) -> list[dict]:
        if not _MONTH.match(month):
            raise ValueError(month)
        try:
            rows = json.loads((self.path / f"{month}.json").read_text(encoding="utf-8"))
        except FileNotFoundError:
            return []
        if not isinstance(rows, list):
            raise ValueError(f"{month}.json: to nie lista")
        return rows

    def load(self, month: str) -> list[dict]:
        if not _MONTH.match(month):
            raise ValueError(month)
        try:
            return self._read(month)
        except ValueError:          # uszkodzony plik nie blokuje strony (add() go nie nadpisze)
            log.error("archiwum: %s/%s.json jest uszkodzony", self.path.name, month)
            return []

    def add(self, items: list[Item]) -> set[str]:
        """Dopisuje wpisy (bez duplikatów po id). Zwraca id wpisów, które na pewno są w plikach —
        tylko te wolno usunąć ze stanu. Uszkodzonego pliku nie nadpisuje."""
        by_month: dict[str, list[Item]] = {}
        for i in items:
            by_month.setdefault(i.published[:7], []).append(i)
        saved: set[str] = set()
        for month, its in by_month.items():
            try:
                before = self._read(month)
            except ValueError:
                log.error("archiwum: nie zapisuję do %s/%s.json (uszkodzony albo zła data) — %d wpisów "
                          "zostaje w items.json", self.path.name, month, len(its))
                continue
            rows = {d["id"]: d for d in before}
            for i in its:
                new = i.to_dict()
                rows[i.id] = _merge(rows[i.id], new) if i.id in rows else new
            out = sorted(rows.values(), key=lambda d: d["published"], reverse=True)
            if out != before:
                self._save(month, out)
            saved |= {i.id for i in its}
        return saved

    def drop(self, ids: set[str]) -> None:
        """Usuwa wpisy z plików — dopiero gdy są już zapisane gdzie indziej (powrót odrzuconych)."""
        for month in self.months() if ids else []:
            rows = self.load(month)
            left = [d for d in rows if d["id"] not in ids]
            if len(left) != len(rows):
                self._save(month, left)

    def mirror(self, source: str, items: list[Item], first_seen: dict[str, str]) -> None:
        """Zgłoszenia starsze niż retencja. Źródłem prawdy jest plik w reported/, więc archiwum mówi dokładnie to samo:
        poprawka w pliku zastępuje wpis (bez łączenia ze starą treścią), a usunięcie pliku go usuwa."""
        want: dict[str, dict[str, dict]] = {}
        for i in items:
            want.setdefault(i.published[:7], {})[i.id] = i.to_dict()
        for month in sorted({*self.months(), *want}):
            try:
                before = self._read(month)
            except ValueError:
                log.error("archiwum: %s/%s.json jest uszkodzony, zgłoszenia czekają w reported/", self.path.name, month)
                continue
            mine = {d["id"]: d for d in before if d["source"] == source}
            new = want.get(month, {})
            for k, d in new.items():        # stała data, żeby plik nie zmieniał się przy każdym przebiegu
                d["first_seen"] = mine.get(k, {}).get("first_seen") or first_seen.get(k) or d["published"]
            if new != mine:
                self._save(month, sorted([*(d for d in before if d["source"] != source), *new.values()],
                                         key=lambda d: d["published"], reverse=True))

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

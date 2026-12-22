"""Status źródeł (data/status.json) i statystyki dzienne (data/stats.json)."""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .models import clean_chars, parse_iso, utcnow_iso


SECRETS = ("NTFY_URL", "NTFY_TOKEN", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "WEBHOOK_URL", "DEEPL_API_KEY",
           "ANTHROPIC_API_KEY", "RANSOMWARE_LIVE_API_KEY", "CF_ACCOUNT_ID", "CF_AI_TOKEN", "GEMINI_API_KEY")


def safe_error(err: object) -> str:
    """Tekst błędu trafia na publiczną stronę i do repo (status.json). requests potrafi zacytować w nim
    nagłówek z kluczem, więc wartości sekretów wycinamy. Jedna linia: „::polecenie” nie trafi do logu Actions."""
    text = str(err)
    for name in SECRETS:
        if len(value := os.getenv(name, "").strip()) >= 4:
            text = text.replace(value, "***")
    return clean_chars(" ".join(text.split()))


def _load(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def _save(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")


QUIET_DAYS = 45


def quiet(s: dict, now: datetime | None = None) -> str:
    """Źródło odpowiada, ale milczy: opis problemu albo "". Sam brak wpisów po filtrze to nie problem."""
    feed = s.get("feed") if s.get("ok") else None
    if not isinstance(feed, dict):
        return ""
    if not feed.get("entries"):
        return "kanał jest pusty"
    try:
        days = ((now or datetime.now(timezone.utc)) - parse_iso(feed["newest"])).days
    except (KeyError, TypeError, ValueError, AttributeError):
        return ""
    return f"nic nowego od {days} dni" if days >= QUIET_DAYS else ""


class Status:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.data: dict = _load(self.path)

    def ok(self, src: dict, fetched: int, new: int, value: int | None = None,
           feed: dict | None = None) -> None:
        """feed: co przyszło PRZED filtrem ({"entries", "newest"}) — inaczej pusty kanał wygląda jak zdrowy."""
        now = utcnow_iso()
        prev = self.data.get(src["id"], {})
        self.data[src["id"]] = {
            "name": src["name"], "type": src["type"], "ok": True, "last_run": now, "last_ok": now,
            "fetched": fetched, "new": new, "error": None, "fails": 0,
            "total_new": prev.get("total_new", 0) + new,
            **({"value": value} if value is not None else {}),
            **({"feed": feed, "empty": 0 if feed["entries"] else prev.get("empty", 0) + 1} if feed else {}),
        }

    def fail(self, src: dict, err: Exception) -> None:
        prev = self.data.get(src["id"], {})
        self.data[src["id"]] = {
            **prev, "name": src["name"], "type": src["type"], "ok": False,
            "last_run": utcnow_iso(), "error": safe_error(err)[:300], "fails": prev.get("fails", 0) + 1,
        }

    def prune(self, active_ids: set[str]) -> None:
        self.data = {k: v for k, v in self.data.items() if k in active_ids}

    def save(self) -> None:
        _save(self.path, self.data)

    def table(self) -> str:
        rows = []
        for sid, s in sorted(self.data.items()):
            dot = "\033[32m●\033[0m" if s.get("ok") else "\033[31m●\033[0m"
            extra = s.get("error") or quiet(s) or f"pobrano {s.get('fetched', 0)}, nowych {s.get('new', 0)}"
            rows.append(f"{dot} {sid:<22} {s.get('last_ok') or '—':<26} {extra}")
        return "\n".join(rows) or "(brak danych — uruchom radar)"


class Stats:
    """Szeregi dzienne: {"certpl_hole": {"2026-12-18": 123456, ...}}"""

    def __init__(self, path: Path, keep_days: int = 90):
        self.path = Path(path)
        self.keep = keep_days
        self.data: dict = _load(self.path)

    def record(self, key: str, value: int) -> None:
        day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        series = self.data.setdefault(key, {})
        series[day] = value
        cutoff = (datetime.now(timezone.utc) - timedelta(days=self.keep)).strftime("%Y-%m-%d")
        self.data[key] = {d: v for d, v in sorted(series.items()) if d >= cutoff}

    def series(self, key: str) -> list[tuple[str, int]]:
        return sorted(self.data.get(key, {}).items())

    def save(self) -> None:
        _save(self.path, self.data)

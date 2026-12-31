"""Dziennik AI (data/ai-log.json): jedna linia na przebieg, np. {"data": "2026-12-22 18:23", "cloudflare": 0, "gemini": 1}.

1 = AI dało w tym przebiegu choć jeden poprawny wynik, 0 = było pytane i nie dało żadnego, null = nie było pytane
(Gemini to zapas i kontrola przed publikacją: gdy Cloudflare działa, a nie ma czego sprawdzać, radar go nie pyta). „Pytane” znaczy, że zapytanie naprawdę wyszło.
Liczą się tylko pytania o artykuły i firmy; porównanie modeli (radar/compare.py) nie trafia do dziennika.
Podsumowanie przebiegu w GitHub Actions ma tę samą tabelę, a pod nią zwinięte szczegóły: paczki, powody i tytuły.

Repo jest publiczne: w dzienniku są tylko publiczne tytuły, liczby i powody z naszej listy (radar/ai.py → reason).
Nigdy token, ID konta ani treść odpowiedzi. Tytuły są niezaufane, więc w podsumowaniu stoją w bloku kodu.
"""
from __future__ import annotations

import json
import logging
import os
import re
from datetime import datetime, timedelta
from pathlib import Path

from .meta import _load
from .models import clean_chars, parse_iso, utcnow_iso
from .weekly import PL

log = logging.getLogger(__name__)

WHO = ("Cloudflare", "Gemini")     # nazwy z request(); w pliku małymi literami
KEEP_DAYS = 7
_DATE = re.compile(r"\d{4}-\d\d-\d\d \d\d:\d\d", re.ASCII)
TITLE_LIMIT = 100
NOT_SENT = "niewysłane"
NO_KEYS = "brak sekretów CF_ACCOUNT_ID i CF_AI_TOKEN albo zła nazwa modelu"


def _line(title: str, ok: bool) -> str:
    """Zawsze jedna linia i zawsze ze znacznikiem na początku: tytuł nie zamknie bloku kodu."""
    return f"{'✓' if ok else '✗'} {clean_chars(' '.join(title.split()))[:TITLE_LIMIT]}"


class Journal:
    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path else None
        self.start = utcnow_iso()
        self.batches: list[dict] = []
        self._http, self._neurons = 0, 0.0
        self._asked: list[str] = []
        self.asked: set[str] = set()        # kogo pytano w tym przebiegu
        self.worked: set[str] = set()       # kto dał choć jeden poprawny wynik

    def request(self, who: str = "Cloudflare") -> None:
        """Tuż przed wysłaniem zapytania HTTP."""
        self._http += 1
        self._asked.append(who)
        self.asked.add(who)

    def cost(self, neurons: float) -> None:
        self._neurons += neurons

    def record(self, stage: str, titles: list[str], ok: list[bool], why: str = "") -> None:
        """Zamyka paczkę: wszystkie zapytania od poprzedniego record() dotyczyły właśnie jej."""
        http, neurons, asked = self._http, self._neurons, " → ".join(dict.fromkeys(self._asked))
        done = sum(ok)
        if done and self._asked:
            self.worked.add(self._asked[-1])     # wynik jest od ostatniego pytanego: poprzedni odmówił
        self._http, self._neurons, self._asked = 0, 0.0, []
        result = (NOT_SENT if not http else "przetworzone" if done == len(ok) else
                  "częściowo" if done else "nieprzetworzone")
        self.batches.append({"etap": stage, "ai": asked, "wynik": result, "powod": why if done < len(ok) else "",
                             "pozycje": len(ok), "przetworzone": done, "zapytania": http, "neurony": round(neurons, 1),
                             "lista": [_line(t, k) for t, k in zip(titles, ok)]})

    def run(self, waiting: int = 0) -> dict:
        sent = [b for b in self.batches if b["zapytania"]]
        n, done = sum(b["pozycje"] for b in sent), sum(b["przetworzone"] for b in sent)
        return {"przebieg": self.start, "wyslane": n, "przetworzone": done, "nieprzetworzone": n - done,
                "zapytania": sum(b["zapytania"] for b in sent), "neurony": round(sum(b["neurony"] for b in sent), 1),
                "czeka": waiting, "paczki": self.batches}

    def row(self) -> dict:
        """Jedna linia pliku: 1 = dało wynik, 0 = pytane i ani jednego wyniku, None = w tym przebiegu niepytane."""
        when = f"{parse_iso(self.start).astimezone(PL):%Y-%m-%d %H:%M}"
        return {"data": when, **{who.lower(): int(who in self.worked) if who in self.asked else None for who in WHO}}

    def save(self, waiting: int = 0) -> None:
        """waiting: ile newsów nadal czeka na ocenę po tym przebiegu."""
        run, row = self.run(waiting), self.row()
        why = "; ".join(dict.fromkeys(b["powod"] for b in self.batches if b["powod"]))
        log.info("AI: %s", ", ".join(f"{who}: {_mark(row[who.lower()])}" for who in WHO))
        log.info("AI: wysłano %d, przetworzono %d, nieprzetworzone %d, czeka %d%s", run["wyslane"], run["przetworzone"],
                 run["nieprzetworzone"], waiting, f" ({why})" if why else "")
        if not self.path:
            return
        rows = [row, *_recent(_load(self.path))]
        # jeden przebieg = jedna linia, data na początku (meta._save sortuje klucze i łamie linie)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text("[\n" + ",\n".join(json.dumps(r) for r in rows) + "\n]\n", encoding="utf-8")
        if summary := os.getenv("GITHUB_STEP_SUMMARY"):
            with open(summary, "a", encoding="utf-8") as f:
                f.write(markdown(run, rows))


def _mark(value: int | None) -> str:
    return "niepytane" if value is None else str(value)


def _recent(data) -> list[dict]:
    """Przebiegi z ostatnich KEEP_DAYS dni. Uszkodzony plik albo linia (też dawny, długi format) jest pomijana."""
    cutoff = f"{datetime.now(PL) - timedelta(days=KEEP_DAYS):%Y-%m-%d %H:%M}"
    keys = [who.lower() for who in WHO]
    return [{"data": r["data"], **{k: r.get(k) for k in keys}} for r in (data if isinstance(data, list) else [])
            if isinstance(r, dict) and isinstance(r.get("data"), str) and _DATE.fullmatch(r["data"]) and r["data"] >= cutoff
            and all(r.get(k) is None or (type(r[k]) is int and r[k] in (0, 1)) for k in keys)]


def markdown(now: dict, rows: list[dict]) -> str:
    """Podsumowanie przebiegu w Actions: tabela 0/1 z ostatnich 24 h, a pod nią zwinięte szczegóły tego przebiegu."""
    out = ["## Czy AI odpowiedziało", "", "1 = tak, 0 = nie, niepytane = radar nie wysłał mu zapytania", "",
           "| Data | " + " | ".join(WHO) + " |", "|---|" + "--:|" * len(WHO)]
    day = f"{parse_iso(now['przebieg']).astimezone(PL) - timedelta(hours=24):%Y-%m-%d %H:%M}"
    out += [f"| {r['data']} | " + " | ".join(_mark(r[who.lower()]) for who in WHO) + " |" for r in rows if r["data"] >= day]
    out += ["", "<details><summary>Szczegóły tego przebiegu</summary>", ""]
    if not now["paczki"]:
        out += ["Nic do wysłania: wszystkie wpisy mają już ocenę.", ""]
    else:
        out += [f"Wysłane: {now['wyslane']}, przetworzone: {now['przetworzone']}, nieprzetworzone: "
                f"{now['nieprzetworzone']}. Na ocenę czeka jeszcze: {now['czeka']}.", "",
                "| Etap | AI | Wynik | Pozycje | Przetworzone | Zapytania | Neurony | Powód |", "|---|---|---|--:|--:|--:|--:|---|"]
        out += [f"| {b['etap']} | {b['ai'] or '–'} | {b['wynik']} | {b['pozycje']} | {b['przetworzone']} | {b['zapytania']} "
                f"| {b['neurony']} | {b['powod'] or '–'} |" for b in now["paczki"]]
        lines = [f"[{b['etap']}: {b['wynik']}]\n" + "\n".join(b["lista"]) for b in now["paczki"]]
        out += ["", "```text", *lines, "```", ""]
    return "\n".join([*out, "</details>"]) + "\n\n"

"""Dziennik wysyłki do AI (data/ai-log.json): co poszło do modelu i czy zostało przetworzone.

Każdy przebieg to jeden wpis, a w nim paczki: etap, wynik, powód niepowodzenia, liczba zapytań HTTP, neurony i tytuły
z ✓ (przetworzone) albo ✗ (nieprzetworzone). To samo w czytelnej tabeli pokazuje podsumowanie przebiegu w GitHub
Actions. „Wysłane” znaczy, że zapytanie naprawdę wyszło (do Cloudflare albo do zapasu), a nie że radar miał taki zamiar.
Pole „ai” mówi, kogo radar pytał: „Cloudflare → Gemini” to odmowa Cloudflare i pytanie do zapasu.

Repo jest publiczne: w dzienniku są tylko publiczne tytuły, liczby i powody z naszej listy (radar/ai.py → reason).
Nigdy token, ID konta ani treść odpowiedzi. Tytuły są niezaufane, więc w podsumowaniu stoją w bloku kodu.
"""
from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .meta import _load, _save
from .models import clean_chars, parse_iso, utcnow_iso
from .weekly import PL

log = logging.getLogger(__name__)

KEEP_DAYS = 3           # plik jest zapisywany w repo co godzinę, więc ma być mały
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

    def request(self, who: str = "Cloudflare") -> None:
        """Tuż przed wysłaniem zapytania HTTP."""
        self._http += 1
        self._asked.append(who)

    def cost(self, neurons: float) -> None:
        self._neurons += neurons

    def record(self, stage: str, titles: list[str], ok: list[bool], why: str = "", list_titles: bool = True) -> None:
        """Zamyka paczkę: wszystkie zapytania od poprzedniego record() dotyczyły właśnie jej."""
        http, neurons, asked = self._http, self._neurons, " → ".join(dict.fromkeys(self._asked))
        self._http, self._neurons, self._asked = 0, 0.0, []
        done = sum(ok)
        result = (NOT_SENT if not http else "przetworzone" if done == len(ok) else
                  "częściowo" if done else "nieprzetworzone")
        self.batches.append({"etap": stage, "ai": asked, "wynik": result, "powod": why if done < len(ok) else "",
                             "pozycje": len(ok), "przetworzone": done, "zapytania": http, "neurony": round(neurons, 1),
                             **({"lista": [_line(t, k) for t, k in zip(titles, ok)]} if list_titles else {})})

    def run(self, waiting: int = 0) -> dict:
        sent = [b for b in self.batches if b["zapytania"]]
        n, done = sum(b["pozycje"] for b in sent), sum(b["przetworzone"] for b in sent)
        return {"przebieg": self.start, "wyslane": n, "przetworzone": done, "nieprzetworzone": n - done,
                "zapytania": sum(b["zapytania"] for b in sent), "neurony": round(sum(b["neurony"] for b in sent), 1),
                "czeka": waiting, "paczki": self.batches}

    def save(self, waiting: int = 0) -> None:
        """waiting: ile newsów nadal czeka na ocenę po tym przebiegu."""
        run = self.run(waiting)
        why = "; ".join(dict.fromkeys(b["powod"] for b in self.batches if b["powod"]))
        log.info("AI: wysłano %d, przetworzono %d, nieprzetworzone %d, czeka %d%s", run["wyslane"], run["przetworzone"],
                 run["nieprzetworzone"], waiting, f" ({why})" if why else "")
        if not self.path:
            return
        runs = [run, *_recent(_load(self.path))]
        _save(self.path, {"przebiegi": runs})
        if summary := os.getenv("GITHUB_STEP_SUMMARY"):
            with open(summary, "a", encoding="utf-8") as f:
                f.write(markdown(runs))


def _recent(data) -> list[dict]:
    """Przebiegi z ostatnich KEEP_DAYS dni; uszkodzony plik albo wpis nie zatrzymuje radaru."""
    runs = data.get("przebiegi") if isinstance(data, dict) else None
    cutoff = datetime.now(timezone.utc) - timedelta(days=KEEP_DAYS)
    out = []
    for r in runs if isinstance(runs, list) else []:
        try:
            if parse_iso(r["przebieg"]) >= cutoff and all(type(r[k]) is int for k in _COUNTS):
                out.append(r)
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
    return out


_COUNTS = ("wyslane", "przetworzone", "nieprzetworzone", "czeka")


def _reasons(run: dict) -> str:
    found = [b.get("powod") for b in run.get("paczki") or [] if isinstance(b, dict)]
    return "; ".join(dict.fromkeys(str(p).replace("|", "/") for p in found if p)) or "–"


def markdown(runs: list[dict]) -> str:
    """Podsumowanie przebiegu w Actions: ten przebieg z tytułami i ostatnie 24 h w tabeli."""
    now = runs[0]
    out = ["## Wysyłka do AI", ""]
    if not now["paczki"]:
        out += ["Nic do wysłania: wszystkie wpisy mają już ocenę.", ""]
    else:
        out += [f"**Wysłane: {now['wyslane']}, przetworzone: {now['przetworzone']}, nieprzetworzone: "
                f"{now['nieprzetworzone']}.** Na ocenę czeka jeszcze: {now['czeka']}.", "",
                "| Etap | AI | Wynik | Pozycje | Przetworzone | Zapytania | Neurony | Powód |", "|---|---|---|--:|--:|--:|--:|---|"]
        out += [f"| {b['etap']} | {b['ai'] or '–'} | {b['wynik']} | {b['pozycje']} | {b['przetworzone']} | {b['zapytania']} "
                f"| {b['neurony']} | {b['powod'] or '–'} |" for b in now["paczki"]]
        lines = [f"[{b['etap']}: {b['wynik']}]\n" + "\n".join(b["lista"]) for b in now["paczki"] if b.get("lista")]
        out += ["", "<details><summary>Tytuły (✓ przetworzone, ✗ nieprzetworzone)</summary>", "",
                "```text", *lines, "```", "", "</details>", ""]
    day = parse_iso(now["przebieg"]) - timedelta(hours=24)
    out += ["### Ostatnie 24 godziny", "", "| Przebieg (czas polski) | Wysłane | Przetworzone | Nieprzetworzone | Czeka | Powód |",
            "|---|--:|--:|--:|--:|---|"]
    out += [f"| {parse_iso(r['przebieg']).astimezone(PL):%d.%m %H:%M} | " + " | ".join(str(r[k]) for k in _COUNTS)
            + f" | {_reasons(r)} |" for r in runs if parse_iso(r["przebieg"]) >= day]
    return "\n".join(out) + "\n\n"

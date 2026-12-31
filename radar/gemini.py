"""Zapas dla Cloudflare Workers AI: Google Gemini (sekret GEMINI_API_KEY, darmowy plan).

Radar pyta Gemini, gdy Cloudflare nie odpowie (radar/ai.py → connect), i przy kontroli przed publikacją (radar/judge.py).
Bez klucza nic się nie zmienia.
Zasady, format i walidacja odpowiedzi są te same co dla Cloudflare, więc Gemini nie może zrobić nic więcej.

Bezpieczeństwo:
- stały adres Google; klucz tylko w nagłówku (nigdy w adresie, bo adresy trafiają do logów), bez przekierowań,
- z odpowiedzi z błędem bierzemy tylko kod HTTP i znany identyfikator powodu, nigdy tekst,
- bezpiecznik: najwyżej ai.fallback.max_requests_per_run zapytań na przebieg, z odstępem między nimi.
"""
from __future__ import annotations

import json
import logging
import os
import re
import time

import requests

from .journal import Journal

log = logging.getLogger(__name__)

NAME = "Gemini"
DEFAULT_MODEL = "gemini-3.5-flash-lite"
MODEL = re.compile(r"^gemini-[a-z0-9][a-z0-9.\-]{0,60}$")
_KEY = re.compile(r"^[A-Za-z0-9_.\-]{20,200}$")
THINKING_TOKENS = 1000      # tokeny rozumowania liczą się do limitu odpowiedzi
TIMEOUT = 60


class GeminiError(RuntimeError):
    """Nasz opis błędu. final: do końca przebiegu nie ma sensu pytać ponownie."""
    def __init__(self, text: str, status: int = 0, final: bool = True):
        super().__init__(f"{NAME}: {text}")
        self.status, self.final = status, final


def _http_error(r) -> GeminiError:
    status = r.status_code
    try:
        bad_key = any(isinstance(d, dict) and d.get("reason") == "API_KEY_INVALID" for d in r.json()["error"]["details"])
    except (ValueError, KeyError, TypeError):
        bad_key = False
    if bad_key or status in (401, 403):
        return GeminiError(f"klucz odrzucony (HTTP {status})", 401)
    if status == 429:
        return GeminiError("limit darmowego planu wyczerpany (HTTP 429)", status)
    # 400 na jedno zapytanie (np. schemat) nie przekreśla następnych
    return GeminiError(f"HTTP {status}", status, final=status != 400)


def _read(body) -> str:
    """Tekst odpowiedzi bez części z rozumowaniem. Pusta (np. filtr treści) to błąd, a nie wina wpisów."""
    try:
        parts = body["candidates"][0]["content"]["parts"]
        text = "".join(p["text"] for p in parts if isinstance(p.get("text"), str) and not p.get("thought"))
    except (KeyError, IndexError, TypeError, AttributeError):
        text = ""
    if not text:
        raise GeminiError("pusta odpowiedź", final=False)
    return text


class Gemini:
    """Jeden obiekt na przebieg: liczy zapytania i pamięta, że któraś usługa już odmówiła."""
    def __init__(self, key: str, model: str = DEFAULT_MODEL, limit: int = 15, per_minute: int = 8):
        self.key, self.model, self.left = key, model, max(0, limit)
        self.gap = 60 / max(1, per_minute)
        self.last: float | None = None
        self.refused: GeminiError | None = None     # Gemini nie działa do końca przebiegu
        self.primary: Exception | None = None       # błąd Cloudflare z tego przebiegu (radar/ai.py → connect)

    @classmethod
    def build(cls, cfg: dict | None) -> "Gemini | None":
        """cfg: config.yaml → ai.fallback. None = brak klucza, wyłączone albo złe ustawienia."""
        cfg = cfg or {}
        key = os.getenv("GEMINI_API_KEY", "").strip()
        if not key or not cfg.get("enabled", True):
            return None
        model = cfg.get("model") or DEFAULT_MODEL
        if not _KEY.match(key) or not isinstance(model, str) or not MODEL.match(model):
            log.warning("AI: GEMINI_API_KEY albo ai.fallback.model ma zły format, działam bez zapasu")
            return None
        return cls(key, model, int(cfg.get("max_requests_per_run", 15)), int(cfg.get("per_minute", 8)))

    def ask(self, session: requests.Session, journal: Journal, system: str, rows: list[dict] | str,
            json_schema: dict | None, max_tokens: int) -> str:
        if self.refused:
            raise self.refused
        if self.left <= 0:
            raise GeminiError("limit zapytań na przebieg (ai.fallback)")
        if self.last is not None and (wait := self.last + self.gap - time.monotonic()) > 0:
            time.sleep(wait)
        self.left -= 1
        self.last = time.monotonic()
        journal.request(NAME)
        try:
            return self._post(session, system, rows, json_schema, max_tokens)
        except GeminiError as e:
            if e.final:
                self.refused = e
            raise

    def _post(self, session, system, rows, json_schema, max_tokens) -> str:
        # bez temperature: modele Gemini 3 ją ignorują, a następne mają odrzucać
        conf: dict = {"maxOutputTokens": max_tokens + THINKING_TOKENS}
        if json_schema:
            conf["responseFormat"] = {"text": {"mimeType": "APPLICATION_JSON", "schema": json_schema}}
        # radar/prompt.py ma osobny układ dla Gemini (znaczniki XML, dane przed zadaniem)
        text = getattr(rows, "gemini", rows) if isinstance(rows, str) else json.dumps(rows, ensure_ascii=False)
        body = {"systemInstruction": {"parts": [{"text": getattr(system, "gemini", system)}]},
                "contents": [{"role": "user", "parts": [{"text": text}]}],
                "generationConfig": conf}
        try:
            r = session.post(f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent",
                             headers={"x-goog-api-key": self.key}, json=body, timeout=TIMEOUT, allow_redirects=False)
            if r.status_code != 200:
                raise _http_error(r)
            return _read(r.json())
        except requests.ConnectionError:
            raise GeminiError("brak połączenia") from None
        except requests.Timeout:
            raise GeminiError("brak odpowiedzi na czas") from None
        except (requests.RequestException, ValueError):
            raise GeminiError("nieczytelna odpowiedź", final=False) from None

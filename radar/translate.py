"""Tłumaczenie tytułów (tylko nagłówków, opis zostaje w oryginale) wpisów ze źródeł obcojęzycznych (lang: en albo auto = różne języki, w config.yaml).

Backend wybierany zmiennymi środowiskowymi (pierwszy dostępny):
  DEEPL_API_KEY      DeepL API (klucz z końcówką :fx = darmowy plan Free)
  ANTHROPIC_API_KEY  Anthropic Messages API (model: TRANSLATE_MODEL, domyślnie claude-haiku-5-5)
Bez kluczy: nieoficjalny, darmowy endpoint Google Translate (translate.googleapis.com,
client=gtx) — działa bez rejestracji, ale Google może go ograniczyć. TRANSLATE_BACKEND=none wyłącza. Każdy wpis tłumaczony jest raz — wynik trafia do stanu.
Oryginał trzymany jest w item.extra["orig_title"].
"""
from __future__ import annotations

import json
import logging
import os
import time

import requests

from .meta import safe_error
from .models import Item
from .sources import clean_text

log = logging.getLogger(__name__)
MAX_PER_RUN = 60


def needs_translation(i: Item, langs: dict[str, str]) -> bool:
    lang = langs.get(i.source, "pl")
    return lang != "pl" and not i.extra.get("translated")


def _deepl(texts: list[str], src_lang: str, key: str, session: requests.Session) -> list[str]:
    host = "api-free.deepl.com" if key.endswith(":fx") else "api.deepl.com"
    r = session.post(f"https://{host}/v2/translate",
                     headers={"Authorization": f"DeepL-Auth-Key {key}"},
                     json={"text": texts, "target_lang": "PL",
                           **({"source_lang": src_lang.upper()} if src_lang != "auto" else {})},
                     timeout=60)
    r.raise_for_status()
    return [t["text"] for t in r.json()["translations"]]


def _anthropic(texts: list[str], src_lang: str, key: str, session: requests.Session) -> list[str]:
    prompt = (
        "Przetłumacz na język polski każdy element tablicy JSON. Zachowaj nazwy własne, "
        "nazwy firm i produktów oraz liczby bez zmian. Styl: krótki nagłówek prasowy. "
        "Zwróć WYŁĄCZNIE tablicę JSON z tłumaczeniami w tej samej kolejności i tej samej długości.\n\n"
        + json.dumps(texts, ensure_ascii=False)
    )
    r = session.post("https://api.anthropic.com/v1/messages",
                     headers={"x-api-key": key, "anthropic-version": "2023-06-01",
                              "content-type": "application/json"},
                     json={"model": os.getenv("TRANSLATE_MODEL", "claude-haiku-5-5"),
                           "max_tokens": 8000,
                           "messages": [{"role": "user", "content": prompt}]},
                     timeout=120)
    r.raise_for_status()
    text = "".join(b.get("text", "") for b in r.json()["content"])
    out = json.loads(text[text.index("["): text.rindex("]") + 1])
    if len(out) != len(texts):
        raise ValueError(f"zła liczba tłumaczeń: {len(out)} != {len(texts)}")
    return [str(x) for x in out]


def _google(texts: list[str], src_lang: str, session: requests.Session) -> list[str]:
    out = []
    for t in texts:
        r = session.get("https://translate.googleapis.com/translate_a/single",
                        params={"client": "gtx", "sl": src_lang, "tl": "pl", "dt": "t", "q": t},
                        timeout=30)
        r.raise_for_status()
        out.append("".join(seg[0] for seg in r.json()[0] if seg and seg[0]))
        time.sleep(0.3)  # grzecznie — to nieoficjalny endpoint
    return out


def backend():
    forced = os.getenv("TRANSLATE_BACKEND", "").lower()
    if forced == "none":
        return None, None
    if forced == "google":
        return "google", _google
    if key := os.getenv("DEEPL_API_KEY"):
        return "deepl", lambda t, l, s: _deepl(t, l, key, s)
    if key := os.getenv("ANTHROPIC_API_KEY"):
        return "anthropic", lambda t, l, s: _anthropic(t, l, key, s)
    return "google", _google


def translate_items(items: list[Item], langs: dict[str, str], session: requests.Session) -> int:
    # źródło przestało być obcojęzyczne (np. HIBP: nazwy serwisów) → przywróć oryginał
    for i in items:
        if langs.get(i.source, "pl") == "pl" and i.extra.get("translated") and i.extra.get("orig_title"):
            i.title = i.extra.pop("orig_title")
            i.extra.pop("translated", None)
    name, fn = backend()
    todo = [i for i in items if needs_translation(i, langs)][:MAX_PER_RUN]
    if not todo:
        return 0
    if not fn:
        log.info("tłumaczenie wyłączone (TRANSLATE_BACKEND=none), %d wpisów czeka", len(todo))
        return 0
    done = 0
    by_lang: dict[str, list[Item]] = {}
    for i in todo:
        by_lang.setdefault(langs[i.source], []).append(i)
    for lang, group in by_lang.items():
        # „Ofiara: tytuł” (ransomware.live): nazwa ofiary zostaje, jak jest; tłumaczymy tylko tytuł
        heads = [f"{v}: " if (v := i.extra.get("victim")) and i.title.startswith(f"{v}: ") else "" for i in group]
        texts = [i.title[len(h):] for i, h in zip(group, heads)]
        try:
            out = fn(texts, lang, session)
        except Exception as e:  # tłumaczenie to dodatek — błąd nie blokuje zbierania
            log.warning("tłumaczenie (%s) nieudane: %s", name, safe_error(e))
            continue
        for i, head, t in zip(group, heads, out):
            old = i.title
            # wynik tłumacza (też LLM) traktujemy jak tekst z internetu: bez tagów, z limitem długości
            new = clean_text(str(t), 300)
            i.title = clean_text(head + new, 300) if new else old
            i.extra["translated"] = name
            if i.title != old:                       # lang: auto — tytuł mógł już być po polsku
                i.extra["orig_title"] = old
            done += 1
    log.info("przetłumaczono %d wpisów (%s)", done, name)
    return done

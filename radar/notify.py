"""Opcjonalne powiadomienia o nowych wpisach. Włączane zmiennymi środowiskowymi:

NTFY_URL            np. https://ntfy.sh/moj-temat  (opcjonalnie NTFY_TOKEN)
TELEGRAM_BOT_TOKEN  + TELEGRAM_CHAT_ID
WEBHOOK_URL         POST JSON {"items": [...]}, np. webhook Home Assistanta
"""
from __future__ import annotations

import logging
import os

import requests

from .models import Item

log = logging.getLogger(__name__)
MAX_PER_RUN = 20


def _fmt(i: Item) -> str:
    tag = "🔴 " if i.kind == "ransomware" else ""
    return f"{tag}[{i.source_name}] {i.title}\n{i.url}"


def notify(items: list[Item], session: requests.Session) -> None:
    if not items:
        return
    items = items[:MAX_PER_RUN]

    if url := os.getenv("NTFY_URL"):
        headers = {"Title": "PL Breach Radar"}
        if tok := os.getenv("NTFY_TOKEN"):
            headers["Authorization"] = f"Bearer {tok}"
        for i in items:
            _safe(session.post, url, data=_fmt(i).encode(), headers={**headers, "Click": i.url})

    tg_token, tg_chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if tg_token and tg_chat:
        api = f"https://api.telegram.org/bot{tg_token}/sendMessage"
        for i in items:
            _safe(session.post, api, json={"chat_id": tg_chat, "text": _fmt(i),
                                           "disable_web_page_preview": True})

    if url := os.getenv("WEBHOOK_URL"):
        _safe(session.post, url, json={"items": [i.to_dict() for i in items]})


def _safe(fn, *a, **kw) -> None:
    try:
        fn(*a, timeout=15, **kw).raise_for_status()
    except requests.RequestException as e:
        code = getattr(getattr(e, "response", None), "status_code", None)
        log.warning("powiadomienie nieudane: %s%s", type(e).__name__, f" (HTTP {code})" if code else "")

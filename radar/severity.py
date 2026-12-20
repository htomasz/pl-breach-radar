"""Prosta, przewidywalna ocena wagi wpisu (1–5). Reguły w config.yaml → severity."""
from __future__ import annotations

from .models import Item

DEFAULT = {
    # podmioty, których incydent ma szerokie skutki (energetyka, państwo, zdrowie, finanse)
    "critical_entities": [
        "orlen", "tauron", "pge", "energa", "enea", "pgnig", "gaz-system", "pse",
        "pkp", "polregio", "lot", "zus", "nfz", "krus", "gov.pl", "ministerstw", "urząd",
        "szpital", "pko", "pekao", "bank", "mobywatel", "epuap", "wojsk", "policj",
    ],
    # dane, których wyciek realnie boli
    "sensitive_data": [
        "pesel", "dowod", "dowodów", "paszport", "medyczn", "zdrowot", "cvv", "kart płatnicz",
        "numery kart", "hasł", "id card", "passport", "medical",
    ],
    # sygnały, że to coś więcej niż „incydent” (atak z szyfrowaniem/wymuszeniem)
    "escalation": ["ransomware", "okup", "wymusz", "zaszyfrow", "paraliż", "ransom", "extortion"],
}


def _has(text: str, words: list[str]) -> bool:
    return any(w in text for w in words)


def item_severity(i: Item, cfg: dict | None = None) -> int:
    if isinstance(i.extra.get("severity_override"), int):
        return max(1, min(5, i.extra["severity_override"]))
    cfg = {**DEFAULT, **(cfg or {})}
    text = f"{i.extra.get('orig_title', '')} {i.title} {i.summary}".lower()
    score = 1
    if i.kind == "ransomware":
        score += 2
    if i.kind == "kev":
        score += 1 + (1 if i.extra.get("ransomware_use") else 0)
    if _has(text, cfg["sensitive_data"]):
        score += 1
    if _has(text, cfg["critical_entities"]):
        score += 1
    if i.kind in ("news", "reported") and _has(text, cfg["escalation"]):
        score += 1
    if (i.extra.get("pwn_count") or 0) >= 1_000_000:
        score += 1
    return min(score, 5)


def group_severity(members: list[Item], cfg: dict | None = None) -> int:
    base = max(item_severity(i, cfg) for i in members)
    if len({i.source for i in members}) >= 3:   # temat podjęło wiele redakcji
        base += 1
    return min(base, 5)

"""Sektory (bank, energetyka, zdrowie…): z firmy (config / AI, radar/firms.py), a gdy firma
jest nieznana — po słowach kluczowych.

Liczone przy każdym renderze, nie zapisywane w stanie — zmiana listy w config.yaml
(klucz `sectors`) działa od razu także na stare wpisy. Dopasowanie to początek słowa,
bez wielkości liter („szpital” łapie „szpitala”, ale „pge” nie łapie „upgrade”);
„słowo=” to całe słowo („blik=” nie łapie „blisko”).
Szukamy w tytule, oryginalnym tytule (EN), domenie i polu `sector` z ransomware.live;
początek opisu tylko wtedy, gdy tam nic nie ma. Wpis może należeć do kilku sektorów (Orlen + bank w jednym tekście).
"""
from __future__ import annotations

import re

from typing import TYPE_CHECKING

from .models import Item

if TYPE_CHECKING:
    from .firms import Firms

# id → (nazwa, słowa). Kolejność = kolejność na stronie.
DEFAULT: dict[str, tuple[str, list[str]]] = {
    "finanse": ("finanse", [
        "bank", "pko", "pekao", "mbank", "santander", "millennium", "alior", "crédit agricole",
        "credit agricole", "ubezpiecz", "autopay", "przelewy24", "blik=", "kredyt",
        "pożyczk", "giełd", "knf", "kryptowalut", "fintech", "vienna life", "financial",
        "insurance", "finance",
    ]),
    "energetyka": ("energetyka", [
        "orlen", "tauron", "pge", "energa", "enea", "pgnig", "gaz-system", "pse=", "energet",
        "elektrowni", "elektrociepłowni", "rafineri", "paliw", "ciepłowni", "wodociąg",
        "energy", "oil", "utility", "utilities",
    ]),
    "zdrowie": ("zdrowie", [
        "szpital", "klinik", "alab", "diagnosty", "laborator", "przychodni", "nfz", "medyczn",
        "medycyn", "pacjent", "lekar", "zdrowot", "aptek", "health", "hospital=", "hospitals=", "medical",
        "pharma",
    ]),
    "administracja": ("administracja", [
        "gov.pl", "rządow", "mrit", "urząd", "urzęd", "ministerstw", "ministr", "resort", "gmin", "starostw",
        "samorząd", "powiat", "zus", "krus", "epuap", "mobywatel", "policj", "wojsk",
        "prokurat", "sąd", "government", "municipal", "public sector",
    ]),
    "handel": ("handel", [
        "sklep", "e-commerce", "ecommerce", "allegro", "temu", "shein", "zalando", "douglas",
        "decathlon", "jysk", "pepper", "booking", "empik", "thermomix", "zamówie", "retail",
        "shop", "store",
    ]),
    "telekom": ("telekomunikacja", [
        "orange", "t-mobile", "telekom", "operator komórk", "operatora komórk", "polsat box",
        "netia", "vectra", "telecom", "telco",
    ]),
    "edukacja": ("edukacja", [
        "uczelni", "uniwersytet", "politechni", "szkoł", "edukac", "student", "librus",
        "vulcan", "university", "school", "education",
    ]),
    "transport": ("transport", [
        "pkp", "polregio", "kolejow", "kolei", "koleje=", "lotnisk", "ryanair", "wizz", "linie lotnicze", "lot polish",
        "inpost", "dpd", "poczta polska", "kurier", "logisty", "airline", "airport",
        "transport", "logistics",
    ]),
    "it": ("IT i hosting", [
        "comarch", "cyberfolks", "hosting", "home.pl", "ovh", "oprogramowani", "software",
        "saas", "chmur", "cloud", "dostawc it",
    ]),
    "produkcja": ("produkcja", [
        "fabryk", "browar", "manufactur",
    ]),
    "media": ("media i rozrywka", [
        "telewizj", "wydawnictw", "klub piłkarsk", "entertainment", "gaming",
    ]),
    "uslugi": ("usługi", [
        "kancelari", "hotel", "restaurac", "hospitality", "professional services", "business services",
        "consulting",
    ]),
}


def _compile(cfg: dict | None) -> list[tuple[str, str, re.Pattern]]:
    table = {k: (v[0], list(v[1])) for k, v in DEFAULT.items()}
    for sid, spec in (cfg or {}).items():   # config.yaml: sectors: {zdrowie: {name:…, keywords:[…]}}
        if spec is False or spec is None:
            table.pop(sid, None)
            continue
        name = spec.get("name") or table.get(sid, (sid, []))[0]
        kws = spec.get("keywords")
        if kws is None:
            kws = table.get(sid, ("", []))[1]
        table[sid] = (name, kws + list(spec.get("extra", [])))
    out = []
    for sid, (name, kws) in table.items():
        words = sorted({k.lower() for k in kws if k}, key=len, reverse=True)
        # „słowo=” = całe słowo (blik= nie łapie „blisko”), reszta = początek słowa
        alts = [re.escape(w[:-1]) + r"(?![\w])" if w.endswith("=") else re.escape(w) for w in words]
        if alts:
            out.append((sid, name, re.compile(r"(?<![\w])(?:" + "|".join(alts) + ")")))
    return out


def sector_names(cfg: dict | None = None) -> dict[str, str]:
    return {sid: name for sid, name, _ in _compile(cfg)}


def assign_sectors(items: list[Item], cfg: dict | None = None, firms: Firms | None = None,
                   groups: dict[str, str] | None = None) -> dict[str, list[str]]:
    """{item.id: [sektor, …]} — tylko wpisy z co najmniej jednym sektorem (bez CISA KEV)."""
    table = _compile(cfg)
    names, groups = {sid for sid, _, _ in table}, groups or {}
    out: dict[str, list[str]] = {}
    for i in items:
        if i.kind == "kev":
            continue
        known = firms.of_item(i, groups.get(i.id)) if firms else None
        if known is not None and (not known or names & set(known)):
            if hits := [s for s in known if s in names]:
                out[i.id] = hits
            continue
        head = " ".join([i.title, i.extra.get("orig_title") or "",
                         i.extra.get("domain") or "", i.extra.get("sector") or ""]).lower()
        hits = [sid for sid, _, rx in table if rx.search(head)]
        if not hits:   # opis tylko gdy tytuł milczy — inaczej „płatności kartą” robi z Orlenu bank
            body = (i.summary or "")[:300].lower()
            hits = [sid for sid, _, rx in table if rx.search(body)]
        if hits:
            out[i.id] = hits
    return out

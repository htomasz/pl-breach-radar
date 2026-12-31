"""Czy sprawa może dotyczyć ludzi w Polsce: "pl" albo "swiat" (zagranica).

Strona główna pokazuje wszystko, a po kliknięciu „tylko Polska” samo "pl"; w danych, RSS i archiwum jest wszystko.
W razie wątpliwości "pl": zbędny wpis przeszkadza mniej niż przegapiona sprawa. Kolejność:
  1. wpis sam mówi o Polsce (Polacy, PESEL, UODO, domena .pl) → pl
  2. zasięg firmy: config.yaml → firm_region, potem odpowiedź AI z data/firms.json (radar/firms.py)
  3. nieznana firma, a tytuł wymienia inny kraj albo stan USA („w Szwajcarii”, „hiszpański operator”, „w Wyoming”) → swiat
  4. nic nie wiadomo → pl
Wątek jest "pl", gdy choć jeden jego wpis jest "pl".
"""
from __future__ import annotations

import re

from .ai import _clip
from .models import Item
from .traits import STATES

PL, WORLD = "pl", "swiat"

_POLAND = re.compile(
    r"\bpolsk|\bpolak|\bpolac|\bpolek\b|\bpolki\b|\bpoland\b|\bpolish\b|\bwarsz?aw|\bpesel|\buodo\b|\bknf\b|\bksef\b|\bnfz\b|\bzus\b"
    r"|\bcert\.?(\s|-)?p(l|olska)\b|\bmobywatel|[a-z0-9-]\.pl\b", re.I)
# bez Rosji, Białorusi, Chin, Iranu i Korei Północnej: w tytułach to zwykle sprawca, a nie miejsce
_ABROAD = re.compile(
    r"\b(szwajcar|niemieck|niemcz|francj|francus|parysk|paryż|hiszpa|włosk|włosz|brytyjsk|wielk\w+ brytani|londyn|holender"
    r"|holandi|niderland|belgi|czesk|czechach\b|czechy\b|słowac|słowen|austri|australi|kanad|amerykań|usa\b"
    r"|stan(y|ach|ów) zjednoczon|izrael|indiach\b|indie\b|indyjsk|banglade|japoń|japoni|kore\w+ południow|południowokoreań"
    r"|portugal|szwedz|szwecj|norwe|danii\b|duńsk|fińsk|finlandi|irlandi|irlandz|ukrain|litw|litew|łotw|łotew|estoni|estoń"
    r"|rumuni|rumuń|bułgar|węgier|węgrz|grecj|greck|turcj|tureck|brazyl|argenty|meksyk|singapur|tajwan|tajland|wietnam"
    r"|indonez|filipin|malezj)", re.I)
# „Stan wyjątkowy w Wyoming”: sama nazwa stanu USA też wskazuje kraj. Bez nazw, które są też imieniem, miastem albo innym krajem (traits.STATES).
# Końcówka -a odpada, bo się odmienia: „w Luizjanie”, „Arizony”.
_US_STATE = re.compile(r"\b(?:" + "|".join(sorted(s[:-1] + r"\w{1,3}" if s.endswith("a") else s for s in STATES)) + r")\b")


def region_of(i: Item, firms=None, group: str | None = None) -> str:
    if i.kind != "news":                # ransomware.live jest pytane tylko o Polskę, a zgłoszenie mówi samo (pole region)
        return WORLD if i.kind == "reported" and i.extra.get("region") == WORLD else PL
    title = " ".join([i.title, str(i.extra.get("orig_title") or "")])
    if _POLAND.search(" ".join([title, _clip(i.summary), str(i.extra.get("domain") or "")])):
        return PL
    known = firms.region((i.extra.get("ai") or {}).get("firm") or group) if firms else None
    return known or (WORLD if _ABROAD.search(title) or _US_STATE.search(title) else PL)


def assign_regions(items: list[Item], groups: dict[str, str] | None = None, firms=None) -> dict[str, str]:
    """{id: region}; wszystkie wpisy wątku mają ten sam."""
    groups = groups or {}
    out = {i.id: region_of(i, firms, groups.get(i.id)) for i in items}
    local = {groups[i.id] for i in items if i.id in groups and out[i.id] == PL}
    return {k: PL if groups.get(k) in local else v for k, v in out.items()}

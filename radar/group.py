"""Grupowanie wpisów o tym samym podmiocie (np. Orlen) po nazwach własnych w tytułach.

Heurystyka:
- kandydat = słowo pisane WIELKIMI literami albo z wielkiej litery gdzieś w środku tytułu
  (pierwsze słowo zdania jest z wielkiej zawsze, więc samo się nie liczy),
- odmiana: obcinamy typowe końcówki (Orlenu/Orlenie → orlen),
- grupa powstaje, gdy podmiot występuje w >= min_items wpisach,
- wpis trafia do największej pasującej grupy (Orlen wygrywa z „Gawkowski”),
- przetłumaczone wpisy (EN → PL) liczą też oryginalny tytuł, a wpis bez nazwy w tytule
  („Polscy giganci energetyczni…”) dołącza do istniejącej grupy, jeśli jej nazwa jest
  w oryginalnym tytule albo na początku opisu („Orlen and Tauron have been hit…”).
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict

from .models import Item

_WORD = re.compile(r"[A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż0-9][\w\-]*", re.UNICODE)
_SUFFIXES = ("owi", "ach", "ami", "iem", "ie", "em", "om", "u", "a", "y")

DEFAULT_STOP = {
    "polska", "polski", "polsce", "polskiego", "polskich", "polaków", "europie", "europa",
    "poland", "polish", "europe", "european",
    "usa", "ue", "ai", "it", "cert", "csirt", "media", "rząd", "rządu", "państwa",
    "kolejny", "kolejna", "nowy", "nowa", "jak", "czy", "dlaczego", "uwaga",
    "pesel", "rodo", "uodo", "abw", "cbzc", "vpn", "sms", "linkedin",
}


def stem(word: str) -> str:
    w = word.lower()
    for s in _SUFFIXES:
        if w.endswith(s) and len(w) - len(s) >= 4:
            return w[: -len(s)]
    return w


def _tokens(title: str) -> list[tuple[str, bool]]:
    """(słowo, czy_kandydat_na_nazwę_własną)"""
    out = []
    for idx, m in enumerate(_WORD.finditer(title)):
        w = m.group(0)
        if len(w) < 3 or w.isdigit():
            continue
        prev = title[: m.start()].rstrip()
        sentence_start = idx == 0 or prev.endswith((".", ":", "?", "!", "„", "\"", "–", "-", "/"))
        is_upper = w.isupper() and len(w) >= 3
        is_proper = w[0].isupper() and not sentence_start
        out.append((w, is_upper or is_proper))
    return out


def assign_groups(items: list[Item], cfg: dict | None = None) -> dict[str, str]:
    """Zwraca {item.id: nazwa_grupy} tylko dla wpisów, które trafiły do grupy."""
    cfg = cfg or {}
    if not cfg.get("enabled", True):
        return {}
    min_items = cfg.get("min_items", 2)
    stop = DEFAULT_STOP | {s.lower() for s in cfg.get("stopwords", [])}
    stop |= {stem(k) for k in cfg.get("_keywords", [])}  # „Cyberatak”, „Wyciek” to nie podmioty
    aliases = {stem(k): v for k, v in (cfg.get("aliases") or {}).items()}

    news = [i for i in items if i.kind == "news"]
    proper: set[str] = set()
    per_item: dict[str, dict[str, int]] = {}   # stem -> pozycja pierwszego wystąpienia
    surface: dict[str, Counter] = defaultdict(Counter)

    for it in news:
        stems: dict[str, int] = {}
        # oryginał EN ma Title Case („Polish Energy Giants…”), więc jego słowa nie tworzą
        # nazw własnych — liczą się tylko te, które są nazwą własną w polskich tytułach
        orig = [(w, False) for w, _ in _tokens(it.extra.get("orig_title") or "")]
        for pos, (w, cand) in enumerate(_tokens(it.title) + orig):
            s = stem(w)
            if s in stop or w.lower() in stop:
                continue
            if cand:
                proper.add(s)
            stems.setdefault(s, pos)
            surface[s][w] += 1
        per_item[it.id] = stems

    counts = Counter(s for st in per_item.values() for s in st if s in proper)
    valid = {s for s, c in counts.items() if c >= min_items}

    result, label_of = {}, {}
    for it in news:
        cands = [s for s in per_item[it.id] if s in valid]
        if not cands:
            continue
        # największa grupa; przy remisie nazwa wcześniej w tytule (Comarch BI Point → Comarch)
        best = max(cands, key=lambda s: (counts[s], -per_item[it.id][s]))
        label_of[best] = aliases.get(best) or _label(best, surface[best])
        result[it.id] = label_of[best]
    # grupa mogła stracić wpisy na rzecz większej — jednoelementowych nie pokazujemy
    sizes = Counter(result.values())
    result = {k: v for k, v in result.items() if sizes[v] >= min_items}
    # wpisy bez grupy: druga szansa z opisu, ale tylko do grup, które już istnieją
    alive = {s: lbl for s, lbl in label_of.items() if sizes[lbl] >= min_items}
    for it in news:
        if it.id in result:
            continue
        cands = _summary_cands(it, set(alive), stop)
        if cands:
            result[it.id] = alive[cands[0]]   # pierwsza wymieniona nazwa (Orlen and Tauron → Orlen)
    return result


def _summary_cands(it: Item, valid: set[str], stop: set[str]) -> list[str]:
    """Nazwy istniejących grup w pierwszych zdaniach opisu (tylko nazwy własne, max 300 znaków).
    Nie tworzy nowych grup — tylko dołącza do tych, które powstały z tytułów."""
    text = (it.summary or "")[:300]
    if text.startswith("Article URL:"):
        return []
    out = []
    for w, _ in _tokens(text):
        s = stem(w)
        if w[0].isupper() and s in valid and s not in stop and w.lower() not in stop and s not in out:
            out.append(s)
    return out


def _label(s: str, forms: Counter) -> str:
    # najkrótsza forma ≈ mianownik (Orlen, nie Orlenie); ORLEN → Orlen
    w = min(forms, key=lambda f: (len(f), -forms[f]))
    return w if not w.isupper() or len(w) <= 4 else w.capitalize()

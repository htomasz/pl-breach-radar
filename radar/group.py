"""Grupowanie wpisów o tym samym podmiocie (np. Orlen) po nazwach własnych w tytułach.

Heurystyka:
- kandydat = słowo pisane WIELKIMI literami albo z wielkiej litery gdzieś w środku tytułu
  (pierwsze słowo zdania jest z wielkiej zawsze, więc samo się nie liczy),
- nazwa domeny w tytule (faktura.pl, dane.biznes.gov.pl) też jest kandydatem — liczy się
  jej główna część (faktura, biznes), a reszta domeny (dane, gov) jest pomijana,
- słowo, które w tytułach częściej występuje małą literą niż wielką, jest zwykłym słowem
  („dane”), a nie nazwą — nawet jeśli raz trafiło się wielką literą w środku zdania,
- do grupy liczy się tylko wystąpienie wielką literą (albo w domenie): „wyciekły dane”
  nie dołącza do grupy „Dane”, a „fałszywe faktury” do grupy „Faktura.pl”,
- odmiana: obcinamy typowe końcówki (Orlenu/Orlenie → orlen),
- grupa powstaje, gdy podmiot występuje w >= min_items wpisach,
- wpis trafia do największej pasującej grupy (Orlen wygrywa z „Gawkowski”),
- etykieta: mianownik (Thermomixa → Thermomix), domena (biznes.gov.pl), a gdy po nazwie
  prawie zawsze stoi to samo drugie słowo — dwa słowa (Trend Micro, Wizz Air),
- przetłumaczone wpisy (EN → PL) liczą też oryginalny tytuł, a wpis bez nazwy w tytule
  („Polscy giganci energetyczni…”) dołącza do istniejącej grupy, jeśli jej nazwa jest
  w oryginalnym tytule albo na początku opisu („Orlen and Tauron have been hit…”).
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict

from .models import Item

_WORD = re.compile(r"[A-Za-zÀ-ÖØ-öø-žĄĆĘŁŃÓŚŹŻąćęłńóśźż0-9][\w\-]*", re.UNICODE)
_DOMAIN = re.compile(r"(?<![\w.@/-])((?:[\w-]+\.)+(?:pl|com|eu|net|org|io|info|biz|co\.uk|de|uk|fr|es|it|cz))\b",
                     re.UNICODE)
_SLD = {"gov", "com", "org", "net", "edu", "co", "waw", "info"}   # gov.pl, com.pl → bierzemy etykietę wyżej
_SUFFIXES = ("owi", "ach", "ami", "iem", "ie", "em", "om", "u", "a", "y")

DEFAULT_STOP = {
    "polska", "polski", "polsce", "polskiego", "polskich", "polaków", "europie", "europa",
    "poland", "polish", "europe", "european",
    "usa", "ue", "ai", "it", "cert", "csirt", "media", "rząd", "rządu", "państwa",
    "kolejny", "kolejna", "nowy", "nowa", "jak", "czy", "dlaczego", "uwaga",
    "pesel", "rodo", "uodo", "abw", "cbzc", "vpn", "sms", "linkedin",
    "www",
}


def stem(word: str) -> str:
    w = word.lower()
    for s in _SUFFIXES:
        if w.endswith(s) and len(w) - len(s) >= 4:
            return w[: -len(s)]
    return w


def _domains(title: str) -> list[tuple[int, int, int, int, str]]:
    """[(start, end, name_start, name_end, domena)] — name = główna część domeny."""
    out = []
    for m in _DOMAIN.finditer(title):
        dom = m.group(1)
        labels = dom.split(".")
        # ostatnia etykieta to TLD; pomijamy gov/com/… (dane.biznes.gov.pl → biznes)
        idx = len(labels) - 2
        while idx > 0 and labels[idx].lower() in _SLD:
            idx -= 1
        if dom.lower().endswith(".co.uk"):
            idx = max(0, len(labels) - 3)
        ns = m.start(1) + sum(len(x) + 1 for x in labels[:idx])
        main = labels[idx]
        out.append((m.start(1), m.end(1), ns, ns + len(main), ".".join(labels[idx:])))
    return out


def _tokens(title: str) -> list[tuple[str, bool, bool, str | None]]:
    """(słowo, czy_kandydat_na_nazwę_własną, czy_pisane_wielką, domena_lub_None)"""
    doms = _domains(title)
    out = []
    for idx, m in enumerate(_WORD.finditer(title)):
        w = m.group(0)
        dom = next((d for d in doms if d[0] <= m.start() < d[1]), None)
        if dom:
            if m.start() != dom[2]:
                continue            # „dane” w dane.biznes.gov.pl, „gov”, „pl” — to nie nazwy
            w = title[dom[2]:dom[3]]
            out.append((w, True, True, dom[4]))
            continue
        if len(w) < 3 or w.isdigit():
            continue
        prev = title[: m.start()].rstrip()
        sentence_start = idx == 0 or prev.endswith((".", ":", "?", "!", "„", "\"", "–", "-", "/"))
        is_upper = w.isupper() and len(w) >= 3
        cap = w[0].isupper()
        is_proper = cap and not sentence_start
        out.append((w, is_upper or is_proper, cap, None))
    return out


def _stopped(w: str, s: str, stop: set[str]) -> bool:
    low = w.lower()
    return s in stop or low in stop or low.split("-")[0] in stop   # PESEL-e, PESEL-em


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
    proper_hits: Counter = Counter()      # stem -> ile razy jako nazwa własna (środek zdania / domena)
    lower_hits: Counter = Counter()       # stem -> ile razy małą literą (zwykłe słowo)
    per_item: dict[str, dict[str, int]] = {}   # stem -> pozycja pierwszego wystąpienia (tylko wielką)
    surface: dict[str, Counter] = defaultdict(Counter)
    domains: dict[str, Counter] = defaultdict(Counter)
    title_of = {it.id: it.title for it in news}

    for it in news:
        stems: dict[str, int] = {}
        toks = _tokens(it.title)
        # oryginał EN ma Title Case („Polish Energy Giants…”), więc jego słowa nie tworzą
        # nazw własnych — liczą się tylko te, które są nazwą własną w polskich tytułach
        orig = [(w, False, cap, d) for w, _, cap, d in _tokens(it.extra.get("orig_title") or "")]
        for pos, (w, cand, cap, dom) in enumerate(toks + orig):
            s = stem(w)
            if _stopped(w, s, stop):
                continue
            in_pl = pos < len(toks)
            if in_pl:
                if cand:
                    proper_hits[s] += 1
                elif not cap:
                    lower_hits[s] += 1
            if not cap:
                continue            # „wyciekły dane”, „fałszywe faktury” nie dołączają do grup
            stems.setdefault(s, pos)
            if dom:
                domains[s][dom] += 1
            else:
                surface[s][w] += 1
        per_item[it.id] = stems

    # nazwa własna: choć raz w środku zdania wielką literą i nie częściej małą niż wielką
    proper = {s for s, c in proper_hits.items() if lower_hits[s] <= c}
    counts = Counter(s for st in per_item.values() for s in st if s in proper)
    valid = {s for s, c in counts.items() if c >= min_items}

    best_of: dict[str, str] = {}
    for it in news:
        cands = [s for s in per_item[it.id] if s in valid]
        if not cands:
            continue
        # największa grupa; przy remisie nazwa wcześniej w tytule (Comarch BI Point → Comarch)
        best = max(cands, key=lambda s: (counts[s], -per_item[it.id][s]))
        best_of[it.id] = best
    sizes = Counter(best_of.values())
    # grupa mogła stracić wpisy na rzecz większej — jednoelementowych nie pokazujemy
    best_of = {k: s for k, s in best_of.items() if sizes[s] >= min_items}
    label_of = {}
    for s in set(best_of.values()):
        titles = [title_of[k] for k, b in best_of.items() if b == s]
        label_of[s] = aliases.get(s) or _label(s, surface[s], domains[s], titles, stop)
    result = {k: label_of[s] for k, s in best_of.items()}
    # wpisy bez grupy: druga szansa z opisu, ale tylko do grup, które już istnieją
    for it in news:
        if it.id in result:
            continue
        cands = _summary_cands(it, set(label_of), stop)
        if cands:
            result[it.id] = label_of[cands[0]]   # pierwsza wymieniona nazwa (Orlen and Tauron → Orlen)
    return result


def _summary_cands(it: Item, valid: set[str], stop: set[str]) -> list[str]:
    """Nazwy istniejących grup w pierwszych zdaniach opisu (tylko nazwy własne, max 300 znaków).
    Nie tworzy nowych grup — tylko dołącza do tych, które powstały z tytułów."""
    text = (it.summary or "")[:300]
    # Hacker News („Article URL: …”) i Google News („via Strefa Biznesu”) nie mają opisu,
    # tylko nazwę serwisu — „Biznesu” nie może dołączać wpisu do grupy biznes.gov.pl
    if text.startswith("Article URL:") or re.match(r"\s*via\s", text):
        return []
    out = []
    for w, _, cap, _d in _tokens(text):
        s = stem(w)
        if cap and s in valid and not _stopped(w, s, stop) and s not in out:
            out.append(s)
    return out


_NEXT = re.compile(r"\s+([^\W\d_][\w\-]*)", re.UNICODE)


def _second_word(s: str, titles: list[str], stop: set[str]) -> str | None:
    """Drugie słowo nazwy (Trend Micro, Wizz Air), jeśli stoi tuż po nazwie (bez kropki czy
    przecinka między nimi) w >= 2/3 wpisów grupy."""
    nxt: Counter = Counter()
    for title in titles:
        for m in _WORD.finditer(title):
            w = m.group(0)
            if not w[0].isupper() or stem(w) != s:
                continue
            n = _NEXT.match(title, m.end())
            if n:
                w2 = n.group(1)
                upper2 = w2.isupper() and len(w2) >= 2
                if (upper2 or (w2[0].isupper() and len(w2) >= 3)) and stem(w2) != s \
                        and not _stopped(w2, stem(w2), stop):
                    nxt[w2] += 1
            break
    if not nxt:
        return None
    w2, c = nxt.most_common(1)[0]
    return w2 if c >= 2 and c * 3 >= len(titles) * 2 else None


def _label(s: str, forms: Counter, doms: Counter, titles: list[str], stop: set[str]) -> str:
    # nazwa pisana zwykle jako domena (Faktura.pl, biznes.gov.pl) → domena
    if doms and sum(doms.values()) >= sum(forms.values()):
        return max(doms, key=lambda d: (doms[d], d[0].isupper()))
    if not forms:
        return s.capitalize()
    # mianownik: forma równa rdzeniowi (Orlen, TAURON), inaczej przycięta do rdzenia
    # (Thermomixa → Thermomix, Orlenie → Orlen); ORLEN → Orlen
    exact = Counter({f: c for f, c in forms.items() if f.lower() == s})
    if exact:
        w = max(exact, key=lambda f: (exact[f], f[1:].islower()))
    else:
        w = forms.most_common(1)[0][0]
        if not w.isupper():          # skrótowce (OMEGA, TAURONA) zostają w całości
            w = w[: len(s)]
    if w.isupper() and len(w) > 4:
        w = w.capitalize()
    w2 = _second_word(s, titles, stop)
    return f"{w} {w2}" if w2 else w

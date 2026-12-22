"""Powtórki tego samego artykułu: raz prosto z serwisu, raz przez Google News, albo dwa razy z Google News
(serwis poprawił tytuł i adres). Na stronie, w licznikach, RSS i powiadomieniach zostaje jeden wpis.

Niczego nie kasuje: w data/ i w archiwum są wszystkie wpisy, łączenie dzieje się dopiero przy wyświetlaniu.
Różne redakcje nigdy się nie łączą, bo to osobne źródła. W razie wątpliwości zostają oba wpisy: powtórka
przeszkadza mniej niż ukryta sprawa.
"""
from __future__ import annotations

import re
from dataclasses import replace
from datetime import timedelta
from difflib import SequenceMatcher
from urllib.parse import urlsplit

from .group import firm_key, fold, same_word, split_firms
from .models import Item

WINDOW = timedelta(days=3)          # ten sam tytuł w tej samej redakcji
SAME_TIME = timedelta(minutes=10)   # tytuł krótki i ogólny albo zmieniony o słowo: tylko ta sama godzina publikacji
MIN_WORDS = 5                       # krótszy tytuł („Wyciek danych”) redakcja może powtórzyć przy innej sprawie
_WORD = re.compile(r"\w+")
_VIA = re.compile(r"^via\s+(.+)$")
_TLD = re.compile(r"(\.(com|net|org|info))?\.(pl|com|eu|net|org|info)$")
# słowa, których brak lub zamiana nie zmienia sensu; „nie”, „bez”, „po” i „przed” zmieniają
_FILLER = {"a", "i", "o", "u", "w", "we", "z", "ze", "na", "do", "od", "dla", "oraz", "the", "of", "in"}


def _from_google(i: Item) -> bool:
    return urlsplit(i.url).hostname == "news.google.com"


def _outlet(i: Item) -> str:
    """Redakcja: CyberDefence24 i „via CyberDefence24.pl” to jedna. Opis „via …” liczy się tylko przy linku
    z Google News, bo w zwykłym kanale mógłby go wpisać każdy."""
    name = i.source_name
    if _from_google(i):
        m = _VIA.match(i.summary.strip())
        if not m:
            return ""
        name = m.group(1)
    return re.sub(r"\W", "", _TLD.sub("", fold(name).strip()))


def _firms(i: Item) -> set[tuple[str, ...]]:
    return {k for n in split_firms((i.extra.get("ai") or {}).get("firm")) if (k := firm_key(n))}


def _names(title: str) -> set[str]:
    """Nazwy i liczby: słowa z cyfrą albo wielką literą, poza pierwszym słowem zdania."""
    return {fold(m.group()) for m in _WORD.finditer(title)
            if re.search(r"\d", m.group()) or (m.group()[0].isupper() and not re.search(r"(^|[.!?:]\s)\W*$", title[:m.start()]))}


def _same_article(a: Item, b: Item) -> bool:
    """Oba wpisy są z tej samej redakcji."""
    gap = abs(a.published_dt - b.published_dt)
    if gap > WINDOW:
        return False
    wa, wb = (_WORD.findall(fold(i.title)) for i in (a, b))
    if wa == wb:
        return bool(wa) and (len(wa) >= MIN_WORDS or gap <= SAME_TIME)
    fa, fb = _firms(a), _firms(b)
    if gap > SAME_TIME or fa != fb:
        return False
    wa, wb = ([w for w in ws if w not in _FILLER] for ws in (wa, wb))
    same, only_a, only_b = 0, [], []
    for op, a1, a2, b1, b2 in SequenceMatcher(None, wa, wb, autojunk=False).get_opcodes():
        if op == "equal":
            same += a2 - a1
        elif a2 - a1 == b2 - b1 and all(w.isalpha() and v.isalpha() and same_word(w, v)
                                        for w, v in zip(wa[a1:a2], wb[b1:b2])):
            same += a2 - a1         # odmiana: wyciek → wycieku
        else:
            only_a += wa[a1:a2]
            only_b += wb[b1:b2]
    if same < MIN_WORDS - 1 or len(only_a) > 1 or len(only_b) > 1:
        return False
    if any(re.search(r"\d", w) or w in {"nie", "bez", "po", "przed"} for w in only_a + only_b):
        return False
    if only_a and only_b:           # zamienione słowo (Duży → Ogromny), ale nie nazwa: PKO → PKP to inna sprawa
        return bool(fa) and not (only_a[0] in _names(a.title) or only_b[0] in _names(b.title))
    return True


def _rank(i: Item) -> tuple:
    """Wersja do pokazania: prosto z serwisu, z rozpoznaną firmą, najwcześniej zauważona."""
    return _from_google(i), not _firms(i), i.first_seen, i.id


def clusters(items: list[Item]) -> list[list[Item]]:
    """Wpisy o tym samym artykule, pierwszy w grupie to ten do pokazania. Każdy jest podobny do pierwszego
    (bez łańcuszków A≈B≈C, w których A i C byłyby już o czym innym)."""
    by_outlet: dict[str, list[list[Item]]] = {}
    out = []
    for i in sorted(items, key=_rank):
        name = _outlet(i) if i.kind == "news" else ""
        mine = by_outlet.setdefault(name, []) if name else []
        hit = next((c for c in mine if _same_article(c[0], i)), None)
        if hit:
            hit.append(i)
        else:
            c = [i]
            mine.append(c)
            out.append(c)
    return out


def unique(items: list[Item]) -> list[Item]:
    """Po jednym wpisie na artykuł, w tej samej kolejności. Wpis zachowuje najwcześniejsze first_seen powtórek,
    żeby wersja z serwisu, która doszła po Google News, nie świeciła się jako nowa. Wejścia nie zmienia."""
    keep = {}
    for c in clusters(items):
        seen = min(i.first_seen for i in c)
        keep[c[0].id] = c[0] if c[0].first_seen == seen else replace(c[0], first_seen=seen)
    return [keep[i.id] for i in items if i.id in keep]


def fresh(new: list[Item], known: list[Item]) -> list[Item]:
    """Do powiadomień: nowe wpisy bez powtórek artykułu, który radar już miał (known: cały stan, razem z nowymi)."""
    ids = {i.id for i in new}
    ok = {c[0].id for c in clusters(known) if all(i.id in ids for i in c)}
    return [i for i in new if i.id in ok]

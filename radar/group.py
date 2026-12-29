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
- wpisy, dla których AI (radar/ai.py) podało firmę, grupuje się po tej firmie, w oknie czasowym
  (window_days, domyślnie 7 dni przerwy) — reguły powyżej działają dla reszty i gdy AI nie działa,
- wpisy, o których wiadomo, której sprawy dotyczą (extra["ai"]["cases"], radar/cases.py), grupuje się po tej sprawie:
  druga wpadka tej samej firmy to osobny wątek, a wpis bez nazwy firmy może należeć do wątku z nazwą,
- przetłumaczone wpisy (EN → PL) liczą też oryginalny tytuł, a wpis bez nazwy w tytule
  („Polscy giganci energetyczni…”) dołącza do istniejącej grupy, jeśli jej nazwa jest
  w oryginalnym tytule albo na początku opisu („Orlen and Tauron have been hit…”).
"""
from __future__ import annotations

import os
import re
import unicodedata
from collections import Counter, defaultdict
from datetime import timedelta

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


def _rule_groups(items: list[Item], cfg: dict) -> dict[str, str]:
    """Grupowanie regułami (nazwy własne w tytułach) — fallback dla wpisów bez firmy od AI."""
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


# ───────────────────────────── grupowanie po firmie od AI ─────────────────────────────

def fold(s: str) -> str:
    """Bez wielkości liter, znaków diakrytycznych i podkreśleń: Nestlé → nestle, Ikeą → ikea, cyber_Folks → cyberfolks."""
    s = unicodedata.normalize("NFKD", s.casefold().replace("ł", "l").replace("_", ""))
    return "".join(c for c in s if not unicodedata.combining(c))


_KEY_DROP = {"sa", "s", "a", "sp", "z", "o", "oo", "spolka", "akcyjna", "group", "grupa", "inc", "ltd",
             "plc", "ag", "gmbh", "se", "llc", "corp", "corporation", "company", "co",
             "pl", "com", "eu", "net", "org", "io", "gov", "www"}
# słowa, które same nie są nazwą firmy (w postaci z firm_key: bez ogonków i końcówek)
GENERIC = {stem(fold(w)) for w in (
    "bank", "urząd", "ministerstwo", "resort", "szpital", "klinika", "gmina", "miasto", "uniwersytet",
    "sąd", "policja", "państwo", "rząd", "firma", "sklep", "portal", "serwis", "producent", "ubezpieczyciel",
    "polskie", "polska", "narodowy", "krajowy")}


# końcówki odmiany po fold(); para (końcówka w nazwie, końcówka w tekście)
_ENDINGS = {"", "a", "e", "i", "o", "u", "y", "ie", "ia", "ii", "iu", "em", "om", "iem", "owi", "ow", "ach", "ami", "ym",
            "ymi", "im", "imi", "ych", "ich", "ej", "iej", "ego", "iego", "emu", "iemu", "ze", "s", "es"}
_SWAPS = {("ka", "ce"), ("ga", "dze"), ("ta", "cie"), ("da", "dzie"), ("ra", "rze"), ("la", "li"), ("sta", "scie"),
          ("t", "cie"), ("d", "dzie"), ("r", "rze"), ("ek", "ku"), ("ek", "kiem"), ("ec", "ca"), ("ec", "cu"), ("ec", "cem")}
# słowa z nazw urzędów, w których odmiana zmienia środek (urząd → urzędzie, miasto → mieście), po fold()
_ODD = {**{f"urzed{e}": "urzad" for e in ("u", "owi", "em", "zie", "y", "ow", "om", "ami", "ach")},
        "miescie": "miasto", "powiecie": "powiat", "sadzie": "sad"}


def same_word(name: str, word: str) -> bool:
    """Czy słowo z tekstu to słowo nazwy w innej odmianie (oba po fold): kraków/krakowa, żabka/żabce,
    thermomix/thermomiksa. Całe słowa: „lot” to nie „piloci” ani „lotnisko”."""
    name, word = _ODD.get(name, name), _ODD.get(word, word)
    if name == word:
        return True
    name, word = (re.sub(r"ks(?=[a-z]{0,3}$)", "x", w) for w in (name, word))
    if len(name) <= 3:                       # skrótowce i krótkie nazwy: tylko LOT-u/LOTu, Wizz Aira
        return word in {name + e for e in ("", "u", "a", "em", "owi", "ie")}
    if any(name.endswith(x) and word.endswith(y) and name[:-len(x)] == word[:-len(y)] for x, y in _SWAPS):
        return True
    n = len(os.path.commonprefix([name, word]))
    return any(name[k:] in _ENDINGS and word[k:] in _ENDINGS for k in range(max(3, len(name) - 2), n + 1))


# organy, miejsca i sprawcy, które AI podaje czasem jako „firmę”, choć to nie one straciły dane
NOT_VICTIMS = ("UODO", "UOKiK", "CERT Polska", "CBZC", "NASK", "Prokuratura", "FBI", "FSB", "Europol", "BreachForums",
               "Have I Been Pwned", "CISA", "INCIBE", "ENISA", "ANSSI", "NCSC", "CNIL", "AEPD", "Interpol", "Gwardia Narodowa")


def not_victim(name: str) -> bool:
    return firm_key(name) in {firm_key(n) for n in NOT_VICTIMS}


def firm_key(name: str) -> tuple[str, ...]:
    """Tauron S.A. / Grupa TAURON / Tauronu → ("tauron",); biznes.gov.pl → ("biznes",)."""
    words = [w for w in re.findall(r"\w+", fold(name)) if w not in _KEY_DROP]
    return tuple(stem(_ODD.get(w, w)) for w in words)


_SPLIT = re.compile(r"\s*[,;]\s*|\s+/\s+")


def split_firms(name: str | None) -> list[str]:
    """„Orlen, Tauron” → [Orlen, Tauron]; „Foo, Inc.” → [Foo]."""
    return [p for p in _SPLIT.split(name or "") if firm_key(p)]


_HOST = re.compile(r"^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,}$")


def report_names(i: Item) -> list[str]:
    """Nazwy ze zgłoszenia (reported/*.yaml): adres serwisu z pola domain, potem to, co stoi w tytule przed dwukropkiem."""
    host = re.sub(r"^www\.", "", str(i.extra.get("domain") or "").strip().lower())
    m = re.match(r"\s*([^:]{2,60}):\s", i.title)
    return [n for n in (host if _HOST.match(host) and len(host) <= 60 else "", m[1].strip() if m else "") if firm_key(n)]


def _in_title(name: str, title: str) -> bool:
    """Czy pełna nazwa stoi w tytule, słowo po słowie i w dowolnej odmianie: „w Urzędzie Miasta Krakowa”."""
    if "." in name:
        return name.lower() in {title[a:b].lower() for a, b, *_ in _domains(title)}
    want, words = re.findall(r"\w+", fold(name)), re.findall(r"\w+", title)
    if len(want) == 1 and stem(want[0]) in GENERIC:
        return False
    runs = (words[k:k + len(want)] for k in range(len(words) - len(want) + 1))
    return any(any(w[0].isupper() for w in run) and all(same_word(n, fold(w)) for n, w in zip(want, run)) for run in runs)


def headline(items: list[Item], name: str) -> Item:
    """Wpis, którego tytuł najlepiej przedstawia sprawę: najnowszy tylko o tej firmie i z jej nazwą w tytule.
    Tekst o kilku firmach naraz („Cyberataki na dwie spółki”) dopiero, gdy nie ma innego."""
    own = [i for i in items if len(split_firms((i.extra.get("ai") or {}).get("firm"))) <= 1]
    words = [w for w in re.findall(r"\w+", fold(re.sub(r" \(\d\d\.\d\d\)$", "", name))) if w not in _KEY_DROP]
    for i in own:
        title = re.findall(r"\w+", fold(i.title))
        if (i.extra.get("ai") or {}).get("cat") != "inne" and words and all(any(same_word(w, t) for t in title) for w in words):
            return i
    return (own or items)[0]


REPORTED = timedelta(days=3)       # tyle może dzielić zgłoszenie i początek sprawy, żeby mówiły o tym samym


class Groups(dict):
    """{id wpisu: główny wątek}. also: {id: pozostałe wątki} dla wpisu o kilku firmach (Orlen i Tauron)."""

    def __init__(self, *a, also: dict[str, list[str]] | None = None):
        super().__init__(*a)
        self.also = also or {}

    def only(self, items: list[Item]) -> "Groups":
        """Te same wątki, ale tylko dla podanych wpisów (po schowaniu powtórek)."""
        ids = {i.id for i in items}
        return Groups({k: v for k, v in self.items() if k in ids},
                      also={k: v for k, v in self.also.items() if k in ids})


def threads_of(i: Item, groups: dict[str, str]) -> list[str]:
    """Wszystkie wątki wpisu, główny pierwszy."""
    g = groups.get(i.id)
    return [g, *getattr(groups, "also", {}).get(i.id, [])] if g else []


def members_of(items: list[Item], groups: dict[str, str]) -> dict[str, list[Item]]:
    """{wątek: jego wpisy} w kolejności items; wpis o kilku firmach jest w każdym ze swoich wątków."""
    out: dict[str, list[Item]] = {}
    for i in items:
        for g in threads_of(i, groups):
            out.setdefault(g, []).append(i)
    return out


def canon_keys(keys: set[tuple[str, ...]]) -> dict[tuple[str, ...], tuple[str, ...]]:
    """Jedna firma = jeden klucz: TAURON Sprzedaż → Tauron (krótszy klucz będący początkiem dłuższego),
    ale nie „Bank X” → „Bank”; krótkie nazwy na -a w odmianie: Ikei → Ikea."""
    out = {}
    for k in sorted(keys, key=lambda k: (len(k), k)):
        nom = (k[0][:-1] + "a",) if len(k) == 1 and len(k[0]) >= 4 and k[0][-1] in "iyeo" else None
        if nom in keys:
            out[k] = nom
            continue
        base = next((b for b in out.values() if len(b) < len(k) and k[:len(b)] == b
                     and len(b[0]) >= 4 and b[0] not in GENERIC), None)
        out[k] = base or k
    return out


def best_form(forms: Counter, key: tuple[str, ...]) -> str:
    """Najlepszy zapis nazwy: mianownik („Douglas”, nie „Douglasa”), potem najczęstszy."""
    folded = {fold(f) for f in forms}

    def inflected(f: str) -> bool:
        return any(fold(f) == g + s for g in folded for s in _SUFFIXES)
    return max(forms, key=lambda f: (firm_key(f) == key, not inflected(f), forms[f], -len(f), f))


def split_by_gap(items: list[Item], window: timedelta) -> list[list[Item]]:
    items = sorted(items, key=lambda i: i.published_dt)
    out: list[list[Item]] = []
    for i in items:
        if out and i.published_dt - out[-1][-1].published_dt <= window:
            out[-1].append(i)
        else:
            out.append([i])
    return out


def assign_groups(items: list[Item], cfg: dict | None = None, single: bool = False) -> dict[str, str]:
    """Zwraca Groups {item.id: nazwa_grupy} tylko dla wpisów, które trafiły do grupy.
    single: także sprawa z jednym wpisem, jeśli znamy firmę (na stronie nazwa firmy jest wtedy nagłówkiem)."""
    cfg = cfg or {}
    if not cfg.get("enabled", True):
        return Groups()
    min_items = cfg.get("min_items", 2)
    window = timedelta(days=cfg.get("window_days", 7))
    aliases = {stem(fold(k)): v for k, v in (cfg.get("aliases") or {}).items()}

    from .cases import Cases            # tutaj, bo cases.py korzysta z tego modułu
    known = [i for i in items if i.kind == "news" and (i.extra.get("ai") or {}).get("cases")]
    cased = {i.id for i in known}
    registry = sorted(Cases(known).all.values(), key=lambda c: (c.last, c.key), reverse=True)

    news = [i for i in items if i.kind == "news" and i.id not in cased]
    firm = {i.id: names for i in news if (names := split_firms((i.extra.get("ai") or {}).get("firm")))}
    canon = canon_keys({firm_key(n) for names in [*firm.values(), *(split_firms(c.firm) for c in registry)] for n in names})
    by_key: dict[tuple, list[Item]] = defaultdict(list)
    forms: dict[tuple, Counter] = defaultdict(Counter)
    keys: dict[str, list[tuple]] = {}             # firmy wpisu, w kolejności z artykułu
    for i in news:
        if i.id not in firm:
            continue
        keys[i.id] = list(dict.fromkeys(canon[firm_key(n)] for n in firm[i.id]))
        for n in firm[i.id]:
            forms[canon[firm_key(n)]][n] += 1
        for key in keys[i.id]:
            by_key[key].append(i)

    # Klaster bez ani jednego wpisu tylko o tej firmie powtarzałby cudzy wątek („Deichmann, JYSK, Douglas”).
    # Zostaje tylko wtedy, gdy jego wpis nie ma innego, a wtedy przy firmie wymienionej jako pierwsza.
    split = {key: split_by_gap(its, window) for key, its in by_key.items()}
    solid = {(i.id, key) for key, cls_ in split.items() for cl in cls_ if any(len(keys[x.id]) == 1 for x in cl) for i in cl}

    def keeps(i: Item, key: tuple) -> bool:
        mine = [k for k in keys[i.id] if (i.id, k) in solid]
        return key in mine if mine else key == keys[i.id][0]

    def near(i: Item, cl: list[Item]) -> bool:
        return cl[0].published_dt - window <= i.published_dt <= cl[-1].published_dt + window

    # klastry: ta sama firma, kolejne wpisy nie dalej niż `window` od poprzedniego
    clusters = []    # (klucz, etykieta, członkowie)
    used_labels: set[str] = set()

    def named(name: str, start) -> str:
        """Etykieta wątku; druga sprawa tej samej firmy dostaje datę początku."""
        key = firm_key(name)
        label = (aliases.get(key[0]) if len(key) == 1 else None) or name
        if label.isupper() and len(label) > 4 and " " not in label:
            label = label.capitalize()            # TAURON → Tauron, jak w regułach
        if label in used_labels:
            label = f"{label} ({start:%d.%m})"
        base, n = label, 2
        while label in used_labels:
            label, n = f"{base} #{n}", n + 1
        used_labels.add(label)
        return label

    for c in registry:                            # od najnowszej: ona ma etykietę bez daty
        key = firm_key(c.firm) if c.firm else ()
        clusters.append((canon.get(key, key), named(c.name, c.first), sorted(c.items, key=lambda i: i.published_dt)))
    n_cases = len(clusters)
    for key, parts in split.items():
        name = best_form(forms[key], key)                          # ta sama nazwa we wszystkich wątkach firmy
        kept = [k for cl in parts if (k := [i for i in cl if keeps(i, key)])]
        for cl in reversed(kept):                                  # najnowszy klaster bez daty w nazwie
            # wpisy ze starszą oceną, bez wskazanej sprawy: dołączają do znanej sprawy tej firmy
            if hit := next((c for c in clusters[:n_cases] if c[0] == key and any(near(i, c[2]) for i in cl)), None):
                hit[2].extend(cl)
                hit[2].sort(key=lambda i: i.published_dt)
                continue
            clusters.append((key, named(name, cl[0].published_dt), cl))

    # Zgłoszenie (reported/) dołącza do sprawy tej samej firmy, która zaczęła się w tych samych dniach, i daje jej nazwę.
    # Sprawa bez nazwy pasuje, gdy nazwa ze zgłoszenia stoi w tytule jej pierwszego wpisu. Późniejsze zgłoszenie zostaje osobno.
    from .cases import another_event, facts_of
    from .traits import RARE_KINDS, kinds, offices
    for r in sorted((i for i in items if i.kind == "reported"), key=lambda i: i.published_dt, reverse=True):
        if not (names := report_names(r)):
            continue
        mine = {canon.get(k, k) for n in names if (k := firm_key(n))}
        close = sorted((c for c in clusters if abs(c[2][0].published_dt - r.published_dt) <= REPORTED),
                       key=lambda c: abs(c[2][0].published_dt - r.published_dt))
        hits = list({c[0]: c for c in reversed(close) if c[0] in mine}.values()) + [      # po jednej, najbliższej, na nazwę
            c for c in close if not c[0] and not another_event(c[2][0].title) and (
                any(_in_title(n, c[2][0].title) for n in names)
                or offices(r.title) & offices(t := facts_of(c[2][0])) and kinds(t) == {"urząd miasta"}
                or kinds(r.title) & kinds(t) & RARE_KINDS)]
        clusters = [c for c in clusters if c not in hits]
        used_labels -= {c[1] for c in hits}
        both = {i.id: i for c in hits for i in c[2]} | {r.id: r}
        cl = sorted(both.values(), key=lambda i: i.published_dt)
        clusters.append((hits[0][0] if hits and hits[0][0] else firm_key(names[-1]), named(names[0], cl[0].published_dt), cl))
    reports = {i.id for i in items if i.kind == "reported"}

    result: dict[str, str] = {}
    also: dict[str, list[str]] = {}
    for _, label, cl in sorted(clusters, key=lambda c: -len(c[2])):     # główny wątek wpisu = największy
        for i in cl:
            if i.id in result:
                also.setdefault(i.id, []).append(label)
            else:
                result[i.id] = label

    # reszta: reguły; grupa z reguł o tej samej firmie (Tauron) dołącza do klastra AI
    rest = [i for i in items if i.id not in firm and i.id not in cased and i.id not in reports]
    by_id = {i.id: i for i in rest}
    for iid, lbl in _rule_groups(rest, cfg).items():
        it = by_id[iid]
        if ".gov." in lbl and ".gov." not in it.title.lower():
            continue
        k = firm_key(lbl)
        k = canon.get(k, k)
        hit = [c for c in clusters if c[0] == k and near(it, c[2])]
        result[iid] = max(hit, key=lambda c: len(c[2]))[1] if hit else lbl
    # pojedyncze wpisy bez firmy od AI: dołącz do klastra, jeśli nazwa firmy jest w tytule
    for it in rest:
        if it.id in result or it.kind != "news":
            continue
        caps = {stem(fold(w)) for w, _, cap, _d in _tokens(it.title) if cap}
        caps |= {k[0] for c in caps if (k := canon.get((c,))) and len(k) == 1}      # Ikei → ikea
        # „PAP Biznes: …” to nie biznes.gov.pl — serwis rządowy musi być w tytule jako adres
        hit = [c for c in clusters if c[0] and set(c[0]) <= caps and near(it, c[2])
               and (".gov." not in c[1] or ".gov." in it.title.lower())]
        if hit:
            result[it.id] = max(hit, key=lambda c: len(c[2]))[1]

    sizes = Counter([*result.values(), *(g for more in also.values() for g in more)])
    named_firm = {c[1] for c in clusters if c[0]} if single else set()
    out = Groups({k: v for k, v in result.items() if sizes[v] >= min_items or v in named_firm})
    out.also = {k: big for k, more in also.items() if k in out and (big := [g for g in more if sizes[g] >= min_items])}
    return out

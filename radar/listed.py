"""Strona z listą incydentów zamiast kanału RSS (type: attacks_page): zabezpieczsie.pl/cyberataki/ Kamila Porembińskiego.

Bierzemy same fakty: nazwę, datę, rodzaj ataku i rodzaje danych. Opisów nie kopiujemy, po nie prowadzi link do wpisu u autora.
Fakty są już podane w polach, więc o ocenę nie pytamy AI: nową sprawę albo dalszy ciąg znanej ustala rate().

- „niepotwierdzone” pomijamy: to deklaracje przestępców z ransomware.live, które radar ma z pierwszej ręki,
- co najmniej BATCH ofiar z tą samą datą i tym samym źródłem (strony parafii z jednej firmy) to jeden wpis,
- gdy autor zmieni układ strony, odczyt kończy się błędem i widać go w panelu źródeł; reszta radaru działa dalej.

Bezpieczeństwo: HTML czyta html.parser, bierzemy z niego tylko tekst, a kotwica i data muszą pasować do wzoru. Adres źródła
służy wyłącznie do rozpoznania, że radar ma już ten artykuł; nie pokazujemy go ani nie otwieramy.
"""
from __future__ import annotations

import hashlib
import re
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from urllib.parse import urldefrag

from .ai import _FIRM, VERSION, _is_name
from .cases import _abroad, _capitals, _initials, _name_words, Case, Cases, facts_of
from .group import GENERIC, firm_key, same_word, split_firms, stem
from .leak import KINDS, validate
from .models import Item, normalize_url, safe_url
from .prompt import suspicious
from .traits import RARE_KINDS, kinds, places
from .weekly import PL as WARSAW

BATCH = 3                           # tyle ofiar z jednego źródła i dnia to jedno zdarzenie
AFTER = timedelta(days=10)          # tyle po początku sprawy data na stronie to jeszcze ta sama sprawa
BEFORE = timedelta(days=21)         # a tyle przed nim: firma napisała do klientów, media opisały to później
SAME_DAYS = timedelta(days=3)       # tyle od dowolnego artykułu sprawy; także gdy pasuje tylko rodzaj ofiary („parafie”)
MAX_FIELD = 300

_ANCHOR = re.compile(r"[a-z0-9][a-z0-9-]{0,150}")
_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")

# znacznik na stronie → (słowa w tytule, rodzaj ataku w radarze)
TYPES = {"wyciek danych": ("wyciek danych", "wyciek"), "ransomware": ("atak ransomware", "ransomware"),
         "nieautoryzowany dostęp": ("nieautoryzowany dostęp", "wlamanie"), "cyberincydent": ("cyberincydent", "inne")}
OTHER = ("incydent", "inne")
# rodzaj danych na stronie → słowa, które rozumie radar/leak.py; pozostałe przepisujemy
WORDS = {"nr dowodu / dokumentu": "numer dowodu lub paszportu", "nr rachunku": "numer rachunku", "dane karty": "dane karty płatniczej",
         "hasło (jawny tekst)": "hasło jawnym tekstem", "imię i nazwisko": "imię i nazwisko", "pesel": "PESEL", "nip": "NIP",
         "regon": "REGON", "adres ip": "adres IP", "inne": "inne dane"}


class _Page(HTMLParser):
    """<article class="attack" id> → {anchor, day, name, tags, label, leaked, source}."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows: list[dict] = []
        self.seen = 0
        self.row: dict | None = None
        self.field = self.until = ""
        self.buf: list[str] = []
        self.leaked = self.source = False

    def _grab(self, field: str, until: str) -> None:
        self.field, self.until, self.buf = field, until, []

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        cls = a.get("class", "").split()
        if tag == "article":
            self.row = self.leaked = self.source = self.field = None
            if "attack" in cls:
                self.seen += 1
                self.row = {"anchor": a.get("id", ""), "day": "", "name": "", "tags": [], "label": "", "leaked": [], "source": ""}
        elif self.row is None:
            return
        elif tag == "time":
            self.row["day"] = self.row["day"] or a.get("datetime", "")
        elif tag == "h3":
            self._grab("name", "h3")
        elif tag == "span" and "tag" in cls:
            self._grab("tags", "span")
        elif tag == "span" and "leaked-label" in cls:
            self._grab("label", "span")
        elif tag == "div" and "leaked" in cls:
            self.leaked = True
        elif tag == "li" and self.leaked:
            self._grab("leaked", "li")
        elif tag == "details":
            self.leaked = False
        elif tag == "p":
            self.source = "source" in cls
        elif tag == "a" and self.source:
            self.row["source"] = self.row["source"] or a.get("href", "")

    def handle_endtag(self, tag):
        if self.row is None:
            return
        if self.field and tag == self.until:
            text = " ".join("".join(self.buf).split())[:MAX_FIELD]
            if isinstance(self.row[self.field], list):
                self.row[self.field].append(text)
            else:
                self.row[self.field] = text
            self.field = ""
        elif tag == "ul":
            self.leaked = False
        elif tag == "article":
            self.rows.append(self.row)
            self.row = None

    def handle_data(self, data):
        if self.row is not None and self.field:
            self.buf.append(data)


def _valid(r: dict) -> bool:
    try:
        date.fromisoformat(r["day"])
    except ValueError:
        return False
    return bool(r["name"] and r["tags"] and _DAY.fullmatch(r["day"]) and _ANCHOR.fullmatch(r["anchor"]))


def _published(day: str) -> datetime:
    """Strona podaje samą datę: północ czasu polskiego."""
    return datetime.combine(date.fromisoformat(day), datetime.min.time(), WARSAW).astimezone(timezone.utc)


def _data(rows: list[dict]) -> str:
    names = list(dict.fromkeys(WORDS.get(n.lower(), n[:40]) for r in rows for n in r["leaked"][:25] if n))
    names = [n if n.isupper() or n[:1].islower() or n == "PESEL" else n[0].lower() + n[1:] for n in names]
    label = "Zagrożone dane" if rows[0]["label"].lower().startswith("zagrożone") else "Wyciekło"
    return f"{label}: {', '.join(names)}." if names else ""


def _item(src: dict, rows: list[dict], key: str, title: str, listed: dict, summary: str) -> Item:
    first = rows[0]
    url = f"{urldefrag(src['url'])[0]}#{first['anchor']}"
    # normalize_url() pomija kotwicę, więc bez własnego id wszystkie wpisy byłyby jednym
    ident = hashlib.sha1(f"{src['id']}:{key}".encode(), usedforsecurity=False).hexdigest()[:16]
    return Item(source=src["id"], source_name=src["name"], title=title, url=url, published=_published(first["day"]).isoformat(),
                summary=summary, kind="news", id=ident, extra={"listed": listed})


def parse(body: bytes, src: dict, retention_days: int = 30) -> list[Item]:
    page = _Page()
    page.feed(body.decode("utf-8", "replace"))
    page.close()
    rows = [r for r in page.rows if _valid(r)]
    if not rows or 2 * len(rows) < page.seen:
        raise ValueError(f"strona zmieniła układ: poprawnych wpisów {len(rows)} z {page.seen}")
    src["_feed"] = {"entries": len(rows), "newest": max(_published(r["day"]) for r in rows).isoformat()}
    now = datetime.now(timezone.utc)
    rows = [r for r in {r["anchor"]: r for r in rows}.values() if now - timedelta(days=retention_days) <= _published(r["day"]) <= now
            and not any(t.lower().startswith("niepotwierdz") for t in r["tags"])]

    cited = Counter(r["source"] for r in rows)
    together: dict[tuple[str, str], list[dict]] = {}
    for r in rows:
        together.setdefault((r["source"], r["day"]) if r["source"] else (r["anchor"], ""), []).append(r)
    out = []
    for (source, day), rs in together.items():
        if len(rs) >= BATCH:
            sort = Counter(k for r in rs for k in kinds(r["name"])).most_common(1)
            rs.sort(key=lambda r: not (sort and sort[0][0] in kinds(r["name"])))      # w tytule ktoś typowy: parafia, a nie fundacja
            names, (what, attack) = [r["name"] for r in rs], TYPES.get(rs[0]["tags"][0].lower(), OTHER)
            out.append(_item(src, rs, f"{source} {day}", f"{names[0]} i {len(rs) - 1} innych: {what}",
                             {"names": names[:60], "attack": attack, "many": True},
                             " ".join(filter(None, [_data(rs), f"Ofiary: {'; '.join(names)}."]))[:3000]))
            continue
        for r in rs:
            what, attack = TYPES.get(r["tags"][0].lower(), OTHER)
            url = safe_url(r["source"]) if cited[r["source"]] == 1 else ""     # źródło kilku wpisów nie wskazuje jednej sprawy
            article = hashlib.sha1(normalize_url(url).encode(), usedforsecurity=False).hexdigest()[:16] if url else ""
            out.append(_item(src, [r], r["anchor"], f"{r['name']}: {what}",
                             {"names": [r["name"]], "attack": attack, **({"article": article} if article else {})}, _data([r])))
    return out


def refresh(known: dict[str, Item], items: list[Item]) -> None:
    """Autor poprawia wpisy (dochodzą rodzaje danych i kolejne ofiary): zapisany wpis dostaje nową treść, ocena zostaje."""
    for new in items:
        if (old := known.get(new.id)) and old.source == new.source:
            old.title, old.summary, old.url, old.extra["listed"] = new.title, new.summary, new.url, new.extra["listed"]


# ───────────────────────────── ocena bez AI ─────────────────────────────

_PAREN = re.compile(r"\s*\(([^()]*)\)")


def names(full: str) -> tuple[list[str], list[str]]:
    """„Krajowa Izba Rozliczeniowa (KIR, elektronicznypodpis.pl)” → ([Krajowa Izba Rozliczeniowa], [KIR, elektronicznypodpis.pl]).
    Dopisek zaczynający się małą literą („dostawy Stuart Polska”) i samo miejsce to opis, a nie druga nazwa."""
    main = [p for n in re.split(r"\s+/\s+", _PAREN.sub(" ", full)) if (p := " ".join(n.replace(",", " ").split()))]
    main = [n for k, n in enumerate(main) if not any(n.startswith(m) for m in main[:k])]        # „TAURON Sprzedaż / TAURON Sprzedaż GZE”
    other = [n.strip() for part in _PAREN.findall(full) for n in part.split(",")]
    return main, [n for n in other if n and (not n[0].islower() or "." in n and " " not in n) and not places(n)]


def _same(a: str, b: str) -> bool:
    """Ta sama nazwa, także krótsza lub dłuższa: „IKEA Family” i „IKEA”, „PLL LOT” i „LOT”."""
    if firm_key(a) == firm_key(b):
        return bool(firm_key(a))
    if _abroad(b) - _abroad(a):         # „KFC Japan” to nie polskie KFC
        return False
    short, long = sorted((_name_words(a), _name_words(b)), key=len)
    if not short or len(short) == 1 and (stem(short[0]) in GENERIC or len(short[0]) < 3):
        return False
    return all(any(same_word(s, w) for w in long) for s in short) and (len(short) > 1 or len(short[0]) >= 4 or short[0].upper() in f"{a} {b}")


def _about(name: str, case: Case, cases: Cases) -> bool:
    text = " ".join([name, *sorted(_initials(name))])
    return any(_same(name, f) for f in case.forms) or (not _abroad(" ".join(case.forms)) - _abroad(name)
                                                       and cases._named(case, _capitals(text), _initials(text)))


def _case_of(i: Item, cases: Cases, listed: list[Item]) -> tuple[Case, bool] | None:
    """(sprawa, którą radar już zna; czy na pewno). Najpierw ten sam artykuł źródłowy, potem nazwa i zbliżona data."""
    about, when = i.extra["listed"], i.published_dt
    others = [c for c in cases.all.values() if c.key != i.id and any(x.id != i.id for x in c.items)]
    if about.get("many"):               # wiele ofiar naraz: tylko rzadki rodzaj, np. parafie
        mine = {k for k, n in Counter(k for n in about["names"] for k in kinds(n)).items() if 2 * n > len(about["names"])} & RARE_KINDS
        hits = [c for c in others if mine & c.victim_kinds and any(abs(when - x.published_dt) <= SAME_DAYS for x in c.items)
                and mine & kinds(facts_of(c.root))]
        named = [c for c in hits if c.forms] or hits
        return (named[0], False) if len(named) == 1 else None
    if article := about.get("article"):
        for c in others:
            if any(x.id == article and len(x.extra["ai"]["cases"]) == 1 for x in c.items):
                return c, True

    main, other = names(about["names"][0])
    # autor ma o tej firmie dwa wpisy, czyli to dwa zdarzenia: sprawa należy do tego z bliższą datą
    twins = [x for x in listed if x.id != i.id and any(_same(a, b) for n in x.extra["listed"]["names"][:1] for a in names(n)[0] for b in main)]

    def fits(c: Case) -> bool:
        if any(x.id != i.id and x.extra.get("listed") and x.extra["listed"] != about for x in c.items):
            return False
        if any(abs(x.published_dt - c.first) < abs(when - c.first) for x in twins):
            return False
        return -BEFORE <= when - c.first <= AFTER or any(abs(when - x.published_dt) <= SAME_DAYS for x in c.items)
    near = [c for c in others if fits(c)]
    for group in (main, other):
        hits = [c for c in near if any(_about(n, c, cases) for n in group)]
        # sprawa tej jednej firmy wygrywa ze sprawą, w której jest ona tylko jedną z kilku
        own = [c for c in hits if len(split_firms(c.firm)) == 1 and any(_about(n, _only(c), cases) for n in group)] or hits
        if own:
            return min(own, key=lambda c: (abs(when - c.first), c.key)), True
    # „Salling Group” to właściciel Netto: ta sama ofiara pod inną marką
    newest = max(x.published_dt for c in others for x in c.items) if others else when
    told = next((c for n in main if (c := cases.told_by(n, newest)) in near), None)
    if told:
        return told, True
    return None


def _only(c: Case) -> Case:
    """Ta sama sprawa, ale tylko z główną nazwą."""
    out = Case(c.key)
    out.items, out.forms = c.items, Counter([c.firm])
    return out


def _firm(i: Item) -> str | None:
    if i.extra["listed"].get("many"):
        return None
    good = [n for n in names(i.extra["listed"]["names"][0])[0] if len(n) <= 60 and _FIRM.match(n) and _is_name(n) and split_firms(n) == [n]]
    return ", ".join(good)[:120] or None


def _verdict(i: Item, cases: Cases, listed: list[Item]) -> dict:
    about = i.extra["listed"]
    data = validate(list(KINDS), i.summary.split(" Ofiary: ")[0])
    leak = about["attack"] == "wyciek" or bool(data) and i.summary.startswith("Wyciekło")
    attack = "wyciek" if leak and about["attack"] in ("wyciek", "inne") else about["attack"]
    out = {"v": VERSION, "typ": "wyciek" if leak else "atak", "cat": "incydent", "firm": _firm(i), "date": None, "attack": attack,
           "data": data, "by": "regula", "cases": [i.id]}
    if about.get("many"):
        out["name"] = i.title.rsplit(":", 1)[0]
    if hit := _case_of(i, cases, listed):
        case, sure = hit
        known = split_firms(case.firm)
        mine = [n for n in known if out["firm"] and _same(out["firm"], n)] or known if len(known) > 1 else known
        out |= {"typ": "dalej", "cases": [case.key], "firm": ", ".join(mine) or out["firm"]}
        out.pop("name", None)
        if not sure:
            out |= {"firm": None, "prob": True}
    return out


def rate(items: list[Item], rated: list[Item]) -> list[Item]:
    """Ocenia wpisy z listy. Wpis, który stoi jeszcze sam, przy każdym przebiegu szuka swojej sprawy od nowa: artykuł innego
    serwisu mógł przyjść później. Ręcznych ocen (radar/ratings.py) nie rusza. Zwraca wpisy, które się zmieniły."""
    news = {i.id: i for i in [*rated, *items] if i.kind == "news" and (i.extra.get("ai") or {}).get("cases")}
    todo = [i for i in items if i.extra.get("listed") and (i.extra.get("ai") or {}).get("by") != "reczna" and not suspicious(i)]
    if not todo:
        return []
    cases, changed = Cases(list(news.values())), []
    listed = [i for i in {i.id: i for i in [*rated, *items]}.values() if i.extra.get("listed")]
    for i in sorted(todo, key=lambda i: (i.published_dt, i.id)):
        old = i.extra.get("ai") or {}
        case = cases.all.get(i.id)
        if old.get("v") == VERSION and old.get("cases") and (old["cases"] != [i.id] or case and len(case.items) > 1):
            new = {**old, "data": validate(list(KINDS), i.summary.split(" Ofiary: ")[0])}      # sprawa zostaje, dane mogły dojść
        else:
            cases.all.pop(i.id, None)
            new = _verdict(i, cases, listed)
            i.extra["ai"] = new
            cases.add(i)
        if new != old:
            i.extra["ai"] = new
            i.extra.pop("ai_fail", None)
            changed.append(i)
    return changed

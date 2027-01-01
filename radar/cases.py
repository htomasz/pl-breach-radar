"""Znane sprawy: co jest nowym wyciekiem, a co dalszym ciągiem czegoś, o czym radar już pisał.

Sprawa to wpis, od którego się zaczęła, i wszystkie następne. Każdy wpis z oceną ma w extra["ai"]["cases"] id tych
pierwszych wpisów (zwykle jedno; artykuł o Orlenie i Tauronie dwa). Osobnego pliku ze sprawami nie ma: lista powstaje
przy każdym przebiegu z ocenionych wpisów, więc nie może się z nimi rozjechać.

Kolejność, od najtańszej: ręczna ocena (radar/ratings.py) → reguły z tego pliku → AI (radar/prompt.py). Reguła
decyduje tylko wtedy, gdy nie ma wątpliwości; każda niepewność (słowo „kolejny”, obca nazwa w tytule, kara, nowy rodzaj
danych) oddaje wpis AI, bo gorzej ukryć nowy wyciek pod starą sprawą niż zapytać model raz za dużo.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from datetime import datetime, timedelta
from functools import lru_cache
from urllib.parse import urlsplit

from .dedup import _alike, _from_google, _outlet
from .group import DEFAULT_STOP, GENERIC, NOT_VICTIMS, _DOMAIN, _domains, best_form, firm_key, fold, same_word, split_firms, stem
from .leak import EVIDENCE, KINDS
from .models import Item
from .traits import COUNTRIES, PRESS, RARE_KINDS, STATES, body, kinds, offices, phrases, place_words, places, same_victim

ACTIVE = timedelta(days=14)         # tyle od ostatniego wpisu sprawa jest „bieżąca”: podpowiadana i dopasowywana regułą
RARE = 8                            # słowo z najwyżej tylu spraw może wskazywać sprawę (_same_phrase)
REMEMBER = timedelta(days=365)      # starszą wskazujemy tylko wtedy, gdy jej nazwa jest we wpisie
SAME_WAVE = timedelta(days=2)       # „kolejny atak” na tę samą firmę w dwa dni to jeszcze ta sama fala doniesień
SAME_WORDS = 5                      # tyle wspólnych niecodziennych słów w opisach (i to samo miejsce) to ta sama sprawa
SAME_COUNT = timedelta(days=5)      # tyle dni ta sama charakterystyczna liczba wskazuje tę samą sprawę
SAME_MINUTE = timedelta(minutes=1)    # serwis i Google News podają ten sam artykuł z tą samą godziną
SAME_TRAITS = timedelta(days=3)     # tyle dni dwie zgodne cechy (miasto, liczba, nazwa usługi) wskazują tę samą sprawę
NAME_LIMIT = 60

_WORD = re.compile(r"\w+")
_DROP = {"sa", "spolka", "sp", "oo", "grupa", "group", "inc", "ltd", "com", "gov", "net", "org", "www", "the"}

AGAIN = re.compile(r"\b(kolejn\w+|ponown\w+|zn[óo]w(u)?|drug(i|a|ie|iego)(?! co do)|nast[ęe]pn\w+|now(y|ego|ym) (cyber)?(atak|wyciek|incydent)\w*"
                   r"|inn(y|a|e|ego|ej|ym)|tym razem|nie tylko|again|another|second)\b", re.I)
_NEW_WAY = re.compile(r"\bnow\w+ (sposób|sposob\w*|metod\w*)", re.I)        # „nowy sposób na wyłudzenie” to nie nowe zdarzenie
# „kolejne informacje”, „drugi dzień bez systemów”: dalszy ciąg tej samej sprawy
_MORE_NEWS = re.compile(r"\b(kolejn\w+|nast[ęe]pn\w+|drug\w+|inn\w+)\s+(informacj|szczegół|komunika|oświadczeni|ustaleni|krok|etap|dzień|dni[ae]?\b|dob[aęy]\b"
                        r"|tydzień|tygodni)\w*", re.I)
# „grożą publikacją kolejnych”: groźba po tym samym włamaniu, a „publikują kolejny wyciek” albo „kolejną ofiarę” już nie
_MORE_FILES = re.compile(r"\b(?:o?publik\w+)\s+(?:kolejn\w+|nast[ęe]pn\w+)\b(?!\s+(?:wyciek|atak|cyberatak|incydent|ofiar|baz|firm|spół))", re.I)
# „przywraca kolejne usługi”, „strona znów działa”: ofiara wraca do pracy po tym samym ataku
_RECOVERS = re.compile(r"\b(przywr[aó]c|wznawia|wznowi|odblokow|uruch[ao]mi|naprawi|udostępni|wraca|wróci|działa(?:ją)?\b)", re.I)
_SERVICES = re.compile(r"\b(?:kolejn\w+|nast[ęe]pn\w+|inn\w+)\s+(?:\w+\s+)?(?:e-?)?(?:usług|system|funkcj|serwis|stron|rejestr|aplikacj|wydział|placów)\w*"
                       r"|\b(?:ponownie|zn[óo]wu?)\s+(?:\w+\s+)?(?:przywr|uruch|działa|dostępn|otwar|czynn|przyjmuj|obsługuj)\w*", re.I)
# skradzione pieniądze albo kryptowaluty, a nie dane: „wyprowadzili środki”, „kryptowaluty skradziono”, „podejrzane wypłaty”
_CASH = r"(środk|pieni[ęą]dz|kryptowalut|bitcoin|(mln|mld|milion\w*|miliard\w*|tys\w*\.?) (zł|euro|dolar|usd))"
_GAP = r"(?:(?!\bdan(?:e|ych|ymi)\b)[^.?!]){0,40}"
_OWNER = re.compile(r"\bwłaściciel\w*\s+((?:serwisu|sieci|marki|sklepów|firmy|platformy|aplikacji)\s+)?([^\W_][\w.&-]+)", re.I)
_BELONGS = re.compile(r"\bnależ(?:y|ą|ące|ący|ąca)\s+(?:do\s+\S+\s+)?(?:m\.in\.\s+)?([^\W_][\w.&-]+)", re.I)
_WHAT_ABOUT = re.compile(r"\bco (?:z|ze)\b(?:\s+(?:polskimi|klientami|klientem|użytkownikami|danymi|pieniędzmi|kontami))*\s+([^\W_][\w.&-]+)", re.I)
_GIANT = re.compile(r"\b(?:gigant|potentat|operator)\w*\s+([^\W\d_]{5,})", re.I)      # ofiara opisana branżą: „gigant płatności”
# branża zamiast nazwy: „firma pożyczkowa”, „spółka telekomunikacyjna”; „firma prywatna” i „państwowa” nie mówią, czym się zajmuje
_TRADE = re.compile(r"\b(?:firm|spół|przedsiębiorstw)\w*\s+(?!prywatn|państwow|krajow|zagraniczn|globaln|międzynarodow|internetow|technologiczn"
                    r"|informatyczn|zewnętrzn|znan|popularn|kolejn|podobn|giełdow)([^\W\d_]{3,}(?:ow|czn|jn|dn|tn))(?:a|ą|ej|e|ych|ymi)\b", re.I)
_ACRONYM = re.compile(r"\b[A-ZĄĆĘŁŃÓŚŹŻ]{3,6}\b")
_USUAL = {"PESEL", "RODO", "NIP", "SMS", "DDOS", "SQL", "USA", *(w.upper() for v in NOT_VICTIMS for w in v.split())}    # padają przy wielu sprawach


def another_event(title: str) -> bool:
    """Czy tytuł mówi o kolejnym zdarzeniu albo innej ofierze: „kolejny atak”, „tym razem…”. „Kraków przywraca kolejne usługi
    po cyberataku” to dalszy ciąg, ale „przywraca usługi po kolejnym cyberataku” już nie."""
    t = _MORE_FILES.sub(" ", _MORE_NEWS.sub(" ", _NEW_WAY.sub(" ", title)))
    return bool(AGAIN.search(_SERVICES.sub(" ", t) if _RECOVERS.search(t) else t))


def owned(text: str) -> list[str]:
    """Marki, o których tekst mówi, że mają właściciela: „właściciel Przelewy24”, „do włoskiej grupy należą Przelewy24”."""
    found = [*(m[2] for m in _OWNER.finditer(text)), *(m[1] for m in _BELONGS.finditer(text))]
    return [n.rstrip(".-&") for n in found if n[0].isupper() or n[0].isdigit()]


# „Po Orlenie inny polski gigant”: Orlen jest tu tylko porównaniem
COMPARED = re.compile(r"\b(po|nie tylko|oprócz|obok)\s+(?:\w+\s+){0,3}?[A-ZĄĆĘŁŃÓŚŹŻ]\w+.{0,40}?\b(inn[yaei]\w*|kolejn\w+|następn\w+)\b", re.I)
# pierwsze słowo zdania, po którym stoi czasownik albo dwukropek, może być nazwą ofiary: „Medora potwierdza…”, „Medora: wyciek”
_SPEAKS = re.compile(r"(potwierdz|informuj|poinform|ostrzeg|przyzna|padł|zhak|zaatak|ofiar|apeluj|traci|stracił|ujawni|wyda[jłl]|przeprasz|mia[łl]|zosta)")
_OPENING = re.compile(r"(?:^|[.!?:–—|]\s+)[„\"'(\[]*([^\W\d_]+)\s+([^\W\d_]+)")


def _openings(title: str) -> set[str]:
    """Słowa, które wielką literę mają tylko dlatego, że zaczynają zdanie: „Chyba największy…”, „Doniesienia o…”. Bez takich,
    po których stoi czasownik („Medora potwierdza”) albo druga wielka litera („Bank Polski”)."""
    return {fold(m[1]) for m in _OPENING.finditer(title) if m[2].islower() and (fold(m[1]) in STARTS or not _SPEAKS.match(m[2].lower())) and not any(c.isupper() for c in m[1][1:])}


# „Prezydent Łukasz Gibała”, „burmistrz Gdyni Jan Nowak”: władze miasta mówią o ataku, nie są ofiarą. „Prezes” i „rzecznik” się nie
# liczą, bo po nich często stoi nazwa firmy
_MAYOR = re.compile(r"\b(?:[Pp]rezydent|[Ww]iceprezydent|[Bb]urmistrz|[Ww]iceburmistrz|[Ww]ójt)(?:a|em|owi)?\s+(?:(?:miasta|gminy)\s+)?"
                    r"((?:[A-ZĄĆĘŁŃÓŚŹŻ][a-ząćęłńóśźż]+[ -]?){2,4})")


def mayors(text: str) -> set[str]:
    """Imię i nazwisko prezydenta miasta, burmistrza albo wójta po fold(), bez nazwy miasta."""
    out = set()
    for m in _MAYOR.finditer(text):
        words = [w for w in _WORD.findall(m[1]) if w[0].isupper()]
        names = [f for w in words if (f := fold(w)) not in place_words(m[1])]
        if len(names) == 2:         # dokładnie imię i nazwisko; przy innej liczbie słów nie wiadomo, co jest czym
            out |= set(names)
    return out


LOOT = re.compile(rf"\b(skradz|skradł|skradl|ukrad|wyprowadz|kradzież|kradzieży)\w*{_GAP}\b{_CASH}\w*"
                  rf"|\b{_CASH}\w*{_GAP}\b(skradz|skradł|skradl|ukrad|wyprowadz)\w*|\bpodejrzan\w+ wypłat\w*", re.I)
PENALTY = re.compile(r"\bkar(a|y|ę|ą|ami|om|ach)\b|\bukara|\bgrzywn|\bfined?\b", re.I)
_EVENT = re.compile(r"atak|wyci[eę]k|wykrad|skradz|kradzie|włama|hake|haker|zhak|zhack|incyden|narusz|okup|ransom|breach|hack|dan(e|ych)\b", re.I)

# po fold(): zwykłe słowa z początku tytułu („Cyberataki: Orlen i Tauron”), a nie nazwy; CyberFolks to nazwa
_COMMON = re.compile(r"(cyber)?(atak|napad|incyden|przestep|bezpiecz)|wycie[kc]|haker|zhak|zhac|wlaman|kradzie|narusz|okup")


_MONEY = re.compile(r"(?<![\d.,])(\d{1,3}(?:[ \u00a0]\d{3})+|\d{1,6}(?:,\d{1,3})?)\s*(tys\w*\.?|mln|milion\w*)?\s*(zł|euro)", re.I)


def amounts(text: str) -> list[tuple[float, str]]:
    """„29 994 426 zł”, „30 mln zł” → [(29994426, zł), (30000000, zł)]. Kwoty poniżej tysiąca pomijamy: bywają przypadkowe."""
    out = []
    for n, unit, cur in _MONEY.findall(text):
        value = float(re.sub(r"\s", "", n).replace(",", "."))
        value *= 1000 if unit.lower().startswith("tys") else 1_000_000 if unit else 1
        if value >= 1000:
            out.append((value, cur.lower()))
    return out


_COUNTED = re.compile(r"(?<![\d.,])(\d{1,3}(?:[ \u00a0]\d{3})+|\d{1,6}(?:,\d{1,2})?)\s*(tys\w*\.?|mln|milion\w*)?\s+((?:[^\W\d]+\s+){0,1}[^\W\d]+)", re.I)
_UNIT = re.compile(r"^(zł|euro|dolar|usd|eur|proc|przelew|transakcj|godzin|dni|minut|lat|rok|grud|stycz|listopad|punkt)", re.I)
_LINK = {"w", "z", "na", "i", "o", "do", "od", "po", "za", "dla", "przez"}


def counts(text: str) -> set[tuple[int, str]]:
    """Charakterystyczne liczby z rzeczownikiem: „1700 restauracji” → (1700, restaura…), „1,6 mln klientów” → (1600000, klient…).

    Okrągłe i częste (500 tys., 25 tys., 2 mln), małe, lata, kwoty i procenty pomijamy: same nie mówią, o jaką sprawę chodzi."""
    out = set()
    for n, unit, words in _COUNTED.findall(text):
        value = float(re.sub(r"\s", "", n).replace(",", "."))
        value = round(value * (1000 if unit.lower().startswith("tys") else 1_000_000 if unit else 1))
        digits = str(value).rstrip("0")
        if value < 1000 or len(digits) < 2 or digits[-1] == "5" and len(digits) == 2 or (not unit and 1900 <= value <= 2100):
            continue
        for w in words.split():
            if w.lower() in _LINK or _UNIT.match(w):
                break               # „1700 w Europie”, „1113 przelewów”: dalej nie ma już tego, co policzono
            if len(w) >= 4:
                out.add((value, stem(fold(w))))
    return out


# opis z Hacker News to często same adresy; „google” z adresu nie może uchodzić za zwykłe słowo pisane małą literą
_LINKS = re.compile(r"https?://\S+|\bComments URL:|\bPoints: \d+|# Comments: \d+")


def clip(s: str | None, limit: int = 300) -> str:
    s = (s or "").strip()
    # Hacker News („Article URL: …”) i Google News („via Wydawca”) nie mają prawdziwego opisu
    if s.startswith("Article URL:") or re.match(r"via\s", s):
        return ""
    return _LINKS.sub(" ", s[:2000]).strip()[:limit]


_AGGREGATORS = {"hackernews"}       # źródła, które podają cudze strony; tylko tu adres mówi coś o ofierze
_SUFFIX = {"co", "com", "org", "gov", "net", "ac", "edu", "or", "ne"}
# na tych stronach pisze każdy, więc adres nie jest komunikatem właściciela
_HOSTING = {"github", "gitlab", "codeberg", "medium", "substack", "reddit", "youtube", "twitter", "facebook", "linkedin", "archive", "ycombinator"}
_STATEMENT = re.compile(r"nieautoryz|nieuprawn|eksfiltr|narusze|incyden|wycie[kc]|włama|\bcyberatak|unauthori[sz]ed|exfiltrat|incident|breach|\bleak|compromise", re.I)


def site_names(i: Item) -> set[str]:
    """Nazwy z adresu strony, do której prowadzi agregator: blog.google → google, mistral.ai → mistral, mistralai.
    Liczy się tylko sama domena, bo poddomenę („google.przyklad.com”) może założyć każdy."""
    try:
        parts = (urlsplit(i.url).hostname or "").lower().split(".") if i.source in _AGGREGATORS else []
    except ValueError:          # zepsuty adres z kanału
        return set()
    if len(parts) < 2:
        return set()
    top = parts.pop()
    if len(parts) > 1 and parts[-1] in _SUFFIX:
        parts.pop()
    if parts[-1] in _HOSTING:
        return set()
    return {parts[-1], parts[-1] + top, *([top] if len(top) > 4 else [])}


def text_of(i: Item, lead: str = "") -> str:
    """Wszystko, co wiemy z wpisu: tytuł, tytuł oryginalny, opis i (tylko w pamięci) początek artykułu."""
    return " ".join([i.title[:300], (i.extra.get("orig_title") or "")[:300], clip(i.summary), lead])


def facts_of(i: Item) -> str:
    """Tytuł i dłuższy kawałek opisu, bez stopki kanału RSS."""
    return f"{i.title[:300]} . {clip(body(i.summary or ''), 600)}"


# kraj w nazwie spółki po angielsku; po polsku zna je radar/traits.py
_COUNTRY = {"japan": "Japonia", "korea": "Korea", "china": "Chiny", "india": "Indie", "canada": "Kanada", "australia": "Australia", "germany": "Niemcy",
            "deutschland": "Niemcy", "france": "Francja", "spain": "Hiszpania", "italy": "Włochy", "italia": "Włochy", "brasil": "Brazylia",
            "brazil": "Brazylia", "turkey": "Turcja", "usa": "USA", "uk": "Wielka Brytania"}


@lru_cache(maxsize=4096)
def _abroad(text: str) -> frozenset[str]:
    """Kraje inne niż Polska wymienione w tekście albo w nazwie spółki: „KFC Japan” → {Japonia}."""
    return frozenset({_COUNTRY[f] for w in _WORD.findall(text) if (f := fold(w)) in _COUNTRY} | places(text) & COUNTRIES)


@lru_cache(maxsize=4096)
def _content(text: str) -> frozenset[str]:
    """Rdzenie słów opisu, bez miejsc i słów z każdego komunikatu o wycieku."""
    skip = place_words(text)
    return frozenset(stem(f) for w in _WORD.findall(text) if len(f := fold(w)) >= 5 and not f.isdigit() and f not in skip and not PRESS.match(f))


@lru_cache(maxsize=4096)
def _values(text: str) -> frozenset[int]:
    return frozenset(v for v, _ in counts(text))


@lru_cache(maxsize=4096)
def _proper(text: str) -> frozenset[str]:
    """Nazwy własne po fold(), bez miejsc, urzędów z listy i pierwszych słów zdań."""
    plain, skip = _plain(), place_words(text)
    return frozenset(f for w, start, _ in _capitals(text) if not start and len(f := fold(w)) >= 4 and not f.isdigit()
                     and f not in skip and stem(f) not in plain and not _COMMON.match(f))


@lru_cache(maxsize=1)
def _plain() -> frozenset[str]:
    return frozenset(stem(fold(w)) for w in (*DEFAULT_STOP, *PLACES, *HOLIDAYS, *(p for v in NOT_VICTIMS for p in v.split())))


def _name_words(name: str) -> tuple[str, ...]:
    words = [w for w in _WORD.findall(fold(name)) if w not in _DROP and w != "pl"]
    return tuple([w for w in words if len(w) >= 3] or words)


# czym jest ofiara; takie słowo i skrót bywają w tytule pominięte: „Schronisko PTTK Murowaniec” → „Schronisko Murowaniec”
_SORT = {stem(fold(w)) for w in (
    "schronisko", "hotel", "pensjonat", "ośrodek", "szpital", "klinika", "przychodnia", "apteka", "bank", "urząd", "gmina", "starostwo",
    "szkoła", "przedszkole", "liceum", "uczelnia", "uniwersytet", "politechnika", "sąd", "sklep", "firma", "spółka", "fundacja",
    "stowarzyszenie", "muzeum", "teatr", "biblioteka", "restauracja", "kancelaria", "wydawnictwo", "portal", "serwis", "klub", "parafia")}
_ADJECTIVE = re.compile(r"(sk|ck|dzk|ow|n)(i|a|e|y|iego|iej|im|ego|ej|ym)$")        # „Wojewódzki”, „Miejska”: ma je wiele ofiar


@lru_cache(maxsize=4096)
def _core(name: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """(charakterystyczne słowa nazwy, reszta: rodzaj ofiary i skrót). Pusto, gdy nazwy nie wolno skracać: nie ma rodzaju ofiary
    („KFC Japan”) albo bez reszty zostaje miejsce lub przymiotnik („Szpital MSWiA w Złocieńcu”, „Szpital Wojewódzki”)."""
    words = [w for w in _WORD.findall(name) if len(w) > 1 and fold(w) not in _DROP]
    rest = [fold(w) for w in words if stem(fold(w)) in _SORT or w.isupper() and len(w) <= 5]
    core = [f for w in words if (f := fold(w)) not in rest]
    if (not core or not any(stem(f) in _SORT for f in rest) or re.search(r"\b(w|we|na|im)\b", name) or places(name)
            or any(len(f) < 5 or f[0].isdigit() or _ADJECTIVE.search(f) or _COMMON.match(f) or stem(f) in _plain() for f in core)):
        return (), ()
    return tuple(core), tuple(rest)


def _capitals(text: str) -> list[tuple[str, bool, bool]]:
    """(słowo, które może być nazwą; czy to tylko wielka litera na początku zdania; czy z adresu .gov.pl). Nazwą może być słowo z wielką literą
    w dowolnym miejscu (eToro), z cyfrą na początku (1Password) i główna część domeny (faktura.pl → faktura)."""
    doms = _domains(text)
    out = [(text[a:b], False, ".gov." in name) for *_, a, b, name in doms]
    for m in _WORD.finditer(text):
        w = m.group()
        if any(a <= m.start() < b for a, b, *_ in doms) or not (w[0].isdigit() or any(c.isupper() for c in w)):
            continue
        before = text[:m.start()].rstrip(" „\"'([")
        start = not before or before[-1] in ".!?:–—-|"
        out.append((w, start and not any(c.isupper() for c in w[1:]), False))
    return out


_STAFF = re.compile(r"(?:^|[.!?:–—|-]\s+)([^\W\d_]+)\s+([a-ząćęłńóśźż]+)")
_RUN = re.compile(r"(?:\b[^\W\d_a-ząćęłńóśźż]\w+(?:\s+|\b)){3,}")      # co najmniej trzy słowa z wielkiej litery obok siebie


def _initials(text: str) -> set[str]:
    """„Krajową Izbę Rozliczeniową” → KIR. Tylko ciągi 3–5 słów z wielkiej litery."""
    out = set()
    for run in _RUN.findall(text[:700]):
        first = [w[0] for w in run.split()]
        out |= {"".join(first[a:a + n]).upper() for n in (3, 4, 5) for a in range(len(first) - n + 1)}
    return out


class Case:
    """Jedna sprawa. key: id pierwszego wpisu."""

    def __init__(self, key: str):
        self.key = key
        self.items: list[Item] = []
        self.forms: Counter = Counter()

    def add(self, i: Item) -> None:
        a = i.extra["ai"]
        self.items.append(i)
        if not a.get("prob") and (len(a["cases"]) == 1 or i.id == self.key):      # wpis o kilku sprawach nie mówi, czyja to nazwa
            self.forms.update(split_firms(a.get("firm")))

    @property
    def root(self) -> Item:
        return next((i for i in self.items if i.id == self.key), min(self.items, key=lambda i: i.published_dt))

    @property
    def first(self) -> datetime:
        return self.root.published_dt

    @property
    def last(self) -> datetime:
        return max(i.published_dt for i in self.items)

    @property
    def typ(self) -> str:
        """Czym sprawa była na początku: wyciek, atak, kara albo dalej (radar nie zna jej początku)."""
        return self.root.extra["ai"]["typ"]

    @property
    def firm(self) -> str | None:
        """Nazwa firmy; None dla sprawy bez nazwy. Pierwszy wpis o kilku firmach (KFC, Pizza Hut) daje obie."""
        names = split_firms(self.root.extra["ai"].get("firm"))
        if len(names) > 1:
            return ", ".join(names)
        return best_form(self.forms, firm_key(self.forms.most_common(1)[0][0])) if self.forms else None

    @property
    def name(self) -> str:
        """Nagłówek wątku: firma, nazwa nadana ręcznie, władze stanu USA albo skrócony tytuł."""
        if n := self.firm or self.root.extra["ai"].get("name"):
            return n
        # władze stanu zamiast uciętego tytułu; inne miejsca nie wystarczą, bo „Hiszpania” nie mówi, kto jest ofiarą
        if len(state := offices(facts_of(self.root)) & STATES) == 1:
            return f"Władze stanu {next(iter(state))}"
        t = self.root.title
        return t if len(t) <= NAME_LIMIT else t[:NAME_LIMIT].rsplit(" ", 1)[0] + "…"

    @property
    def full(self) -> str | None:
        """Pełna nazwa do skrótu, znaleziona w tytułach sprawy: KIR → „Krajowa Izba Rozliczeniowa”."""
        if not (short := self.firm) or not short.isupper() or not 3 <= len(short) <= 5:
            return None
        runs = Counter(" ".join(words[a:a + len(short)]) for i in self.items for run in _RUN.findall(i.title[:300])
                       for words in [run.split()] for a in range(len(words)) if _initials(" ".join(words[a:a + len(short)])) == {short})
        return max(runs, key=lambda r: (not re.search(r"(ą|ę|ej)\b", r), runs[r], r), default=None)      # najlepiej mianownik

    @property
    def kinds(self) -> list[str]:
        """Rodzaje danych, tylko z pewnych wpisów o tej jednej sprawie."""
        got = {k for i in self.items if not i.extra["ai"].get("prob") and len(i.extra["ai"]["cases"]) == 1
               for k in [*(i.extra["ai"].get("data") or []), *((i.extra.get("lead") or {}).get("data") or [])]}
        return [k for k in KINDS if k in got]

    @property
    def victim_kinds(self) -> set[str]:
        """Rodzaje ofiar wymienione we wpisach sprawy i w jej nazwie: szpital, urząd miasta, parafia."""
        return set().union(*map(kinds, [*(facts_of(x) for x in self.items), *self.forms]))

    @property
    def leaked(self) -> bool:
        own = [i.extra["ai"].get("attack") == "wyciek" for i in self.items if len(i.extra["ai"]["cases"]) == 1]
        return self.typ == "wyciek" or bool(self.kinds) or sum(own) * 2 > len(own)


class Cases:
    ACTIVE = ACTIVE

    def __init__(self, items: list[Item] = ()):
        self.all: dict[str, Case] = {}
        self.common: set[str] = set()       # zwykłe słowa: występują małą literą
        self.stems: set[str] = set()
        self._seen: dict[str, set[str]] = {}        # niecodzienne słowo → sprawy, w których padło
        self._uses: dict[object, set[str]] = {}     # zwrot albo jego słowo → sprawy, w których padło
        for i in sorted((i for i in items if i.kind == "news"), key=lambda i: i.published_dt):
            self.add(i)

    def add(self, i: Item) -> None:
        plain = {fold(w) for w in _WORD.findall(_DOMAIN.sub(" ", f"{i.title[:300]} {clip(i.summary)}")) if w.islower()}
        self.common |= plain
        self.stems |= {stem(w) for w in plain if len(w) >= 5}
        about = (i.extra.get("ai") or {}).get("cases") or [i.id]
        for w in _content(facts_of(i)):
            self._seen.setdefault(w, set()).update(about)
        for pair in phrases(facts_of(i)):
            for what in (pair, *pair):
                self._uses.setdefault(what, set()).update(about)
        for key in (i.extra.get("ai") or {}).get("cases") or []:
            self.all.setdefault(key, Case(key)).add(i)

    # ── nazwa w tekście ──

    def _named(self, case: Case, caps: list[tuple[str, bool, bool]], initials: set[str]) -> bool:
        for form in case.forms:
            if form.isupper() and form in initials:
                return True
            if any(len(form.split()) >= 3 and w in _initials(form) for w, *_ in caps if w.isupper()):
                return True
            words = _name_words(form)
            gov = ".gov." in form           # „PAP Biznes” to nie biznes.gov.pl
            hit = [next(((w, start) for w, start, g in caps if same_word(n, fold(w)) and g >= gov), None) for n in words]
            if not words or None in hit:
                continue
            # „Faktury z wycieku” to nie Faktura.pl: nazwa będąca zwykłym słowem nie liczy się na początku zdania
            if len(words) > 1 or words[0] not in self.common or not hit[0][1] or hit[0][0].isupper():
                return True
        return self._short(case, caps, True)

    def _short(self, case: Case, caps: list[tuple[str, bool, bool]], sort: bool) -> bool:
        """Czy w tekście jest skrócona nazwa: wszystkie jej charakterystyczne słowa, których nie ma w nazwie żadnej innej ofiary.
        sort: razem z rodzajem ofiary albo skrótem („Schronisko Murowaniec”, a nie samo „Murowaniec”)."""
        for form in case.forms:
            core, rest = _core(form)
            if not core or any(f in self.common for f in core):
                continue
            seen = {fold(w) for w, *_ in caps}
            if (all(any(same_word(n, f) for f in seen) for n in core) and (not sort or any(same_word(n, f) for n in rest for f in seen))
                    and not any(same_word(n, w) for c in self.all.values() for f in c.forms if firm_key(f) != firm_key(form)
                                and not set(core) <= set(_name_words(f)) for n in core for w in _name_words(f))):
                return True
        return False

    def same_name(self, i: Item) -> Case | None:
        """Samo charakterystyczne słowo nazwy: „Murowaniec ostrzega gości” to „Schronisko PTTK Murowaniec”, ale „Hotel Murowaniec” nie."""
        title = i.title[:300]
        if not _EVENT.search(title):
            return None
        caps, sorts = _capitals(title), {s for w in _WORD.findall(title) if (s := stem(fold(w))) in _SORT}
        hits = [c for c in self.all.values() if self._short(c, caps, False) and sorts <= {stem(w) for f in c.forms for w in _name_words(f)}]
        return hits[0] if len(hits) == 1 and not self.foreign(title, hits) and self.may_join(i, hits[0]) else None

    def named(self, text: str, when: datetime, within: timedelta = REMEMBER) -> list[Case]:
        """Sprawy, których firma jest w tekście; najwyżej jedna (najnowsza) na firmę."""
        caps, initials = _capitals(text), _initials(text)
        out: dict[tuple, Case] = {}
        for c in sorted(self.all.values(), key=lambda c: c.first):
            if -SAME_WAVE <= when - c.last <= within and self._named(c, caps, initials):
                out[firm_key(c.firm or c.key)] = c
        return list(out.values())

    def mentions(self, text: str, found: list[Case]) -> list[Case]:
        """Te z podanych spraw, których nazwa naprawdę pada w tekście."""
        caps, initials = _capitals(text), _initials(text)
        return [c for c in found if self._named(c, caps, initials)]

    @property
    def victims(self) -> tuple[tuple[str, ...], ...]:
        """Nazwy ofiar w postaci dla radar/ai.py → _names_victim."""
        words = {tuple(w for w in _name_words(f) if len(w) >= 3) for c in self.all.values() for f in c.forms}
        return tuple(sorted(w for w in words if w))

    def of_firm(self, firm: str, when: datetime) -> Case | None:
        """Najnowsza sprawa firmy o tej nazwie, także pod skrótem (KIR = Krajowa Izba Rozliczeniowa)."""
        # tylko nazwa, więc każde jej słowo traktujemy jak zapisane wielką literą
        hits = self.named(" ".join(w[:1].upper() + w[1:] for w in firm.split()), when)
        key = firm_key(firm)
        # ta sama nazwa pasuje zawsze, także gdy jest zwykłym słowem
        exact = [c for c in self.all.values() if -SAME_WAVE <= when - c.last <= REMEMBER and key in {firm_key(f) for f in c.forms}]
        if not exact and (abroad := _abroad(firm)):      # „KFC Japan” to nie polska sprawa KFC, chyba że mówi ona o Japonii
            hits = [c for c in hits if any(abroad & _abroad(text_of(x)) for x in c.items)]
        return max(exact or hits, key=lambda c: c.first, default=None)

    def current(self, name: str, when: datetime) -> Case | None:
        """Bieżąca sprawa tej firmy, także pod krótszą albo dłuższą nazwą: ALAB = „ALAB Laboratoria”, Tauron = „TAURON Sprzedaż”.
        Dwie różne sprawy o pasującej nazwie to wątpliwość, więc żadna."""
        if (c := self.of_firm(name, when)) and when - c.last <= ACTIVE:
            return c
        mine = _name_words(name)

        def same(other: tuple[str, ...]) -> bool:
            short, long = sorted((mine, other), key=len)
            return bool(short) and len(short[0]) >= 4 and short[0] not in GENERIC | self.common and all(map(same_word, short, long))

        # artykuł ze środka sprawy, który Google News podało z opóźnieniem, też do niej należy
        found = [c for c in self.all.values() if c.first - SAME_WAVE <= when <= c.last + ACTIVE and any(same(_name_words(f)) for f in c.forms)]
        return found[0] if len(found) == 1 else None

    def told_by(self, name: str, when: datetime) -> Case | None:
        """Bieżąca sprawa, w której pod inną marką chodzi o tę firmę: „Cyberatak na właściciela Netto” z opisem zaczynającym się
        od „Salling Group potwierdziła…” mówi, że Salling Group to sprawa Netto. Samo wspomnienie firmy w artykule nie wystarcza."""
        words = _name_words(name)
        if not words or len(words[0]) < 4:
            return None

        def owner(x: Item) -> bool:
            first = {fold(w) for w, *_ in _capitals(re.split(r"(?<=[.!?])\s", clip(body(x.summary or "")))[0][:160])}
            return bool(owned(x.title[:300])) and all(any(same_word(n, f) for f in first) for n in words)

        hits = [c for c in self.all.values() if c.forms and -SAME_WAVE <= when - c.last <= ACTIVE and any(map(owner, c.items))]
        return hits[0] if len(hits) == 1 else None

    def beside(self, name: str, case: Case) -> bool:
        """Czy firma pada w artykułach tej sprawy. Dla tytułu o kilku firmach naraz: „Wyciek z Yotpo uderza w klientów IKEA i Casio”."""
        words = _name_words(name)
        seen = {fold(w) for x in case.items for w, *_ in _capitals(facts_of(x))}
        return bool(words) and all(any(same_word(n, f) for f in seen) for n in words)

    # ── reguły zamiast AI ──

    def strangers(self, title: str, known: list[Case], ok: set[str] = frozenset()) -> bool:
        """Czy w tytule jest nazwa, której nie znamy: „Nie tylko Orlen. Tauron potwierdza cyberatak”. ok: słowa sprawdzone inaczej."""
        victims = {w for v in self.victims for w in v}
        mine = {n for c in known for f in c.forms for n in (*_name_words(f), fold(f))}
        plain = _plain()
        domains = {fold(title[a:b]) for *_, a, b, _ in _domains(title)}
        # „Załoga schroniska apeluje”: pierwsze słowo zdania opisuje ofiarę, której rodzaj stoi zaraz po nim małą literą
        sorts = {n for n in mine if stem(n) in _SORT}
        staff = {fold(m[1]) for m in _STAFF.finditer(title) if any(same_word(n, fold(m[2])) for n in sorts)}
        for w, start, _ in _capitals(title):
            f = fold(w)
            # „Drastyczny wzrost…”: zwykłe słowo na początku zdania, z listy albo znane w innej odmianie
            if start and f not in victims and (stem(f) in self.stems or f in STARTS or f in staff or _PLAIN_FORM.search(w.lower())):
                continue
            if f in ok or w.isdigit() or len(f) < 3 or (f in self.common and f not in domains) or stem(f) in plain or _COMMON.match(f):
                continue
            if any(same_word(n, f) for n in mine) or (w.isupper() and w in {x for c in known for y in c.forms for x in _initials(y)}):
                continue
            if any(f in {fold(p) for p in run.split()} and _initials(run) & {x for c in known for x in c.forms}
                   for run in _RUN.findall(title)):
                continue            # słowo z pełnej nazwy znanej ze skrótu
            return True
        return False

    def _mayor_words(self, title: str, found: list[Case]) -> set[str]:
        """Słowa tytułu, które są nazwiskiem prezydenta miasta znanego z artykułów tych spraw, a nie nazwą innej ofiary."""
        known = {n for c in found for x in c.items for n in mayors(facts_of(x))} - {w for v in self.victims for w in v}
        return {f for w in _WORD.findall(title) if w[0].isupper() and any(same_word(n, f := fold(w)) for n in known)} if known else set()

    def foreign(self, title: str, found: list[Case], by_ai: bool = False) -> bool:
        """Jak strangers(), ale miasto znane z tych spraw nie jest obcą nazwą: „Niepokojący komunikat z Krakowa”.
        by_ai: sprawę wskazało AI i nie znalazło we wpisie nazwy ofiary, więc słowo, które tylko zaczyna zdanie, też nią nie jest."""
        where = {p for c in found for t in [*(facts_of(x) for x in c.items), *c.forms] for p in places(t)}
        # „w Finlandii i Estonii”: drugi kraj obok znanego to dalej to samo miejsce
        if by_ai and places(title) & where & COUNTRIES:
            where |= COUNTRIES
        return self.strangers(title, found, place_words(title, where) | self._mayor_words(title, found) | (_openings(title) if by_ai else set()))

    def other_victim(self, title: str, case: Case) -> bool:
        """Tytuł mówi o ofierze innego rodzaju niż sprawa: „popularna sieć sklepów” to nie restauracje, „parafie” to nie urząd miasta.
        Gdy wpisy sprawy nie mówią, czym zajmuje się ofiara, przeszkadza tylko rodzaj rzadki."""
        mine, theirs = kinds(title), case.victim_kinds
        return not mine & theirs and bool(mine & RARE_KINDS or mine and theirs)

    def new_event(self, i: Item, case: Case, lead: str = "") -> bool:
        """Czy znana firma ma drugie, inne zdarzenie, choć tytuł nie mówi „kolejny”: po wycieku danych ktoś ukradł jej pieniądze.
        W pierwszych dwóch dniach to jeszcze ta sama fala doniesień."""
        return (i.published_dt - case.first > SAME_WAVE and bool(LOOT.search(text_of(i, lead)))
                and not any(x.id != i.id and LOOT.search(text_of(x)) for x in case.items))

    def may_join(self, i: Item, case: Case, by_ai: bool = False) -> bool:
        """Czy wpis bez nazwy ofiary może dołączyć do sprawy, którą wskazało AI (radar/judge.py). Obca nazwa w tytule przeszkadza,
        chyba że inna nazwa z tytułu padła już w artykułach tej sprawy: „właściciel Przelewy24 i Nets” to Nexi."""
        title, when = i.title[:300], i.published_dt
        if not any(x.id != i.id and abs(when - x.published_dt) <= SAME_COUNT for x in case.items):
            return False
        if (another_event(title) and when - case.first > SAME_WAVE or PENALTY.search(title)
                or kinds(title) - case.victim_kinds or self.other_victim(title, case) or self.new_event(i, case)):
            return False
        if self._elsewhere(i, case):
            return False
        if not self.foreign(title, [case], by_ai):
            return True
        theirs = {fold(w) for x in case.items if x.id != i.id for w in _WORD.findall(facts_of(x))}
        names = _proper(title)
        # „Kanadyjczyków” i „w Kanadzie”: ten sam początek słowa
        met = [n for n in names if any(same_word(n, w) or len(n) >= 5 and n[:5] == w[:5] for w in theirs)]
        return bool(met) and 2 * len(met) >= len(names)

    def rule(self, i: Item) -> list[Case] | None:
        """Dalszy ciąg bez pytania AI: tytuł wymienia tylko znane, bieżące sprawy. None = niech oceni AI."""
        t = i.title[:300]
        if another_event(t) or PENALTY.search(t) or not _EVENT.search(t):
            return None
        when = i.published_dt
        hits = self.named(t, when, ACTIVE)
        if not hits or self.strangers(t, hits) or any(self.new_event(i, c) for c in hits):
            return None
        # rodzaj danych, którego sprawa jeszcze nie ma: albo nowy fakt do zapisania, albo druga wpadka
        if {k for k, rx in EVIDENCE.items() if rx.search(text_of(i))} - {k for c in hits for k in c.kinds}:
            return None
        return hits

    def same_penalty(self, i: Item) -> Case | None:
        """Bieżąca sprawa kary o tej samej kwocie (do 1%), gdy pasuje dokładnie jedna, a tytuł nie ma obcej nazwy."""
        text = f"{i.title[:300]} {clip(i.summary)}"
        if not PENALTY.search(text) or not (mine := amounts(text)):
            return None
        hits = [c for c in self.all.values() if c.typ == "kara" and -SAME_WAVE <= i.published_dt - c.last <= ACTIVE
                and i.id != c.key and any(cur == k and abs(a - b) <= 0.01 * b for x in c.items if x.id != i.id
                                          for b, k in amounts(f"{x.title[:300]} . {clip(x.summary)}") for a, cur in mine)]
        return hits[0] if len(hits) == 1 and not self.strangers(i.title[:300], hits) else None

    def same_count(self, i: Item) -> Case | None:
        """Bieżąca sprawa z tą samą charakterystyczną liczbą i rzeczownikiem („1700 restauracji”), gdy pasuje dokładnie jedna.
        Dla wpisu bez obcej nazwy w tytule i bez słów „kolejny”, „drugi”; wynik to zawsze „prawdopodobnie ta sprawa”."""
        t = i.title[:300]
        if another_event(t) or PENALTY.search(t) or not _EVENT.search(t) or not (mine := counts(f"{t} . {clip(i.summary)}")):
            return None
        hits = [c for c in self.all.values() if any(abs(i.published_dt - x.published_dt) <= SAME_COUNT and x.id != i.id
                and mine & counts(f"{x.title[:300]} . {clip(x.summary)}") for x in c.items)]
        return hits[0] if len(hits) == 1 and not self.strangers(t, hits) else None

    def _special(self, text: str) -> set[str]:
        """Nazwy własne poza początkiem zdania i poza miejscami: usługi, aplikacje, dostawcy („mKraków”, „Yotpo”)."""
        return {stem(f) for f in _proper(text) if f not in self.common}

    def _shared(self, i: Item, c: Case, text: str) -> tuple[bool, int, set[str]]:
        """(ten sam urząd miasta?, ile rodzajów cech się zgadza, wspólne miejsca). Liczą się tylko wpisy sprawy z tych samych dni."""
        near = [x for x in c.items if x.id != i.id and abs(i.published_dt - x.published_dt) <= SAME_TRAITS]
        if not near:
            return False, 0, set()
        theirs = [*(facts_of(x) for x in near), *c.forms]       # osobno, bo wtedy każdy tekst rozbieramy tylko raz
        where = places(text) & set().union(*map(places, theirs))
        n = (bool(where) + bool(_values(text) & set().union(*map(_values, theirs)))
             + bool((mine := self._special(text)) and mine & set().union(*map(self._special, theirs))))
        return bool((mine := offices(text)) and mine & set().union(*map(offices, theirs))), n, where

    @staticmethod
    def _elsewhere(i: Item, c: Case) -> bool:
        """Wpis mówi o innym miejscu niż wszystkie artykuły sprawy: firmy „w Chinach” to nie sprawa z Włoch."""
        where = places(facts_of(i))
        return bool(where) and not where & {p for x in c.items if x.id != i.id for p in places(facts_of(x))}

    def _same_phrase(self, i: Item, c: Case) -> bool:
        """Rzadki zwrot z tytułu („zapisy rozmów”), który padł tylko w tej sprawie. Oba słowa muszą być niecodzienne: zwykłe to
        te, które powtarzają się w wielu sprawach radaru. Opis się nie liczy, bo powtarza zdania z innych komunikatów."""
        mine, limit = phrases(i.title[:300]), max(RARE, len(self.all) // 20)
        near = {p for x in c.items if x.id != i.id and abs(i.published_dt - x.published_dt) <= SAME_TRAITS for p in phrases(facts_of(x))}
        return any(self._uses.get(p, set()) <= {c.key, i.id} and all(len(self._uses.get(w, ())) <= limit for w in p) for p in mine & near)

    def same_traits(self, i: Item) -> Case | None:
        """Sprawa z ostatnich dni, którą wpis bez nazwy ofiary wskazuje cechami: ten sam urząd miasta („krakowski magistrat”),
        co najmniej dwie z trzech (miejsce, charakterystyczna liczba, nazwa usługi), rzadki zwrot albo opis ofiary, który pasuje
        tylko do niej („parafie”, „szpital w Siedlcach”). Samo miasto nie wystarcza.

        Wynik to zawsze „prawdopodobnie”. Wpis zostaje osobno, gdy pasują dwie sprawy, tytuł zapowiada coś nowego, wymienia
        obcą nazwę lub inne miejsce albo mowa o ofierze innego rodzaju (szpital, a nie urząd)."""
        title, text = i.title[:300], facts_of(i)
        if another_event(title) or PENALTY.search(title) or not _EVENT.search(text):
            return None
        hits = []
        for c in self.all.values():
            if not any(x.id != i.id and abs(i.published_dt - x.published_dt) <= SAME_TRAITS for x in c.items):
                continue
            office, n, where = self._shared(i, c, text)
            theirs = c.victim_kinds
            if ((office or n >= 2 or self._same_phrase(i, c) and not self._elsewhere(i, c) or same_victim(title, theirs, where))
                    and (not (new := places(title) - where) or where and new <= COUNTRIES) and kinds(text) <= theirs):
                hits.append(c)
        # sprawa z nazwą wygrywa z osobnymi wpisami bez nazwy, które opisują to samo i same czekają na dołączenie
        hits = [c for c in hits if c.forms] or hits
        return hits[0] if len(hits) == 1 and not self.strangers(title, hits, place_words(title) | self._mayor_words(title, hits)) else None

    def same_outlet(self, i: Item) -> Case | None:
        """Ten sam artykuł pod innym tytułem: serwis i Google News podały go w tej samej minucie. Gdy oba wpisy są z Google News
        (redakcja zmieniła tytuł), także ofiara musi być opisana tak samo („znaną markę” i „znana marka odzieżowa”), bo niektóre
        serwisy publikują kilka różnych artykułów naraz. Tylko wpis bez obcej nazwy."""
        def pair(x: Item) -> bool:
            return (x.id != i.id and abs(x.published_dt - i.published_dt) <= SAME_MINUTE and bool(o := _outlet(i)) and o == _outlet(x)
                    and (_from_google(x) != _from_google(i) or _from_google(i) and _alike(x.title[:300], i.title[:300])))
        hits = [c for c in self.all.values() if any(pair(x) for x in c.items)]
        return hits[0] if len(hits) == 1 and _EVENT.search(i.title[:300]) and self.may_join(i, hits[0]) else None

    def _brand_case(self, i: Item, brand: str, linked: bool) -> Case | None:
        """Jedyna sprawa innej firmy, w której tytułach marka padła w ostatnich dniach. linked: artykuły sprawy muszą mówić,
        że ta firma jest jej właścicielem („Do włoskiej grupy należą Przelewy24”)."""
        def says(x: Item) -> bool:
            if x.id == i.id or abs(i.published_dt - x.published_dt) > SAME_COUNT:
                return False
            if linked:
                return any(same_word(brand, fold(n)) for n in owned(facts_of(x)))
            return any(w[0].isupper() and same_word(brand, fold(w)) for w in _WORD.findall(x.title[:300]))
        hits = [c for c in self.all.values() if c.firm and not any(same_word(brand, w) for f in c.forms for w in _name_words(f))
                and any(map(says, c.items))]
        return hits[0] if len(hits) == 1 and self.may_join(i, hits[0]) else None

    def same_owner(self, i: Item) -> Case | None:
        """Wpis o marce, gdy ofiarą jest jej właściciel: „Cyberatak na właściciela Przelewy24”, „Wyciekły kody CVV. Co z klientami
        Przelewy24?” to sprawa Nexi. „Cyberatak na Przelewy24” zostaje osobno, bo to może być nowy atak na samą markę."""
        title = i.title[:300]
        if not _EVENT.search(title):
            return None
        if names := owned(title):
            return self._brand_case(i, fold(names[0]), False)
        if not another_event(title) and (m := _WHAT_ABOUT.search(title)) and (m[1][0].isupper() or m[1][0].isdigit()):
            brand = fold(m[1].rstrip(".-&"))
            if sum(same_word(brand, fold(w)) for w in _WORD.findall(title)) == 1:      # „Atak na X. Co z klientami X?”: ofiarą jest X
                return self._brand_case(i, brand, True)
        return None

    def same_detail(self, i: Item) -> Case | None:
        """„Cyberatak na giganta płatności. Wyciekły kody CVV”: ofiarę opisuje branża, a skrót z tytułu (CVV) powtarza się w tych
        dniach w tytułach co najmniej trzech artykułów tylko jednej sprawy. Branża też musi się zgadzać, bo ten sam rodzaj danych
        mógł wyciec komuś innemu („kody CVV ze znanego sklepu”)."""
        title = i.title[:300]
        trade = {fold(m[1])[:5] for m in _GIANT.finditer(title)}
        mine = {w for w in _ACRONYM.findall(title) if w not in _USUAL}
        if not trade or not mine or another_event(title) or PENALTY.search(title):
            return None
        near = {c.key: [x for x in c.items if x.id != i.id and abs(i.published_dt - x.published_dt) <= SAME_TRAITS] for c in self.all.values()}
        used = {k: Counter(w for x in xs for w in mine & set(_ACRONYM.findall(x.title[:300]))) for k, xs in near.items()}
        hits = [self.all[k] for k, n in used.items() if n]
        if len(hits) != 1 or not hits[0].forms or max(used[hits[0].key].values()) < 3 or self.strangers(title, hits):
            return None
        c = hits[0]         # początek słowa, bo „płatności” i „kart płatniczych” to ta sama branża
        same_trade = trade <= {fold(w)[:5] for x in near[c.key] for w in _WORD.findall(facts_of(x))}
        return c if same_trade and not self._elsewhere(i, c) and kinds(facts_of(i)) <= c.victim_kinds else None

    def same_trade(self, i: Item) -> Case | None:
        """„Wyciek danych z firmy pożyczkowej”: ofiarę opisuje rzadka branża, a w tych dniach tak samo pisały o niej co najmniej dwa
        tytuły jednej sprawy z nazwą i żadna inna sprawa. Branże, w których atak jest co kilka dni (energetyka, ubezpieczyciele,
        kurierzy z radar/traits.py), nie wystarczą."""
        title = i.title[:300]
        trade = {fold(m[1]) for m in _TRADE.finditer(title)}
        if len(trade) != 1 or kinds(title) - RARE_KINDS or another_event(title) or PENALTY.search(title) or not _EVENT.search(title):
            return None
        word = next(iter(trade))
        near = {c.key: [x for x in c.items if x.id != i.id and abs(i.published_dt - x.published_dt) <= SAME_TRAITS] for c in self.all.values()}
        hits = [self.all[k] for k, xs in near.items() if any(fold(w).startswith(word) for x in xs for w in _WORD.findall(facts_of(x)))]
        if len(hits) != 1 or not hits[0].forms or sum(word in {fold(m[1]) for m in _TRADE.finditer(x.title[:300])} for x in near[hits[0].key]) < 2:
            return None
        return hits[0] if self.may_join(i, hits[0]) else None

    def same_story(self, i: Item) -> Case | None:
        """Wszystkie reguły dla wpisu bez nazwy ofiary; wynik to zawsze „prawdopodobnie”."""
        return self.same_count(i) or self.same_traits(i) or self.same_text(i) or self.same_outlet(i) or self.same_owner(i) or self.same_detail(i) or self.same_name(i) or self.same_site(i) or self.same_trade(i)

    def same_site(self, i: Item) -> Case | None:
        """Komunikat na stronie samej ofiary, podany przez agregator: „Unauthorized exfiltration…” z blog.google to sprawa Google."""
        if not (names := site_names(i)) or not _STATEMENT.search(f"{i.title[:300]} {i.extra.get('orig_title') or ''}"):
            return None
        hits = [c for c in self.all.values() if c.key != i.id and any("".join(_name_words(f)) in names for f in c.forms)
                and abs(i.published_dt - c.first) <= SAME_COUNT]
        return hits[0] if len(hits) == 1 and self.may_join(i, hits[0], by_ai=True) else None

    def same_text(self, i: Item) -> Case | None:
        """Ten sam opis zdarzenia innymi słowami: to samo miejsce i co najmniej SAME_WORDS wspólnych, niecodziennych słów
        („rachunki rozliczeniowe ponad 50 firm płatniczych w Chinach, kilka milionów juanów”). Tylko wpisy z prawdziwym opisem."""
        title, mine = i.title[:300], _content(facts_of(i))
        where = places(facts_of(i))
        if not where or not clip(i.summary) or another_event(title) or PENALTY.search(title) or not _EVENT.search(facts_of(i)):
            return None
        hits = []
        for c in self.all.values():
            near = [x for x in c.items if x.id != i.id and abs(i.published_dt - x.published_dt) <= SAME_TRAITS and clip(x.summary)]
            rare = [w for w in mine if len(self._seen.get(w, set()) - {i.id}) <= RARE]
            if any(where & places(facts_of(x)) and len(_content(facts_of(x)).intersection(rare)) >= SAME_WORDS for x in near):
                hits.append(c)
        return hits[0] if len(hits) == 1 and self.may_join(i, hits[0]) else None

    # ── podpowiedzi dla AI ──

    def similar(self, i: Item, lead: str = "", limit: int = 3) -> list[Case]:
        """Sprawy, które ten wpis może kontynuować: najpierw wymienione z nazwy, potem najbardziej podobne z 14 dni."""
        when, text = i.published_dt, text_of(i, lead)
        out = self.named(text, when)[:limit]
        live = [c for c in self.all.values() if c not in out and -SAME_WAVE <= when - c.last <= ACTIVE]
        if len(out) >= limit or not live:
            return out
        docs = {c.key: {stem(fold(w)) for x in c.items[:3] + c.items[-5:] for w in _WORD.findall(text_of(x)) if len(w) > 3} for c in live}
        df = Counter(w for d in docs.values() for w in d)
        mine = {stem(fold(w)) for w in _WORD.findall(text) if len(w) > 3}

        facts = facts_of(i)
        traits = {c.key: 2 if office or same_victim(i.title[:300], c.victim_kinds, where) else n
                  for c in live for office, n, where in [self._shared(i, c, facts)]}

        def score(c: Case) -> float:
            fresh = sum(abs(when - x.published_dt) <= SAME_WAVE for x in c.items)
            return (sum(math.log(1 + len(live) / df[w]) for w in mine & docs[c.key]) / math.sqrt(4 + len(docs[c.key]))
                    + 0.5 * math.log1p(fresh) + 1.5 * traits.get(c.key, 0))
        return out + sorted(live, key=lambda c: (-score(c), c.key))[:limit - len(out)]


# miejsca, ludzie i skróty z tytułów, które nie są poszkodowaną firmą
PLACES = ("Polska", "Polacy", "Polak", "Polskie", "Rosja", "Rosjanie", "Litwa", "Czechy", "Słowacja", "Europa", "Ukraina", "Gawkowski", "Tusk",
          "Siemoniak", "Balczun", "Fąfara", "Standerski", "Skarb", "RODO", "PESEL", "NIP", "CVV", "MAP", "BIP", "MRiT", "MSWiA", "KNF", "PAP",
          "Biznes", "Internet", "Google", "Portugalia", "Niemcy", "Francja", "Hiszpania", "Włochy", "Szwajcaria", "Belgia", "Korea",
          "Gwardię", "Gwardii", "Gwardią", "Narodową", "Narodowej")     # Gwardia Narodowa pomaga ofierze

# święta: „W Wigilię zaatakowali strony parafii” mówi kiedy, a nie kogo
HOLIDAYS = ("Wigilia", "Wigilię", "Wigilii", "Boże", "Bożego", "Narodzenie", "Wielkanoc", "Sylwester", "Sylwestra")

# formy, których nie mają nazwy firm: „Wprowadzono…”, „Niepokojący…”, „Wyjaśniamy…”, „Zamawiałeś…”, „Twierdzą…”, „Miejskie…”
_PLAIN_FORM = re.compile(r"(ono|[iw]ano|ąc(y|a|e|ych|ego)|[aei]my|(dz|cz|sz|aj|uj|ej)ą|ł(eś|aś)|[sc]ki(e|ch))$")

# zwykłe słowa, od których zaczynają się tytuły i drugie zdania (po fold); przejrzane ręcznie na 517 tytułach z 2026-12-22
STARTS = frozenset("""
algorytm beda spolka spolki bezplatne brytyjski chinska dodatkowe donald dotyczyl drastyczny duzy eksperci ekspert ekspertka final gigant
gigantyczny gielda grozny ile imiona klienci kolejni lawina lawinowy lepiej lekarz listonosze mam mamy masz ministerstwo mozesz
mozliwy nadchodzi nagrywal najnowsze najpierw najpowazniejsze nasilaja nastepstwo niemal nieoficjalnie nieudzielanie
niezidentyfikowane nieznana nowosci odwolano ogromny pelne pendrive phishing pierwsza piloci pobrano podano pojawila policja polscy
poszkodowani powazne powazny pozyskiwanie prezes przedstawiciele przedszkole przejelismy przeprowadzono przez publikacja rafineria
recepty rekomendacje rekordowa rekrutacja resort rzad sasiad sezon smartfony spodziewaj sprawozdanie stacje ucierpieli ujawniam
uwaga uwazaj uzupelnienie weto wicemarszalek wiele wielki wraca wykradziono wykryto wyslal wyslales zagrozone zapobieganie zarzad
zawieszono zazadano zhakowano zlekcewazyl znana znany
administracja adwokat afera akcja akcje aktualizacja alarm alarmujace alert apel awaria baza bedzie burmistrz chaos chca chce chodzi coraz czesc
dane dlatego dopiero doradca doszlo dramat dwa dyrekcja dyrektor dyrektorka dzialanie dziesiatki dzis dzisiaj efekt fala
fatalne glosna glosny gmina grozi grozba groznie grupa historia ilu informacja informacje informatycy instytucja internauci jakie jeden jedna jest
kilka kilkadziesiat kilkaset kiedy klopoty kogo kolejka komunikat koniec konsekwencje kto ktos ktore kulisy ludzie mail maile
mieszkancy mieszkanka mieszkaniec miliony milion minister mnostwo naruszenie naukowcy niebezpieczna niebezpieczny niepokojaca niepokojace niestety niewiarygodne
nocny nowe nowa nowy obywatele od odeszla ofiara ofiary ogromna ogromne ogromny olbrzymi operator organizacja osrodek oszust oszusci
oto pacjenci pacjent paraliz pasazerowie pelnomocnik pieniadze pilna pilne pilny placowka plaga po podejrzany podatnicy popularna popularne popularny portal
potezna potezne potezny potwierdza potwierdzili pracownicy pracownik prezydent problem problemy prokurator prokuratura przelom przerwa przestepcy przez
rachunki radna radni radny raport ratusz rodzice rosyjscy ruszylo sa samorzad seria setki siec skandal skargi skutki slady sledczy sledztwo sluzby specjalisci sprawa sprawca
sprawcy sprawdz straty strona strony studenci szef szokujace szkola szpital szyfrowanie szwajcarski takie telefon to tragedia trwa trwaja trzy
tysiace urzad urzednicy urzednik ustalono uzytkownicy wazna wazne wazny we wedlug wiadomo wiadomosc wigilijny wladze wlasciciel wojewoda wojt wrazliwe wniosek wprowadzono
wszystko wstrzasajace wstydliwe wyciekly wyjasniamy wystarczyl za zabezpieczenia zaatakowano zablokowano zagrozenie zaklad zamawiales zamieszanie zaskakujace zawiadomienie zdjecia zle zniknely zobacz
""".split())

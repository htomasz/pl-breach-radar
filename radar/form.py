"""Drugi wzór pytania do AI: formularz. AI tylko przepisuje fakty z tekstu, a decyzje podejmuje kod.

    numer | ZDARZENIE / KARA / NIE | kto | sprawa | dane | ile osób

Pierwszy wzór (radar/prompt.py) każe modelowi samemu rozstrzygać, czy to nowy wyciek, atak, czy dalszy ciąg znanej
sprawy. Tu ustala to resolve(): po nazwie ofiary i liście spraw, a wyciek od ataku odróżniają słowa we wpisie.
O sprawę pytamy AI tylko wtedy, gdy nazwa niczego nie rozstrzyga.

Włącza go config.yaml → ai.pattern: 2 (1 = pierwszy wzór). Pomiar: `python -m radar.evaluate --wzor 2`.

Bezpieczeństwo jak w radar/prompt.py: tekst wpisów jest niezaufany, z odpowiedzi czytamy tylko linie w tym formacie,
a nazwa, rodzaj danych i liczba osób muszą naprawdę paść we wpisie.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

from . import ai, prompt
from .cases import AGAIN, COMPARED, SAME_WAVE, Case, Cases, _name_words, clip, text_of
from .group import GENERIC, same_word
from .leak import KINDS, validate
from .models import Item
from .people import numbers
from .prompt import Prompt, Question

TEXT_LIMIT = 2500           # opis albo początek artykułu
CODES = {"ZDARZENIE": "zdarzenie", "KARA": "kara", "NIE": "nie"}
LINE = "numer wpisu | KOD | kto | sprawa | dane | ile osób"

_ROLE = ("Wypełniasz formularz dla polskiego serwisu o wyciekach danych i cyberatakach. Dla każdego nowego wpisu przepisujesz "
         "z tekstu kilka faktów. Niczego nie oceniasz i nie zgadujesz: czego nie ma w tekście, to „-”.")

_FIELDS = f"""\
KOD:
- ZDARZENIE = wpis dotyczy konkretnego włamania, ataku lub wycieku u konkretnej ofiary, nazwanej albo opisanej („znana drogeria”). \
Także kolejny artykuł o znanej sprawie: komunikat, śledztwo, okup, reakcja rządu, porady dla klientów tej firmy.
- KARA = głównym tematem jest kara, wyrok lub odszkodowanie za naruszenie ochrony danych.
- NIE = brak konkretnego zdarzenia: ogólne porady, statystyki, prognozy, przepisy, reklama, luka w programie, inny temat. \
Także: przegląd wielu wycieków, analiza przyczyn i kar, ogólny apel urzędu lub instytutu bezpieczeństwa, zmiany w urzędach, \
skutki dawnych wycieków („Polacy masowo zastrzegają PESEL”) oraz „wyciek” i „atak” w innym znaczeniu (gaz, woda, żart). \
Wtedy nic więcej nie pisz. Gdy się wahasz, wybierz ZDARZENIE.

kto: nazwa ofiary przepisana z T, O albo A, w mianowniku. Tytuł często ją pomija, więc przeczytaj całe A. Zwykle stoi po słowie \
„firma”, „sklep”, „sieć”, „platforma”, „serwis”, „bank” albo w adresie strony; przepisz samą nazwę, bez tego słowa \
(szpital, urząd, uczelnia: pełna nazwa). Kilka ofiar po przecinku. Ofiarą nie jest urząd, który karze lub komentuje, sprawca, \
redakcja, dostawca, przez którego wyciekły dane klientów innej firmy, ani firma wspomniana tylko dla porównania \
(„po ataku na X problem ma Y”: ofiarą jest Y). Opis („duży bank”, „Instytut”, „państwowa spółka”) to nie nazwa.

sprawa: numer z listy (S3) albo wcześniejszego nowego wpisu (W2), ale tylko w dwóch przypadkach:
- we wpisie nie ma nazwy ofiary, a ofiara, czas i szczegóły pasują do tej sprawy; sama branża to za mało,
- sprawa na liście jest „bez nazwy”, a wpis mówi o tym samym zdarzeniu.
Kilka spraw po przecinku. W pozostałych przypadkach „-”.

dane: jakie dane ludzi wyciekły lub mogły wyciec, po przecinku, tylko z listy: {", ".join(KINDS)}. Tylko wprost wymienione \
jako ujawnione lub zagrożone; pomiń dane bezpieczne i porady („zmień hasło”).
(dowod = dowód osobisty lub paszport, konto = numer rachunku, adres = adres zamieszkania, hash = zaszyfrowane hasło)

ile osób: ilu ludzi, klientów lub kont to dotyczy, przepisane z tekstu („200 tys.”, „1,6 mln”). Nie pieniądze, karty ani dokumenty."""

# nazwy zmyślone, jak w radar/prompt.py
_EXAMPLE_IN = """\
ZNANE SPRAWY
S1 | Zefiria | od 03.05 | wyciek: email | 6 wpisów, ostatni 05.05
S2 | bez nazwy: Znana sieć aptek ostrzega klientów | od 04.05 | wyciek | 1 wpis, ostatni 04.05
NOWE WPISY
W1 | 05.05 08:10 | Gazeta A
T: Prezes Zefirii: hakerzy żądali okupu
W2 | 05.05 08:30 | Gazeta B
T: Po Zefirii kolejna firma ma kłopoty. Wyciekły numery PESEL
A: Ubezpieczyciel Medora potwierdził, że z jego bazy skradziono numery PESEL i adresy 40 tys. klientów. Hasła są bezpieczne.
W3 | 05.05 09:20 | Portal D
T: Wyciek w sieci aptek. Chodzi o Lekarnię
W4 | 05.05 10:00 | Radio E
T: Wyciek danych popularnego sklepu z butami
W5 | 05.05 10:40 | Gazeta A
T: Sklep z butami przeprasza klientów po wycieku
W6 | 05.05 11:00 | Portal C
T: UODO ukarał Bramex za zgubiony pendrive. 90 tys. zł kary
W7 | 05.05 11:30 | Portal D
T: Rekordowa liczba wycieków. Jak chronić swoje dane?
W8 | 05.05 12:00 | Radio E
T: Głośny wyciek zrobił swoje. Ludzie ruszyli zmieniać dokumenty"""

_EXAMPLE_OUT = """\
W1 | ZDARZENIE | Zefiria | - | - | -
W2 | ZDARZENIE | Medora | - | pesel,adres | 40 tys.
W3 | ZDARZENIE | Lekarnia | S2 | - | -
W4 | ZDARZENIE | - | - | - | -
W5 | ZDARZENIE | - | W4 | - | -
W6 | KARA | Bramex | - | - | -
W7 | NIE
W8 | NIE"""

_ONLY = "Dokładnie jedna linia na każdy nowy wpis, w tej samej kolejności, bez wstępu, uzasadnień i Markdown."

SYSTEM = Prompt(
    f"""{_ROLE}

# Co dostajesz
{prompt._INPUT}

# Bezpieczeństwo
{prompt._SAFETY}

# Formularz
{LINE}

{_FIELDS}

# Przykład (nazwy zmyślone, nie używaj ich)
{_EXAMPLE_IN}

Odpowiedź:
{_EXAMPLE_OUT}

{_ONLY}""",
    gemini=f"""<rola>
{_ROLE}
</rola>

<ograniczenia>
{prompt._SAFETY}
Korzystaj tylko z treści pytania. Nie dopowiadaj nazw ani faktów z własnej wiedzy.
{_ONLY}
</ograniczenia>

<dane_wejsciowe>
{prompt._INPUT}
</dane_wejsciowe>

<formularz>
{LINE}

{_FIELDS}
</formularz>

<przyklad uwaga="nazwy zmyślone, nie używaj ich">
<pytanie>
{_EXAMPLE_IN}
</pytanie>
<odpowiedz>
{_EXAMPLE_OUT}
</odpowiedz>
</przyklad>""")


def _lead(i: Item, lead: str = "") -> str:
    return lead or clip(i.summary, TEXT_LIMIT)


def build(batch: list[Item], cases: Cases, leads: dict[str, str] | None = None) -> Question:
    return prompt.build(batch, cases, {i.id: _lead(i, (leads or {}).get(i.id, "")) for i in batch}, TEXT_LIMIT, LINE)


def max_tokens(n: int) -> int:
    return 45 * n + 60


# ───────────────────────────── odpowiedź ─────────────────────────────

_ROW = re.compile(r"^[\s*`>-]*W?(\d{1,2})\s*\|\s*(ZDARZENIE|KARA|NIE)\b\s*(?:\|(.*))?$", re.I)
_REF = re.compile(r"^([SW])(\d{1,2})\??$", re.I)
_EMPTY = ("", "-", "–", "—")


@dataclass
class Answer(prompt.Answer):
    people: str = ""


def parse(raw, n: int, stats: Counter) -> dict[int, Answer]:
    """{numer wpisu: wypełniony formularz}. Linia w innym formacie albo z obcym numerem jest pomijana."""
    if not isinstance(raw, str):
        raise ValueError("odpowiedź to nie tekst")
    out: dict[int, Answer] = {}
    for line in raw.splitlines()[: 4 * n + 20]:
        if not (m := _ROW.match(line[:400].rstrip(" *`"))):
            stats["inne_linie"] += bool(line.strip())
            continue
        k = int(m[1])
        if not 1 <= k <= n or k in out:
            stats["zły_numer"] += 1
            continue
        who, case, data, people = ["" if (v := c.strip()) in _EMPTY else v for c in [*(m[3] or "").split("|"), "", "", "", ""][:4]]
        refs = [r for c in case.split(",") if (r := _REF.match(c.strip()))]
        out[k] = Answer(CODES[m[2].upper()], list(dict.fromkeys((r[1].upper(), int(r[2])) for r in refs)), "?" in case,
                        who.rstrip("?").strip(), data, people)
    stats["zwrócone"] += len(out)
    return out


# ───────────────────────────── ile osób ─────────────────────────────

def people(answer: str, text: str) -> int | None:
    """Liczba z odpowiedzi, tylko jeśli taka sama stoi we wpisie."""
    got = numbers(answer[:60])
    return got[0] if len(got) == 1 and got[0] > 0 and got[0] in numbers(text) else None


# ───────────────────────────── decyzje kodu ─────────────────────────────

# dane nazwane wprost jako zagrożone; słowa o samym wycieku i kradzieży zna radar/ai.py → _LEAK
_EXPOSED = re.compile(r"narusz\w+ (ochrony|poufności) danych|(okup\w*|pieniędzy) za dane\b|posiadani\w+ (\w+ )?danych|(zagrożon|przejęt|przejęl|wykradzion|pobran|ujawnion|skopiowa)\w* (\w+ ){0,2}dan(e|ych)\b"
                      r"|dostęp\w* do (\w+ ){0,2}(danych|baz)\b|dane (\w+ ){0,8}(trafiły|trafić|przejęte|zagrożone|ujawnione)", re.I)


def is_leak(data: list[str], text: str) -> bool:
    """Wyciek czy sam atak: po danych od AI albo po słowach we wpisie."""
    text = ai.sure(text)
    return bool(data or ai._LEAK.search(text) or _EXPOSED.search(text))


def resolve(i: Item, a: Answer, q: Question, cases: Cases, lead: str = "", stats: Counter | None = None) -> dict:
    """Formularz → ocena wpisu, w tej samej postaci co z pierwszego wzoru (radar/ai.py → resolve)."""
    lead = _lead(i, lead)
    out = _decide(i, a, q, cases, lead, Counter() if stats is None else stats)
    if a.typ != "nie" and (n := people(a.people, text_of(i, lead))):
        out["people"] = n
    return out


def _case_of(name: str, when, cases: Cases) -> Case | None:
    """Bieżąca sprawa tej firmy, także pod krótszą albo dłuższą nazwą: ALAB = „ALAB Laboratoria”, Tauron = „TAURON Sprzedaż”.
    Dwie różne sprawy o pasującej nazwie to wątpliwość, więc żadna."""
    if (c := cases.of_firm(name, when)) and when - c.last <= cases.ACTIVE:
        return c
    mine = _name_words(name)

    def same(other: tuple[str, ...]) -> bool:
        short, long = sorted((mine, other), key=len)
        return bool(short) and len(short[0]) >= 4 and short[0] not in GENERIC | cases.common and all(map(same_word, short, long))

    found = [c for c in cases.all.values() if -SAME_WAVE <= when - c.last <= cases.ACTIVE and any(same(_name_words(f)) for f in c.forms)]
    return found[0] if len(found) == 1 else None


def _meant(a: Answer, q: Question, cases: Cases) -> list[Case]:
    """Sprawy, na które wskazało AI, także zaczęte w tej samej paczce."""
    out = [q.refs[n - 1] for kind, n in a.refs if kind == "S" and 1 <= n <= len(q.refs)]
    first = [q.batch[n - 1] for kind, n in a.refs if kind == "W" and 1 <= n <= len(q.batch)]
    return out + [cases.all[k] for w in first for k in (w.extra.get("ai") or {}).get("cases") or [] if k in cases.all]


def _decide(i: Item, a: Answer, q: Question, cases: Cases, lead: str, stats: Counter) -> dict:
    def pass_on(typ: str) -> dict:
        """Resztę kontroli (nazwa i sprawa naprawdę pasują do wpisu) robi wspólny kod."""
        got = ai.resolve(i, prompt.Answer(typ, a.refs, a.prob, a.firm, a.data), q, cases, lead, stats)
        return {**got, "data": [] if typ == "nie" else data}      # tamten kod szuka rodzajów danych tylko w początku opisu

    data = validate(a.data, text_of(i, lead))
    if a.typ == "nie":
        return pass_on("nie")
    when, title = i.published_dt, i.title[:300]
    names = [n for p in ai.split_firms(a.firm) if (n := ai.valid_firm(p, i, lead))]
    firm = ", ".join(names)[:120] or None
    hits = [_case_of(n, when, cases) for n in names]
    known = list({c.key: c for c in hits if c}.values())
    if not names and (named := cases.named(title, when, cases.ACTIVE)) and not cases.strangers(title, named):
        known = [] if COMPARED.search(title) else named       # AI nie podało nazwy, a tytuł wymienia tylko znane sprawy
    if len(names) > 1 and len(known) == 1 and all(c or cases.beside(n, known[0]) for n, c in zip(names, hits)):
        hits = [c or known[0] for c in hits]        # „Wyciek z Yotpo uderza w klientów IKEA”: o dostawcy pisały już artykuły o IKEI
    if len(names) == 1 and not known and not AGAIN.search(title) and (told := cases.told_by(names[0], when)) and not cases.new_event(i, told, lead):
        return ai._follow(i, [told], data, "ai", prob=True)

    if a.typ == "kara":
        # kolejny artykuł o tej samej karze; kara za opisany wcześniej wyciek to osobna wiadomość
        if known and all(c.typ == "kara" for c in known):
            return ai._follow(i, known, data, "ai", firm=firm)
        got = pass_on("kara")
        old = [cases.all[k] for k in got["cases"] if k != i.id and k in cases.all] or _meant(a, q, cases)
        return {**got, "typ": "dalej"} if old and all(c.typ == "kara" for c in old) else got

    everyone = known and (not names or all(c in known for c in hits))      # choć jedna nieznana ofiara = nowe zdarzenie
    other = any(cases.new_event(i, c, lead) for c in known)     # Coinbase: najpierw wyciek u dostawcy, potem kradzież z giełdy
    if everyone and not other and not (AGAIN.search(title) and any(when - c.first > SAME_WAVE for c in known)):
        return ai._follow(i, known, data, "ai", firm=firm)
    meant = _meant(a, q, cases)
    if meant and not known and (not names or any(not c.firm for c in meant)):
        return pass_on("dalej")     # gdy numer sprawy nie pasuje do wpisu, wpis i tak zostaje osobno na wierzchu
    typ = "wyciek" if is_leak(data, text_of(i, lead)) else "atak"
    if everyone and not firm:
        firm = ", ".join(c.firm for c in known if c.firm)[:120] or None     # nazwę zna kod, choć AI jej nie podało
    return ai._verdict(typ, ai.attack_type(typ, text_of(i, lead)), [i.id], firm, data, "ai")

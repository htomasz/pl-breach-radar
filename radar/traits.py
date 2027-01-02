"""Cechy szczególne wpisu: miejsce, urząd miasta, charakterystyczne liczby, nazwy usług i rodzaj ofiary.

Wpis bez nazwy firmy („Cyberatak na Kraków. Miejskie aplikacje mają awarię”) da się po nich dopasować do znanej sprawy
bez pytania AI; decyduje o tym radar/cases.py → Cases.same_traits. Tu jest tylko słownik i rozpoznawanie.
"""
from __future__ import annotations

import re
from functools import lru_cache

from .group import fold, same_word, stem

# miejsce: początek przymiotnika (po fold: bez ogonków). Pominięte nazwy, które są też zwykłym słowem (Piła, Police, Żory).
_PLACES = """
Warszawa: warszawsk, stoleczn | Kraków: krakowsk | Łódź: lodzk | Wrocław: wroclawsk | Poznań: poznansk | Gdańsk: gdansk
Szczecin: szczecinsk | Bydgoszcz: bydgosk | Lublin: lubelsk | Białystok: bialostock | Katowice: katowick | Gdynia: gdynsk
Częstochowa: czestochowsk | Radom: radomsk | Rzeszów: rzeszowsk | Toruń: torunsk | Sosnowiec: sosnowieck | Kielce: kieleck
Gliwice: gliwick | Olsztyn: olsztynsk | Zabrze: zabrzansk | Bielsko: bielsk | Bytom: bytomsk | Zielona Góra: zielonogorsk
Rybnik: rybnick | Opole: opolsk | Tychy: tysk | Gorzów: gorzowsk | Elbląg: elblask | Dąbrowa Górnicza: dabrowsk
Płock: plock | Wałbrzych: walbrzysk | Włocławek: wloclawsk | Tarnów: tarnowsk | Chorzów: chorzowsk | Koszalin: koszalinsk
Kalisz: kalisk | Legnica: legnick | Grudziądz: grudziadzk | Jaworzno: jaworznick | Słupsk: slupsk | Jastrzębie: jastrzebsk
Nowy Sącz: nowosadeck | Jelenia Góra: jeleniogorsk | Siedlce: siedleck | Mysłowice: myslowick | Konin: koninsk | Piotrków: piotrkowsk
Inowrocław: inowroclawsk | Lubin: lubinsk | Ostrowiec: ostrowieck | Suwałki: suwalsk | Stargard: stargardzk | Gniezno: gnieznien
Głogów: glogowsk | Pabianice: pabianick | Leszno: leszczynsk | Zamość: zamojsk | Łomża: lomzynsk | Pruszków: pruszkowsk
Ełk: elck | Tomaszów: tomaszowsk | Chełm: chelmsk | Mielec: mieleck | Przemyśl: przemysk | Stalowa Wola: stalowowolsk
Kędzierzyn: kedzierzynsk | Tczew: tczewsk | Biała Podlaska: bialsk | Bełchatów: belchatowsk | Świdnica: swidnick | Będzin: bedzinsk
Zgierz: zgiersk | Piekary: piekarsk | Racibórz: raciborsk | Legionowo: legionowsk | Ostrołęka: ostroleck | Świętochłowice: swietochlowick
Wejherowo: wejherowsk | Zawiercie: zawiercian | Skierniewice: skierniewick | Starachowice: starachowick | Tarnobrzeg: tarnobrzesk
Puławy: pulawsk | Wodzisław: wodzislawsk | Kołobrzeg: kolobrzesk | Krosno: krosnien | Kutno: kutnowsk | Sopot: sopock
Otwock: otwock | Ciechanów: ciechanowsk | Sieradz: sieradzk | Oświęcim: oswiecimsk | Świnoujście: swinoujsk | Wałcz: waleck
Wieluń: wielunsk | Zakopane: zakopiansk | Bolesławiec: boleslawieck | Nowy Targ: nowotarsk | Żyrardów: zyrardowsk | Malbork: malborsk
Finlandia: finsk | Estonia: estonsk | Norwegia: norwesk | Szwecja: szwedzk | Dania: dunsk | Niemcy: niemieck | Francja: francusk
Hiszpania: hiszpansk | Portugalia: portugalsk | Włochy: wlosk | Belgia: belgijsk | Holandia: holendersk | Szwajcaria: szwajcarsk
Austria: austriack | Czechy: czesk | Słowacja: slowack | Litwa: litewsk | Łotwa: lotewsk | Ukraina: ukrainsk | Rumunia: rumunsk
Bułgaria: bulgarsk | Węgry: wegiersk | Irlandia: irlandzk | Japonia: japonsk | Korea: koreansk | Chiny: chinsk | Indie: indyjsk
Izrael: izraelsk | Turcja: tureck | Australia: australijsk | Kanada: kanadyjsk | Brazylia: brazylijsk
"""
NAMES: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {}      # miejsce → (słowa nazwy, przymiotniki)
for _row in re.split(r"[|\n]", _PLACES):
    if _row.strip():
        _name, _adjs = _row.split(":")
        NAMES[_name.strip()] = (tuple(fold(_name).split()), tuple(a.strip() for a in _adjs.split(",")))

COUNTRIES = frozenset(list(NAMES)[list(NAMES).index("Finlandia"):])
# stany USA. Pominięte nazwy, które są też imieniem, miastem albo innym krajem (Karolina, Wirginia, Nowy Jork, Waszyngton, Georgia).
STATES = frozenset({"Alabama", "Alaska", "Arizona", "Arkansas", "Kolorado", "Connecticut", "Delaware", "Floryda", "Hawaje", "Idaho",
                    "Illinois", "Iowa", "Kalifornia", "Kansas", "Kentucky", "Luizjana", "Maryland", "Massachusetts", "Michigan", "Minnesota",
                    "Missisipi", "Missouri", "Nebraska", "Nevada", "New Hampshire", "New Jersey", "Nowy Meksyk", "Ohio", "Oklahoma", "Oregon",
                    "Pensylwania", "Rhode Island", "Teksas", "Tennessee", "Utah", "Vermont", "Wisconsin", "Wyoming"})
NAMES.update({s: (tuple(fold(s).split()), ()) for s in STATES})
_NOT_PLACE = {"dan", "dane", "danych", "danymi", "danym"}         # „Dane klientów” na początku zdania to nie Dania

_WORD = re.compile(r"\w+")
_ADJ_END = r"(i|a|ie|iego|iej|iemu|im|ich|imi|ą|y|e|ego|ej|emu|ym|ych|ymi)?"
_ADJ = re.compile("^(" + "|".join(sorted({a for _, adjs in NAMES.values() for a in adjs}, key=len, reverse=True)) + ")"
                  + fold(_ADJ_END) + "$")
_OF_ADJ = {a: n for n, (_, adjs) in NAMES.items() for a in adjs}

# „The post … appeared first on Newsmax Polska …”, „Artykuł … pochodzi z serwisu …”: stopki kanałów RSS
_FOOTER = re.compile(r"\b(The post\b.*?\bappeared first on|Artykuł\b.{0,200}?\bpochodzi z)\b.*$", re.S)

# „NASK i policja reagują”, „sprawę bada policja”: policja zajmuje się atakiem, a nie jest jego ofiarą
_POLICE = (r"(?<!bada )(?<!prowadzi )(?<!wyjaśnia )policj(?!(?:a|anci)\s+(?:i\s+\w+\s+)?(?:reaguj|bada|prowadz|wyjaśnia|ustala|szuka|zatrzyma"
           r"|ostrzega|apeluj|zabezpiecz|rozbi|odpowiada|komentuj))")

# Rodzaj ofiary. Wpis o szpitalu nie jest o urzędzie, nawet gdy zgadza się miasto i liczba.
_KINDS = {k: re.compile(rf"\b({rx})", re.I) for k, rx in {
    "urząd miasta": r"magistra(t|c)|ratusz|urz[ąę]d\w* (miasta|miejsk)", "szpital": r"szpital|klini[kc]|przychodni|laborator|pogotowi",
    "uczelnia": r"uczelni|uniwersyte|politechni|akademi[iaą]\b", "szkoła": r"szko[łl]|przedszkol|liceum", "bank": r"bank(?!omat|not)",
    "sąd": r"s[ąa]d(zie|u|y|owi|em)?\b|prokuratur", "policja": _POLICE + r"|komend[aąyę]", "lotnisko": r"lotnisk|lotnicz",
    "sklep": r"sklep|drogeri|perfumeri|supermarket", "ubezpieczyciel": r"ubezpiecz", "restauracja": r"restaurac",
    "wodociągi": r"wodoci[ąa]g", "przewoźnik": r"przewo[źz]nik|kolej(e|owy|owa)\b|\bMPK\b", "kurier": r"kurier", "hotel": r"hotel",
    "instytut": r"instytut\w*(?! badawcz)|instytucie\b(?! badawcz)", "schronisko": r"schronisk", "teatr": r"teatr", "biblioteka": r"bibliote[kc]",
    "energetyka": r"energety|elektrown|rafineri", "starostwo": r"starostw|powiatow", "ministerstwo": r"ministerstw|resort", "muzeum": r"muze",
    "parafia": r"e?parafi|ksi[ęe]ż(a|y|om|mi)?\b|ksi[ąa]dz|duchown|wiern(i|ych|ym|ymi)\b|diecezj|proboszcz"}.items()}

# Ofiary tak rzadkie, że drugi taki atak w trzy dni to prawie na pewno ten sam: parafie, księża i wierni, muzeum, wodociągi, instytut.
RARE_KINDS = frozenset({"parafia", "muzeum", "wodociągi", "lotnisko", "instytut", "teatr", "biblioteka"})
# Taka placówka jest w mniejszym mieście zwykle jedna albo dwie: „szpital w Siedlcach” to Mazowiecki Szpital Wojewódzki.
_LOCAL = frozenset({"szpital", "uczelnia", "starostwo", "sąd"})
_BIG = frozenset({"Warszawa", "Kraków", "Łódź", "Wrocław", "Poznań", "Gdańsk", "Szczecin", "Bydgoszcz", "Lublin", "Białystok", "Katowice"})


# słowa z komunikatów, porad i tytułów po każdym wycieku: zwrot z takim słowem nie wskazuje sprawy
PRESS = re.compile(
    r"komunikat|wyda[lnw]|oswiadcz|falszyw|uwag|uwaz|piln|zewnetrzn|dostawc|oszu[sk]|wiadomos|podejrzan|zastrze|inform|poinform|potwierdz"
    r"|ujawni|ostrze|zagrozon|zadaj|wycie[kc]|wykra|skrad|przej[ae]|atak|zaatak|cyber|haker|zhak|zhac|wlam|incydent|powazn|ogromn|wielk|gigant"
    r"|dan(e|ych)$|osobow|pesel|numer|klient|system|bezpieczenst|problem|spolk|firm")
_FILL = frozenset("oraz jest jako przez przed ktory ktora ktore ktorzy tego tych jego jej ich nie byc moze mogly mogl mogla zostal zostaly zostala "
                  "swoich wszystko jakie jaki jaka teraz juz tylko takze dla pod nad bez ale czy gdy aby roku dzis wiadomo doszlo".split())
_BREAK = re.compile(r"[.!?:;,–—|„”\"()]+")


@lru_cache(maxsize=4096)
def phrases(text: str) -> frozenset[tuple[str, str]]:
    """Pary sąsiednich słów (rdzenie, bez drobnych słów) z tytułu i opisu: „zapisy rozmów” → (zapis, rozmow)."""
    out = set()
    for part in _BREAK.split(text):
        words = [stem(f) for w in _WORD.findall(part) if len(f := fold(w)) >= 4 and not f.isdigit() and f not in _FILL]
        out |= {p for p in zip(words, words[1:]) if not any(PRESS.match(w) for w in p)}
    return frozenset(out)


def body(text: str) -> str:
    return _FOOTER.sub("", text)


@lru_cache(maxsize=4096)
def _spans(text: str) -> tuple[tuple[str, int, int], ...]:
    """[(miejsce, numer pierwszego słowa, numer za ostatnim)]: „Krakowa”, „w Zielonej Górze”, „krakowskiego”."""
    words = [(w, fold(w)) for w in _WORD.findall(text)]
    out = []
    for k, (w, f) in enumerate(words):
        if m := _ADJ.match(f):
            out.append((_OF_ADJ[m[1]], k, k + 1))
        elif w[0].isupper() and f not in _NOT_PLACE:
            for name, parts in _by_start(f[:2]):
                run = words[k:k + len(parts)]
                if len(run) == len(parts) and all(r[0][0].isupper() and (same_word(p, r[1]) or p == "gora" and r[1] == "gorze"
                                                                          or len(parts) > 1 and p[:4] == r[1][:4]) for p, r in zip(parts, run)):
                    out.append((name, k, k + len(parts)))
                    break
    return tuple(out)


@lru_cache(maxsize=None)
def _by_start(two: str) -> list[tuple[str, tuple[str, ...]]]:
    return [(n, parts) for n, (parts, _) in NAMES.items() if parts[0][:2] == two]


def places(text: str) -> set[str]:
    return {n for n, *_ in _spans(text)}


def place_words(text: str, only: set[str] | None = None) -> set[str]:
    """Słowa, którymi zapisano miejsca; only: tylko te z podanych miejsc."""
    words = [fold(w) for w in _WORD.findall(text)]
    return {w for n, a, b in _spans(text) if only is None or n in only for w in words[a:b]}


# „Urząd sprawdza…” to urząd miasta, ale „Urząd Ochrony Danych”, „urząd skarbowy” czy „urząd gminy” już nie
_OTHER_OFFICE = re.compile(r"ochron|skarbow|celn|prac[yi]|marszalk|wojewodz|gmin|powiat|patentow|komunikac|regulac|statystyczn|stanu|zamowien"
                           r"|lotnictw|transport|dozor|morsk|konkurenc|do$|ds$|spraw$")
# władze stanu: „gubernator”, „stanowe agencje”, „władze Wyoming”
_STATE_GOV = re.compile(r"\bgubernator|\bstanow\w+ (agencj|serwer|urzed|wladz|system|administrac|instytucj)|\bwladz\w* (stan|"
                        + "|".join(fold(s) for s in sorted(STATES)) + r")|\badministracj\w* stanow")
# systemy rządu innego kraju: „rządowy portal na Litwie”, „rządowe systemy Litwy”, „Elektroniczna Brama Rządowa”
_IT = r"(system|portal|serwis|stron|platform|bram|baz|serwer|siec|sieci|infrastruktur)"
_GOVERNMENT = re.compile(rf"\brzadow\w+ {_IT}|\b{_IT}\w* rzadow")
_CITY_IT = re.compile(r"(system|aplikacj|uslug|serwis|stron|infrastruktur|siec|sieci|portal)")


@lru_cache(maxsize=4096)
def offices(text: str) -> frozenset[str]:
    """Kraje, o których rządowych systemach mówi tekst („rządowy portal na Litwie”), stany USA, o których władzach mówi
    („Gubernator Wyoming…”), i miasta, o których urzędzie mówi tekst: „krakowski magistrat”, „ratusz w Krakowie”, „Urząd Miasta Krakowa” → {Kraków}.
    Gdy w całym tekście jest tylko jedno miejsce, wystarczy „Komunikat z Krakowa. Urząd sprawdza…” i „Kraków… miejskie systemy”."""
    words, out = [fold(w) for w in _WORD.findall(text)], set()
    at = _spans(text)
    for k, w in enumerate(words):
        if re.match(r"(magistra(t|cie)|ratusz)", w):
            lo, hi = k, k + 1
        elif re.match(r"urz[ae]d", w) and k + 1 < len(words) and re.match(r"(miasta$|miejsk)", words[k + 1]):
            lo, hi = k, k + 2
        else:
            continue
        # miejsce tuż przed („krakowski magistrat”) albo tuż za („magistrat w Krakowie”)
        out |= {n for n, a, b in at if b == lo or a == hi or a == hi + 1 and words[hi] in ("w", "we", "stolecznego")}
    if not out and len(one := {n for n, *_ in at}) == 1 and one <= COUNTRIES:
        out = one if _GOVERNMENT.search(" ".join(words)) else out
    elif not out and len(one) == 1:
        after = [*words[1:], ""]
        if any(re.match(r"urz[ae]d(u|owi|em|zie)?$", w) and not _OTHER_OFFICE.match(n) or re.match(r"miejsk", w) and _CITY_IT.match(n)
               for w, n in zip(words, after)):
            out = one
        elif one <= STATES and _STATE_GOV.search(" ".join(words)):
            out = one
    return frozenset(out)


@lru_cache(maxsize=4096)
def kinds(text: str) -> frozenset[str]:
    return frozenset(k for k, rx in _KINDS.items() if rx.search(text))


def same_victim(title: str, theirs: set[str] | frozenset[str], where: set[str]) -> bool:
    """Czy tytuł opisuje ofiarę sprawy bez nazwy: rzadki rodzaj („parafie”, „wierni”) albo placówka w tym samym mniejszym mieście
    („szpital w Siedlcach”). theirs: rodzaje ofiar w sprawie, where: wspólne miejsca."""
    mine = kinds(title) & theirs
    return bool(mine & RARE_KINDS or mine & _LOCAL and (where & places(title)) - _BIG - COUNTRIES - STATES)

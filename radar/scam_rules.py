"""Reguły dla podstrony „Trwające oszustwa”: które teksty ostrzegają przed oszustwem i co da się z nich wyczytać bez AI.

Tu są też zamknięte listy (droga kontaktu, przynęta, łup) i gotowe zdania na stronę. AI wybiera tylko kody z tych list,
a kod liczy się dopiero wtedy, gdy potwierdzają go słowa w artykule. Na stronę nigdy nie trafia zdanie napisane przez AI.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .group import fold, same_word
from .traits import places

# ───────────────────────────── które wpisy zbieramy ─────────────────────────────

_WARNS = re.compile(
    r"podszy[wł]|oszu[sśk]|phishing|smishing|vishing|spoofing|quishing|wyłudz|\bscam|nie klikaj"
    r"|fałszyw\w+ (\S+ ){0,2}(sms|e-?mail|mail|wiadomo|stron|reklam|sklep|aplikacj|link|konsultan|pracowni|policjan|kurier|faktur"
    r"|rachun|wezwa|inwesty|telefon|profil|ogłosze|ofert|zbiór|kod|bank|list|lote|urzędni|powiadomie)", re.I)
_IN_LEAD = re.compile(r"podszywa\w* się|kampani\w+ (phishing|smishing)|fałszyw\w+ (sms|e-?mail|wiadomo)", re.I)
# to nie ostrzeżenie przed trwającym oszustwem: rozbite gangi, wyroki, statystyki, pojedyncze sprawy, przekręty podatkowe i polityka
_NOISE = re.compile(
    r"rozbi(t[aoy]|to|li|ła|ł)\b|zatrzyman|zatrzymal|aresztowa|wpad(ł|ła|li)\b|w rękach policji|skazan|\bwyrok|prokurat|oskarż|\bsąd"
    r"|\d ?(proc\b|procent|%)|co (druga|trzecia|czwarta|piąta|dziesiąta) prób|liczba (ataków|oszustw|prób)|\braport\b|statystyk"
    r"|\bvat\b|podatkow\w+ oszu|oszu\w+ (podatkow|wyborcz|celn|ubezpieczeniow|matur)|karuzel|dotacj|wybor(y|ów|cz)"
    r"|\d\d-(lat|let)\w+.{0,60}(strac|odda|przela|wpłac|uwierz)|poranny briefing|jak minął dzień", re.I)


def candidate(title: str, summary: str = "") -> bool:
    """Czy wpis z polskiego źródła warto pokazać AI jako ostrzeżenie przed oszustwem."""
    if _NOISE.search(title):
        return False
    return bool(_WARNS.search(title) or _IN_LEAD.search(summary))


# ───────────────────────────── zamknięte listy ─────────────────────────────

@dataclass(frozen=True)
class Way:
    label: str          # znacznik w wierszu
    who: str            # początek zdania „Jak działa”
    seen: re.Pattern    # słowa, które to potwierdzają
    talk: bool = False  # rozmowa z człowiekiem, a nie wiadomość z linkiem


def _rx(p: str) -> re.Pattern:
    return re.compile(p, re.I)


WAYS = {
    "SMS": Way("SMS", "SMS", _rx(r"\bsms|smishing")),
    "MAIL": Way("e-mail", "E-mail", _rx(r"\be-?mail|\bmail|poczt\w+ elektroniczn|skrzynk\w+ (e-?mail|odbiorcz)")),
    "TELEFON": Way("telefon", "Dzwoniący", _rx(r"\bdzwoni|\bzadzwoni|telefonicz|tego telefonu|(przez|fałszyw\w+) telefon|vishing|spoofing"
                                               r"|połącze\w+|infolini|rozmówc"), True),
    "KOMUNIKATOR": Way("komunikator", "Wiadomość w komunikatorze", _rx(r"whatsapp|messenger|\bsignal|telegram|komunikator")),
    "SOCIAL": Way("internet", "Reklama lub wpis w internecie", _rx(r"facebook|instagram|tiktok|\bolx|vinted|reklam|społecznościow|ogłosze")),
    "STRONA": Way("strona", "Strona w internecie", _rx(r"\bstron[aęyąi]\b|stronach|witryn|domen|\blink|sklep")),
    "DOM": Way("wizyta w domu", "Oszust przy drzwiach", _rx(r"\bpuka|odwiedza|wizyt|do drzwi|do domów|w domach|po domach"), True),
    "LIST": Way("list", "List", _rx(r"\blist(y|em|ach|ów|u)?\b|pocztówk|skrzynce pocztowej")),
}


@dataclass(frozen=True)
class Lure:
    label: str          # krótki opis w wierszu
    does: str           # dalszy ciąg zdania „Jak działa”
    tip: str            # co zrobić
    seen: re.Pattern
    name: str = ""      # nagłówek wiersza, gdy tekst nie mówi, pod kogo podszywają się oszuści


# bez „wpisz adres samodzielnie”: z lenistwa kopiuje się adres z wiadomości, a „rn” wygląda jak „m”
_LINK = "Nie klikaj w link i nie kopiuj go. Fałszywy adres bywa niemal identyczny, np. „rn” zamiast „m”. "
_SELF = "Wejdź przez aplikację firmy, własną zakładkę albo zadzwoń pod numer z umowy lub rachunku."

LURES = {       # kolejność = pierwszeństwo, gdy decydują same reguły
    "ZWROT": Lure("Rzekomy zwrot pieniędzy", "obiecuje zwrot pieniędzy, na przykład nadpłaty", _SELF,
                  _rx(r"zwrot|zwróc|nadpła[tc]|\bsaldo|do odebrania")),
    "NAGRODA": Lure("Rzekoma nagroda lub punkty do odebrania", "kusi nagrodą, punktami albo konkursem",
                    "Za prawdziwą nagrodę nie płaci się kartą ani hasłem. " + _SELF,
                    _rx(r"nagrod|\bpunkt(y|ów|ami)\b|konkurs|loteri|wygran|voucher|prezent")),
    "DLUG": Lure("Rzekomy dług lub zaległa płatność", "straszy zaległą płatnością, karą albo odcięciem usługi",
                 "Nie płać z tej wiadomości. " + _SELF,
                 _rx(r"zaległ|\bdług|niezapłacon|nieopłacon|windyk|mandat|odcię|do zapłaty|nieuregulowan")),
    "DOPLATA": Lure("Rzekomy problem z paczką", "mówi o problemie z paczką i prosi o dane albo małą dopłatę",
                    "Paczkę sprawdź w aplikacji kuriera albo sklepu, w którym było zamówienie.",
                    _rx(r"dopła[tć]|paczk|paczek|przesył\w+|kurier"), "Kurierzy"),
    "INWESTYCJA": Lure("Obietnica szybkiego zysku", "obiecuje szybki i pewny zysk z inwestycji",
                       "Nie wpłacaj pieniędzy i nie instaluj żadnych programów. Pewny i szybki zysk nie istnieje.",
                       _rx(r"inwest|kryptowal|\bzysk"), "Fałszywe inwestycje"),
    "PRACA": Lure("Fałszywa oferta pracy", "proponuje pracę albo łatwy zarobek",
                  "Zadzwoń do firmy i zapytaj, czy szuka pracowników. Nie podawaj hasła ani danych karty, żeby dostać pracę.",
                  _rx(r"\bprac(a|ę|y|ą)\b|rekrut|zarob|zatrudn"), "Fałszywe oferty pracy"),
    "BLISKI": Lure("Prośba o pilne pieniądze od kogoś bliskiego", "udaje kogoś bliskiego i prosi o pilne pieniądze",
                   "Zadzwoń do tej osoby pod numer, który znasz. Dopóki nie porozmawiacie, nic nie wysyłaj.",
                   _rx(r"\bcór(k|e)|\bsyn(a|em|ów|owie)?\b|wnucz|\bwnuk|rodzin|\bbliski|\bdzieci"), "Fałszywy członek rodziny"),
    "KONTO": Lure("Rzekomy problem z kontem", "straszy utratą konta albo każe potwierdzić dane", _SELF,
                  _rx(r"blokad|zablok|wygas|logowa|weryfik|potwierd|aktualizac|zawiesz|profil")),
    "FAKTURA": Lure("Rzekoma faktura lub dokument", "zawiera rzekomą fakturę albo ważny dokument",
                    "Nie otwieraj załącznika. Rachunek sprawdź na swoim koncie u tej firmy.",
                    _rx(r"faktur|załącznik|\brachun|dokument"), "Fałszywe faktury"),
    "POMOC": Lure("Rzekoma pomoc", "oferuje pomoc, na przykład przy świadczeniu albo koncie",
                  "Nie płać i nie podawaj danych. Zapytaj w urzędzie lub firmie, dzwoniąc pod numer z umowy lub wcześniejszego pisma.",
                  _rx(r"\bpomoc|pomaga|świadcze|dofinansow|zasił")),
    "ZAKUPY": Lure("Fałszywa oferta lub sklep", "kusi okazją, która nie istnieje",
                   "Sprawdź opinie o sklepie i płać tylko w sposób, który pozwala odzyskać pieniądze.",
                   _rx(r"sklep|zakup|okazj|promocj|\bofert|\bolx|vinted|\bbilet"), "Fałszywe sklepy"),
    "INNE": Lure("Podszywanie się pod znaną nazwę", "używa znanej nazwy, żeby zdobyć zaufanie", _SELF, _rx(r"")),
}

LOOT = {
    "LOGIN": ("login i hasło", _rx(r"login|hasł|haseł|logowa|przej\w+ kont|dostęp\w* do (kont|bank)")),
    "KARTA": ("dane karty", _rx(r"\bkart(y|ę|ą|a|ach)?\b")),
    "BLIK": ("kod BLIK", _rx(r"\bblik")),
    "KOD": ("kod z SMS-a lub aplikacji", _rx(r"\bkod(u|y|ów|em)?\b")),
    "DANE": ("dane osobowe", _rx(r"\bdan(e|ych|ymi)\b|pesel|dowod|dowód")),
    "PIENIADZE": ("pieniądze", _rx(r"pieni[ąę]|oszczędno|opłat|złot|przelew|gotówk")),
    "DOSTEP": ("dostęp do komputera lub telefonu", _rx(r"zdaln|zainstal|złośliw\w+ (oprogram|aplikac|plik)|wirus|anydesk|teamviewer")),
}


def seen(table: dict, text: str) -> list[str]:
    """Kody, których słowa padają w tekście."""
    return [k for k, v in table.items() if k != "INNE" and (v[1] if isinstance(v, tuple) else v.seen).search(text)]


# ───────────────────────────── pod kogo się podszywają ─────────────────────────────

# jedna nazwa dla wszystkich zapisów; wielkość liter ma znaczenie, żeby „ING” nie trafiło w „marketing”
BRANDS: tuple[tuple[str, re.Pattern], ...] = tuple((n, re.compile(p)) for n, p in (
    ("PGE", r"\bPGE\b|Polsk\w+ Grup\w+ Energetyczn"),
    ("Tauron", r"\b(Tauron|TAURON)"), ("Enea", r"\bEne[aięą]\b|\bENEA\b"), ("Energa", r"\bEnerg(a|i|ę|ą)\b"), ("E.ON", r"\bE\.ON\b"),
    ("PGNiG", r"\bPGNiG"), ("Orlen", r"\b(Orlen|ORLEN)"),
    ("ZUS", r"\bZUS|Zakład\w* Ubezpieczeń Społecznych"), ("NFZ", r"\bNFZ|Narodow\w+ Fundusz\w* Zdrowia"), ("KRUS", r"\bKRUS"),
    ("ARiMR", r"\bARiMR|Agencj\w+ Restrukturyzacji i Modernizacji Rolnictwa"),
    ("PZU", r"\bPZU"),
    ("Urząd skarbowy", r"[Uu]rz[ęą]d\w* [Ss]karbow|\bKAS\b|[Ss]karbówk|Krajow\w+ Administracj\w+ Skarbow|podatki\.gov\.pl"),
    ("mObywatel", r"\bm[Oo]bywatel"), ("gov.pl", r"(?<![\w.])gov\.pl"), ("ePUAP", r"\bePUAP|[Pp]rofil\w* [Zz]aufan"),
    ("CERT Polska", r"\bCERT Polska"), ("KNF", r"\bKNF|Komisj\w+ Nadzoru Finansowego"), ("NBP", r"\bNBP|Narodow\w+ Bank\w* Polsk"),
    ("UODO", r"\bUODO"), ("GUS", r"\bGUS\b"),
    ("PKP Intercity", r"\bPKP|\bIntercity"), ("LOT", r"\bPLL LOT\b|\bLOT(-u)?\b"),
    ("InPost", r"\b(InPost|Inpost|INPOST)|[Pp]aczkomat"), ("DHL", r"\bDHL"), ("DPD", r"\bDPD"), ("GLS", r"\bGLS"), ("FedEx", r"\bFedEx"),
    ("Poczta Polska", r"\bPocz[tc]\w+ Polsk"),
    ("PKO BP", r"\bPKO( BP)?\b"), ("Bank Pekao", r"\bPekao"), ("mBank", r"\bmBank"), ("ING", r"\bING\b"), ("Santander", r"\bSantander"),
    ("Erste Bank", r"\bErste"), ("Alior Bank", r"\bAlior"), ("Bank Millennium", r"\bMillennium"), ("BNP Paribas", r"\bBNP"),
    ("Credit Agricole", r"\bCredit Agricole"), ("VeloBank", r"\bVelo ?[Bb]ank"),
    ("Orange", r"\bOrange"), ("Play", r"\bPlay\b(?! Store)"), ("T-Mobile", r"\bT-Mobile"), ("Plus", r"\bsie(ć|ci) Plus\b|\bPolkomtel"),
    ("Allegro", r"\bAllegro"), ("OLX", r"\bOLX"), ("Vinted", r"\bVinted"), ("Amazon", r"\bAmazon"), ("Temu", r"\bTemu\b"),
    ("Biedronka", r"\bBiedronk"), ("Lidl", r"\bLidl"), ("Żabka", r"\bŻab(k|c)"), ("Rossmann", r"\bRossmann"),
    ("Booking.com", r"\bBooking"), ("Netflix", r"\bNetflix"), ("Spotify", r"\bSpotify"), ("PayPal", r"\bPayPal"),
    ("Facebook", r"\bFacebook"), ("WhatsApp", r"\bWhatsApp"), ("Gmail", r"\bGmail"), ("Microsoft", r"\bMicrosoft|\bOutlook"),
    ("home.pl", r"\bhome\.pl"), ("Revolut", r"\bRevolut"),
))
# zamiast konkretnej nazwy; ustępują jej, gdy tekst ją podaje
KINDS = tuple((n, re.compile(p, re.I)) for n, p in (
    ("Policja", r"polic"), ("Bank", r"\bbank(?!omat)"), ("Prokuratura", r"prokurat"), ("Kurierzy", r"kurier|paczk|przesył"),
    ("Szpital", r"szpital"), ("Fałszywy członek rodziny", LURES["BLISKI"].seen.pattern),
))
_POD = re.compile(r"(?:podszy(?:wa(?:j\w+|ł\w*)?|ł\w*|li)(?: się)? pod|pod szyldem|fałszyw\w+ (?:sms\S*|e-?mail\w*|mail\w*|wiadomo\w+|telefon\w*) (?:od|z|o)\b|udaj[eą])"
                  r"(.{2,70})", re.I)
_WARNERS = {"CERT Polska", "KNF", "NBP", "UODO", "CERT Orange", "Policja"}
_GENERIC = {"urzad", "miasta", "miasto", "miejski", "gmina", "gminy", "magistrat", "bank", "grupa", "spolka", "polska", "polski", "firma",
            "serwis", "portal", "sklep", "s", "a", "z", "o", "sp", "pl", "com"}
_NOBODY = {"oszusci", "oszust", "przestepcy", "cyberprzestepcy", "polacy", "klienci", "klient", "mieszkancy", "seniorzy", "internet",
           "polska", "uwaga", "nieznane", "nieznany", "brak", "firma", "firmy", "instytucja", "instytucje", "urzad", "urzedy", "pracownik",
           "pracownicy", "znane", "sms", "mail", "wiadomosc", "krakowianie", "swieta", "inne", "nie", "podano"}
_WORD = re.compile(r"\w+")
_NAME = re.compile(r"^[\w][\w .&+’'\-]{1,38}[\w.]$")


def brands(text: str) -> list[str]:
    return [n for n, rx in BRANDS if rx.search(text)]


def same_who(a: str, b: str) -> bool:
    """Ta sama firma lub urząd w innym zapisie: „Kraków” i „Urząd Miasta Krakowa”."""
    if fold(a) == fold(b):
        return True
    wa, wb = (sorted({w for w in _WORD.findall(fold(x)) if w not in _GENERIC}) for x in (a, b))
    short, long = sorted((wa, wb), key=len)
    return bool(short) and all(any(same_word(w, v) for v in long) for w in short)


def _in_text(word: str, words: set[str]) -> bool:
    """Słowo nazwy w tekście, także jako „krakowski” albo „krakowianie” przy Krakowie."""
    return any(same_word(word, w) or (len(word) >= 6 and w.startswith(word[:-1])) for w in words)


def valid_who(name: str, text: str) -> str | None:
    """Nazwa od AI liczy się tylko wtedy, gdy pada w artykule. Znane marki dostają jeden wspólny zapis."""
    name = " ".join(name.split()).strip(" .,„”\"'")
    for table in (BRANDS, KINDS):
        for n, rx in table:
            if (rx.search(name) or fold(n) == fold(name)) and rx.search(text):
                return n
    if not _NAME.match(name) or not re.search(r"[A-ZŻŹĆŁŚÓ]", name) or re.search(r"\d{4}|www|\.\w{2,4}\b.*\.", name):
        return None
    words = [w for w in _WORD.findall(fold(name)) if len(w) > 1 and w not in _GENERIC]
    if not words or any(w in _NOBODY for w in words):
        return None
    inside = set(_WORD.findall(fold(text)))
    # nazwa własna: w tekście choć jedno z jej słów stoi wielką literą
    capital = {fold(w) for w in re.findall(r"\b[A-ZŻŹĆŁŚÓ]\w+", text)}
    if all(_in_text(w, inside) for w in words) and any(_in_text(w, capital) for w in words):
        return name[0].upper() + name[1:]
    return None


def specific(names: list[str]) -> list[str]:
    """Bez powtórek, a ogólne „Bank” i „Kurierzy” tylko wtedy, gdy nie ma konkretnej nazwy."""
    names = list(dict.fromkeys(names))
    kinds = {n for n, _ in KINDS}
    return ([n for n in names if n not in kinds] or names)[:4]


_CITY_HALL = re.compile(r"magistra[tc]|urz[ęą]d\w* (miasta|miejsk)|miejski\w* (urz|stron)", re.I)
_FAKE = re.compile(r"\b(fałszywi (?!członk)[^\W\d_]{4,20}(?:rzy|cy|ci|dzy|ni|erzy))\b(?: ([^\W\d_]{4,20}(?:ki|ii|ów|owej|owni))\b)?", re.I)


def who_else(text: str) -> list[str]:
    """Gdy AI nie podała nazwy, a tekst ją ma: miasto, za którego urząd podają się oszuści, albo „Fałszywi kontrolerzy”."""
    if m := _FAKE.search(text):
        extra = f" {m[2]}" if m[2] and m[2].lower() != "znów" else ""
        return [m[1][0].upper() + m[1][1:] + extra]
    city = places(text)
    return [next(iter(city))] if len(city) == 1 and _CITY_HALL.search(text) else []


# nazwy, które niemal zawsze oznaczają oszustwo na ludzi w Polsce; DHL czy Netflix bywają w tekstach o innych krajach
_POLISH = {"PGE", "Tauron", "Enea", "Energa", "PGNiG", "Orlen", "ZUS", "NFZ", "KRUS", "ARiMR", "PZU", "Urząd skarbowy", "mObywatel", "gov.pl",
           "ePUAP", "UODO", "GUS", "PKP Intercity", "InPost", "Poczta Polska", "PKO BP", "Bank Pekao", "mBank", "Alior Bank", "Allegro"}
_NOW = re.compile(r"\b(?:podszywa(?:ją)? się|podszywają) pod (.{2,45})", re.I)


def says_plainly(title: str) -> bool:
    """„Oszuści podszywają się pod PZU”: tytuł sam mówi, że oszustwo trwa i pod kogo."""
    m = _NOW.search(title)
    return bool(m and candidate(title) and _POLISH & set(brands(re.split(r"[.!?:](?:\s|$)", m[1])[0])))


def by_rule(title: str, summary: str = "") -> dict | None:
    """Ocena bez AI, na czas jej przerwy: tylko wtedy, gdy tekst wprost mówi, pod jaką znaną nazwę podszywają się oszuści."""
    text = f"{title}. {summary}"
    who: list[str] = []
    for m in _POD.finditer(text):
        part = re.split(r"[.!?:](?:\s|$)", m.group(1))[0]
        who += brands(part) + [n for n, rx in KINDS if rx.search(part)]
    if not who and re.search(r"podszy[wł]", text, re.I):       # „ZUS ostrzega: podszywają się pod pracowników”
        only = [b for b in brands(title) if b not in _WARNERS]
        who = only if len(only) == 1 else []
    if not who:
        return None
    lure = next(iter(seen(LURES, text)), "INNE")
    return {"yes": True, "who": specific(who), "way": tidy_ways(seen(WAYS, text)), "lure": lure,
            "loot": seen(LOOT, text)[:3] if summary else [], "hook": "", "page": bool(WAYS["STRONA"].seen.search(text)), "by": "reguły"}


def tidy_ways(ways: list[str]) -> list[str]:
    """Strona jest zwykle dopiero celem linku, więc jako droga kontaktu liczy się tylko sama."""
    ways = [w for w in WAYS if w in ways]
    return [w for w in ways if w != "STRONA"][:2] or ways[:1]


_HOOK = re.compile(r"^[\w][\w \-,„”\"'’%:]{6,78}[\w”\"%]$")


def valid_hook(hook: str, text: str) -> str:
    """Krótki opis ułożony przez AI: tylko ze słów, które są w artykule, bez adresów i numerów."""
    hook = " ".join(hook.split()).strip(" .")
    if not _HOOK.match(hook) or re.search(r"\d{4}|\d[ \-]\d|www|http", hook, re.I):
        return ""
    words = [w for w in _WORD.findall(fold(hook)) if len(w) > 3]
    inside = set(_WORD.findall(fold(text)))
    if len(words) < 2 or not all(any(same_word(w, v) for v in inside) for w in words):
        return ""
    return hook[0].upper() + hook[1:]


# ───────────────────────────── kto ostrzega i kto za tym stoi ─────────────────────────────

_WARNER = tuple((n, re.compile(p)) for n, p in (
    ("CERT Polska", r"\bCERT Polska|\bcert\.pl"), ("CSIRT KNF", r"\bCSIRT KNF|\bCEBRF"), ("CERT Orange Polska", r"\bCERT Orange"),
    ("Ministerstwo Finansów", r"Ministerstw\w+ Finansów|Krajow\w+ Administracj\w+ Skarbow"),
    ("Ministerstwo Cyfryzacji", r"Ministerstw\w+ Cyfryzacji"), ("policja", r"\b[Pp]olicj(a|anci) (ostrzega|apeluj|przestrzega)")))
_APT = re.compile(r"\bAPT[ -]?\d+|\bgrup\w+ APT\b|\bUNC\d{3,5}\b|\bGhostwriter\b|\bSandworm\b|\bGamaredon\b|\bFancy Bear\b|\bCozy Bear\b"
                  r"|\bLazarus\b")


def warner(text: str) -> str:
    return next((n for n, rx in _WARNER if rx.search(text)), "")


def is_apt(text: str) -> bool:
    return bool(_APT.search(text))


# ───────────────────────────── gotowe zdania ─────────────────────────────

def how(ways: list[str], lure: str, page: bool) -> str:
    who = ("Wiadomość" if set(ways) == {"SMS", "MAIL"} else WAYS[ways[0]].who if ways else "Oszust")
    text = f"{who} {LURES[lure].does}."
    return text + (" Link prowadzi do fałszywej strony." if page and not (ways and WAYS[ways[0]].talk) and ways != ["STRONA"] else "")


def advice(ways: list[str], lure: str) -> str:
    if "DOM" in ways:
        return "Nie wpuszczaj, nie płać i nie pokazuj dokumentów. Zadzwoń do urzędu lub firmy i zapytaj, czy kogoś wysłali."
    if lure == "BLISKI":
        return LURES[lure].tip
    if not ways and lure == "POMOC":
        return LURES[lure].tip
    if ways and all(WAYS[w].talk for w in ways):
        return ("Rozłącz się i nie oddzwaniaj na ten numer. Zapytaj firmę lub urząd pod numerem z umowy, wcześniejszego rachunku "
                "albo karty, a policję pod 112.")
    if "TELEFON" in ways:
        return "Nie klikaj w link, nie kopiuj go i nie dzwoń pod podany numer. " + LURES[lure].tip
    return (_LINK if ways != ["LIST"] else "") + LURES[lure].tip

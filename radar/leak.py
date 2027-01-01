"""Jakie dane wyciekły: zamknięta lista rodzajów i trzy źródła, z których je bierzemy.

- newsy: AI (radar/ai.py) wskazuje rodzaje, ale znacznik powstaje tylko wtedy, gdy dany rodzaj jest
  naprawdę wymieniony w tytule albo opisie (EVIDENCE) — model nie może dopisać „PESEL” z własnej wiedzy,
- Have I Been Pwned: stała lista klas danych z ich API,
- własne zgłoszenia (reported/*.yaml): pole data_leaked. Opierają się na komunikacie firmy, więc ich lista
  wygrywa z oceną AI w całej sprawie (radar/companies.py).

Deklaracje z leak site'ów ransomware nie dostają znaczników: to niepotwierdzone słowa przestępców.
"""
from __future__ import annotations

import re

from .models import Item

# id → nazwa na stronie. Kolejność = od danych, które najbardziej narażają poszkodowanego.
KINDS: dict[str, str] = {
    "pesel": "PESEL",
    "dowod": "dowód lub paszport",
    "zdrowie": "dane medyczne",
    "karta": "karta płatnicza",
    "haslo": "hasło",
    "hash": "hash hasła",
    "konto": "numer konta",
    "adres": "adres",
    "telefon": "telefon",
    "email": "e-mail",
    "nazwisko": "imię i nazwisko",
    "urodzenie": "data urodzenia",
    "zakupy": "historia zakupów",
}

EVIDENCE: dict[str, re.Pattern] = {k: re.compile(rx, re.I) for k, rx in {
    "pesel": r"\bpesel",
    "dowod": r"dow(ód|od)\w* (osobist|tożsamo)|(numer|seri)\w*.{0,25}\bdowod|paszport|passport|\bid cards?\b|"
             r"identity (card|document)|dokument\w* tożsamo",
    "zdrowie": r"medyczn|zdrowot|o zdrowiu|stan\w* zdrowia|wynik\w* bada|diagnoz|medical|health",
    "karta": r"kart\w* (płatnicz|kredytow|bankow|debetow)|(dan\w+|numer\w*) kart\b|\bcvv|\bcvc\b|"
             r"(credit|debit|payment) cards?",
    "haslo": r"\bhas(ło|ła|eł|łem|łami|łach)\b|password",
    "hash": r"\bhas(h|z)(e|y|a|u|em|ów|om|ach|ami|es)?\b|skró\w* hase?ł|za(hash|hasz|szyfr)owan\w* has(ło|ła|eł)|"
            r"has(ło|ła|eł)\w* .{0,25}za(hash|hasz|szyfr)owan|(hashed|encrypted) password|password hash",
    "konto": r"(numer\w*|nr) (kont|rachunk)|rachunk\w* bankow|kont\w* bankow|\biban\b|bank account",
    "adres": r"\badres\w*\b(?! (e-?mail|mail|poczty|ip\b|url|www|stron))|(home|physical|postal|street) address",
    "telefon": r"telefon|phone",
    "email": r"e-?mail|adres\w* poczty|\bmail(e|i|a|em|ami|owe|owy|owych)?\b",
    "nazwisko": r"nazwisk|\bimi(ę|ona|on|enia)\b|\b(full |first |last |sur)?names?\b",
    "urodzenie": r"urodz|birth",
    "zakupy": r"zamówie|zakup|transakcj|purchase|\borders?\b|order history",
}.items()}

# klasy danych z API Have I Been Pwned (po angielsku, stały słownik po ich stronie)
_HIBP = {
    "Government issued IDs": "dowod", "Passport numbers": "dowod", "Identity card numbers": "dowod",
    "Personal health data": "zdrowie", "Health insurance information": "zdrowie",
    "Credit cards": "karta", "Partial credit card data": "karta", "Credit card CVV": "karta",
    "Passwords": "haslo", "Bank account numbers": "konto", "Physical addresses": "adres",
    "Phone numbers": "telefon", "Email addresses": "email", "Names": "nazwisko",
    "Dates of birth": "urodzenie", "Purchases": "zakupy", "Transactions": "zakupy",
}


_PLAIN = re.compile(r"\bjawn|otwart\w+ tek|niezaszyfrowan|niezahas|plain ?text", re.I)


def _hashes(kinds: set[str], text: str) -> set[str]:
    """Hash to nie hasło: gdy tekst mówi o hashach, „hasło” zostaje tylko przy wzmiance o hasłach jawnych."""
    if kinds & {"haslo", "hash"} and EVIDENCE["hash"].search(text):
        return (kinds | {"hash"}) - (set() if _PLAIN.search(text) else {"haslo"})
    return kinds


# PESEL i dokument w jednym wyliczeniu; „zastrzeż PESEL i dowód” to porada
_WITH_ID = re.compile(r"\bpesel\w*(,| i| oraz)[^.!?]{0,40}(dokument\w* tożsamo|dow(ód|od)\w* (osobist|tożsamo)|numer\w* dowod|paszport)"
                      r"|(dokument\w* tożsamo\w*|dow(ód|od)\w* osobist\w*|paszport\w*)(,| i| oraz)[^.!?]{0,30}\bpesel", re.I)
_ADVICE = re.compile(r"zastrze[gż]|\bnie (wyciek|objął|obejmuje|dotyczy|zawiera)|bezpieczne", re.I)


def validate(value, text: str) -> list[str]:
    """Rodzaje z odpowiedzi modelu („pesel, adres” albo lista): tylko z KINDS i tylko wymienione w tekście."""
    if isinstance(value, str):
        value = re.split(r"[,;|\s]+", value)
    if not isinstance(value, list):
        return []
    asked = {v.strip().lower() for v in value[:40] if isinstance(v, str)}
    found = _hashes({k for k in KINDS if k in asked and EVIDENCE[k].search(text)}, text)
    if "pesel" in found and any(_WITH_ID.search(s) and not _ADVICE.search(s) for s in re.split(r"(?<=[.!?])\s", text)):
        found.add("dowod")          # AI bywa, że z „numery PESEL i dane dokumentów tożsamości” przepisze tylko pierwsze
    return [k for k in KINDS if k in found]


def leaked(i: Item) -> list[str]:
    """Rodzaje danych wpisu, w kolejności KINDS. [] = wpis o tym nie mówi."""
    if i.kind == "reported":
        names = i.extra.get("data_leaked")
        text = " ; ".join(str(n) for n in names) if isinstance(names, list) else ""
        found = _hashes({k for k in KINDS if EVIDENCE[k].search(text)}, text)
        return [k for k in KINDS if k in found]
    if i.kind != "news":
        return []
    if i.source == "hibp":
        classes = {c.strip() for c in i.summary.split(" · ")[-1].split(",")}
        found = {_HIBP[c] for c in classes if c in _HIBP}
        return [k for k in KINDS if k in found]
    a = i.extra.get("ai") or {}
    data = a.get("data") if a.get("cat") == "incydent" else None
    if a.get("data_set") and isinstance(data, list):        # lista z ratings.json: wpisał ją człowiek po przeczytaniu artykułu
        return [k for k in KINDS if k in data]
    # sprawdzane też tutaj: zaostrzenie EVIDENCE działa od razu na wpisy ocenione wcześniej
    text = " ".join([i.title, str(i.extra.get("orig_title") or ""), i.summary or ""])
    kinds = validate(data, text) if isinstance(data, list) else []
    # rodzaje przeczytane z początku artykułu (radar/article.py), już sprawdzone z jego tekstem
    lead = (i.extra.get("lead") or {}).get("data")
    if a.get("cat") == "incydent" and isinstance(lead, list):
        kinds = [k for k in KINDS if k in kinds or k in lead]
    return kinds


def union(items: list[Item], kinds_of=leaked) -> dict[str, int]:
    """{rodzaj: ile wpisów o nim mówi}, w kolejności KINDS."""
    per = [set(kinds_of(i)) for i in items]
    return {k: n for k in KINDS if (n := sum(k in p for p in per))}

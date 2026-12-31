"""Ocena wpisów modelem językowym (Cloudflare Workers AI, darmowy przydział dzienny).

Dla każdego NOWEGO newsa radar ustala, czym jest wpis (typ):
  wyciek | atak   nowe zdarzenie, zaczyna sprawę
  dalej           dalszy ciąg znanej sprawy (cases: id wpisu, od którego się zaczęła)
  kara            kara, wyrok albo odszkodowanie
  nie             to nie zdarzenie: porady, statystyki, reklama, temat spoza strony
Do tego firma (firm) i rodzaje danych (data, radar/leak.py), a prob = „prawdopodobnie ta sprawa”.

Kolejność: ręczna ocena (radar/ratings.py) → bliźniak o tym samym tytule → reguły (radar/cases.py) → AI z pytaniem
z radar/prompt.py. Wynik trafia do item.extra["ai"] i zostaje w stanie: ten sam wpis nie jest wysyłany drugi raz.
Z typu i treści kod wylicza cat (incydent | inne) i attack; starsze oceny mają też cat poradnik i reklama.
Wpisy z oceną starszej wersji (VERSION) i archiwalne bez oceny przechodzą przez model raz, porcjami
(recheck_items); do tego czasu obowiązuje poprzednia ocena.
Bez sekretów CF_ACCOUNT_ID i CF_AI_TOKEN działają same reguły.
Gdy Cloudflare nie odpowie, a jest sekret GEMINI_API_KEY, to samo pytanie dostaje Gemini (connect, radar/gemini.py).

Bezpieczeństwo (treść feedów jest niezaufana):
- tytuły i opisy idą do modelu jako dane, a prompt każe ignorować polecenia w nich,
- odpowiedź przechodzi ścisłą walidację: kod tylko z listy, sprawa tylko z numerów pokazanych w tym pytaniu, firma tylko
  z dozwolonych znaków, do 60 znaków i MUSI występować we wpisie (model nie może jej wymyślić ani „podrzucić”
  z cudzego wpisu),
- wpis trafia do znanej sprawy bez zastrzeżeń tylko wtedy, gdy pada w nim jej nazwa; inaczej jest „prawdopodobnie”,
  a z nieznaną nazwą w tytule zostaje osobno na liście (resolve),
- z odpowiedzi modelu nie bierzemy żadnych linków ani HTML-a; wszystko jest i tak escapowane,
- wpis, który wygląda na polecenie dla modelu, jest oceniany sam (batches), więc nie wpływa na inne,
- z odpowiedzi z błędem bierzemy tylko numer (ApiError), nigdy tekst,
- najgorszy skutek prompt injection: źle oceniony ten jeden wpis; ukryte wpisy da się podejrzeć.
"""
from __future__ import annotations

import json
import logging
import os
import re
import time
from collections import Counter
from datetime import timedelta
from functools import lru_cache

import requests

from . import prompt
from .budget import LimitReached, neurons, tokens
from .cases import another_event, COMPARED, LOOT, SAME_TRAITS, SAME_WAVE, Case, Cases, _initials as initials, clip as _clip, text_of
from .gemini import MODEL as GEMINI_MODEL, Gemini, GeminiError
from .group import firm_key, fold, not_victim, same_word, split_firms
from .journal import NO_KEYS, Journal
from .leak import validate
from .models import Item, parse_iso
from .prompt import INJECTION as _INJECTION, suspicious as _suspicious

log = logging.getLogger(__name__)

VERSION = 5             # podniesienie = jednorazowa ponowna ocena wszystkich wpisów (recheck_items)
CATS = ("incydent", "poradnik", "reklama", "inne")
ATTACKS = ("wyciek", "ransomware", "ddos", "wlamanie", "phishing", "inne")
DEFAULT_MODEL = "@cf/meta/llama-3.3-70b-instruct-fp8-fast"
MAX_TRIES = 3            # tyle przebiegów próbujemy z wpisem, którego model nie oddał poprawnie
TEXT_LIMIT = 300

_ACCOUNT = re.compile(r"^[0-9a-f]{32}$")
_MODEL = re.compile(r"^@(cf|hf)/[A-Za-z0-9._\-]+/[A-Za-z0-9._\-]+$")
_FIRM = re.compile(r"^[\w][\w .,&+'’()\-/]{0,58}[\w.)]$|^\w$", re.UNICODE)
_WORDS = re.compile(r"\w+", re.UNICODE)


# ───────────────────────────── walidacja ─────────────────────────────

def _source_text(i: Item, lead: str = "") -> str:
    return text_of(i, lead).casefold()


# „Państwowy instytut poinformował o ataku”: samo „Instytut” mówi, czym jest ofiara, a nie jak się nazywa
_SORTS = {"instytut", "ministerstwo", "schronisko", "hotel", "szpital", "klinika", "przychodnia", "bank", "urzad", "gmina", "starostwo", "szkola",
          "uczelnia", "uniwersytet", "sad", "sklep", "firma", "spolka", "fundacja", "muzeum", "teatr", "biblioteka", "parafia", "operator"}


def _is_name(firm: str) -> bool:
    """„2 polskie spółki energetyczne”, „urząd skarbowy” to opis, a nie nazwa (nazwa małymi: tylko domena)."""
    return (any(c.isupper() for c in firm) or "." in firm) and not not_victim(firm) and fold(firm) not in _SORTS


def valid_firm(firm, i: Item, lead: str = "") -> str | None:
    """Firma z odpowiedzi modelu — tylko jeśli ma bezpieczny kształt i występuje w treści wpisu."""
    if not isinstance(firm, str):
        return None
    firm = " ".join(firm.split())
    if not firm or len(firm) > 60 or not _FIRM.match(firm) or firm.replace(" ", "").isdigit():
        return None
    text = _source_text(i, lead)
    if not _is_name(firm):
        return None
    # każde słowo nazwy musi być w tytule/opisie jako całe słowo, w dowolnej odmianie
    tokens = {fold(w) for w in _WORDS.findall(text)}
    words = [fold(w) for w in _WORDS.findall(firm)]
    words = [w for w in words if len(w) >= 3] or words
    if not words or not all(any(same_word(w, t) for t in tokens) for w in words):
        # AI rozwinęło skrót, który zna z innego wpisu: w tekście stoi „KIR”, a w odpowiedzi „Krajowa Izba Rozliczeniowa”
        short = initials(firm)
        return next((w for w in _WORDS.findall(text_of(i, lead)) if w in short and not not_victim(w)), None)
    return firm


def _extract_json(text: str):
    """Tryb bez schematu: model może dodać tekst wokół JSON-a — bierzemy pierwszy obiekt/tablicę."""
    text = text.strip()
    try:
        return json.loads(text)
    except ValueError:
        pass
    starts = [k for k in (text.find("{"), text.find("[")) if k >= 0]
    if not starts:
        raise ValueError("brak JSON w odpowiedzi")
    k = min(starts)
    end = text.rfind("}" if text[k] == "{" else "]")
    return json.loads(text[k:end + 1])


def _rows(payload) -> list:
    if isinstance(payload, str):
        payload = _extract_json(payload)
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in ("wyniki", "items", "results"):
            if isinstance(payload.get(key), list):
                return payload[key]
    raise ValueError("odpowiedź bez listy wyników")


# ───────────────────────────── od odpowiedzi do oceny ─────────────────────────────

_RANSOM = re.compile(r"ransom|\bokup(u|em|ie)?\b|szyfrując\w+|zaszyfrowa(li|ł[ay]?|no|ne) (dane|pliki|serwer|system|komputer)", re.I)
_DDOS = re.compile(r"\bddos\b", re.I)
_PHISH = re.compile(r"phishing|podszy[wł]", re.I)
_LEAK = re.compile(r"\bwyci(ek|ec)\w*|wykrad|skradz|skradł|kradzie\w+ dan|ujawni\w+ dan|data breach|\bleak|stolen", re.I)


# „nie doszło do wycieku”, „sprawdzają, czy doszło do wycieku”: wyciek zaprzeczony albo niepotwierdzony
_NO_LEAK = re.compile(r"\b(nie doszło do|nie stwierdzono|bez|wyklucz\w+) (\w+ )?(wycieku|kradzieży)( danych)?"
                      r"|\b(sprawdza|ustala|wyjaśnia|bada|weryfikuj|analizuj)\w*[^.?!]{0,40}\bczy\b[^.?!]{0,60}"
                      r"\b(wyci(ek|ec)|wykrad|skradz|kradzie|narusz)\w*( ochrony)?( danych| dane)?", re.I)


def sure(text: str) -> str:
    """Tekst bez zdań o wycieku, którego nie było albo nikt go jeszcze nie potwierdził, i bez kradzieży pieniędzy."""
    return LOOT.sub(" ", _NO_LEAK.sub(" ", text))


def attack_type(typ: str, text: str, case: Case | None = None) -> str:
    """Rodzaj ataku z treści wpisu; gdy wpis o nim nie mówi, z początku sprawy. Modelu o to nie pytamy."""
    if typ in ("kara", "nie"):
        return "inne"
    if _RANSOM.search(text):
        return "ransomware"
    if _DDOS.search(text):
        return "ddos"
    if typ == "wyciek" or _LEAK.search(sure(text)):
        return "wyciek"
    if typ == "atak":
        return "phishing" if _PHISH.search(text) else "wlamanie"
    old = (case.root.extra["ai"].get("attack") if case else None) or "inne"
    return "wlamanie" if old == "ransomware" else old      # o okupie musi mówić sam wpis


def _verdict(typ: str, attack: str, cases: list[str], firm: str | None, data: list[str], by: str, prob: bool = False) -> dict:
    return {"v": VERSION, "typ": typ, "cat": "inne" if typ == "nie" else "incydent", "firm": firm, "date": None,
            "attack": attack, "data": data, "by": by, **({"cases": cases} if cases else {}), **({"prob": True} if prob else {})}


def _follow(i: Item, found: list[Case], data: list[str], by: str, prob: bool = False, firm: str | None = None) -> dict:
    """Dalszy ciąg. Niepewny wpis nie dostaje firmy, więc nie trafia na jej stronę."""
    names = None if prob else firm or ", ".join(dict.fromkeys(c.firm for c in found if c.firm)) or None
    return _verdict("dalej", attack_type("dalej", _source_text(i), found[0]), [c.key for c in found], names, data, by, prob)


def by_rule(i: Item, cases: Cases) -> dict | None:
    """Ocena bez AI: oczywisty szum albo tytuł wymieniający tylko znane, bieżące sprawy. None = niech oceni AI."""
    if _noise(i, cases.victims):
        return _verdict("nie", "inne", [], None, [], "regula")
    found = cases.rule(i)
    if (owner := cases.same_owner(i)) and owner not in (found or ()):       # „atak na właściciela Przelewy24”: ofiarą nie są Przelewy24
        return _follow(i, [owner], [], "regula", prob=owner not in cases.named(i.title[:TEXT_LIMIT], i.published_dt))
    if found:
        return _follow(i, found, [], "regula")
    same = cases.same_story(i)
    return _follow(i, [same], [], "regula", prob=True) if same else None


def resolve(i: Item, a: prompt.Answer, q: prompt.Question, cases: Cases, lead: str = "", stats: Counter | None = None) -> dict:
    """Odpowiedź modelu sprawdzona z treścią wpisu i listą spraw. W razie wątpliwości wpis zostaje na wierzchu:
    model może się pomylić, a nowy wyciek schowany pod cudzą sprawą to najgorszy błąd."""
    stats = stats if stats is not None else Counter()
    when, title = i.published_dt, i.title[:TEXT_LIMIT]
    if a.typ == "nie":
        return _verdict("nie", "inne", [], None, [], "ai")
    data = validate(a.data, _source_text(i))
    names = [n for p in split_firms(a.firm) if (n := valid_firm(p, i, lead))]
    if a.firm and not names:
        stats["firma_odrzucona"] += 1
    firm = ", ".join(names)[:120] or None

    shown: dict[str, Case] = {}
    for kind, n in a.refs:
        if kind == "S" and 1 <= n <= len(q.refs):
            shown[q.refs[n - 1].key] = q.refs[n - 1]
        elif kind == "W" and 1 <= n <= len(q.batch) and q.batch[n - 1] is not i:    # sprawa z tej samej paczki
            for key in (q.batch[n - 1].extra.get("ai") or {}).get("cases") or []:
                if key in cases.all:
                    shown[key] = cases.all[key]
        else:
            stats["zła_sprawa"] += 1
    # firma podana z nazwy też wskazuje sprawę: model nie musiał zauważyć jej na liście
    mine = {c.key: c for n in names if (c := cases.of_firm(n, when))}

    if a.typ == "kara":
        found = list((shown or mine).values())
        if named := cases.mentions(text_of(i, lead), found):
            return _verdict("kara", "inne", [c.key for c in named], firm or named[0].firm, data, "ai")
        if found and not found[0].firm and not cases.strangers(title, found):       # „lekarz ukarany”: sprawa bez nazwy
            return _verdict("kara", "inne", [found[0].key], None, data, "ai", True)
        if not names and (same := cases.same_penalty(i)):       # „30 mln zł kary dla sieci laboratoriów”: ta sama kwota co ALAB
            return _verdict("kara", "inne", [same.key], None, data, "ai", True)
        return _verdict("kara", "inne", [i.id], firm, data, "ai")

    if a.typ == "dalej":
        found = list((shown or mine).values())
        named = cases.mentions(text_of(i, lead), found)
        if any(cases.new_event(i, c, lead) for c in named):         # ta sama firma, ale inne zdarzenie
            return _verdict("atak", attack_type("atak", _source_text(i)), [i.id], firm or named[0].firm, data, "ai")
        if named:
            return _follow(i, named, data, "ai", a.prob)
        # model wskazał złą sprawę, ale tytuł sam wymienia znaną i żadnej obcej: „ALAB ma zapłacić 30 mln zł”
        if not COMPARED.search(title) and (named := cases.named(title, when, cases.ACTIVE)) and not cases.strangers(title, named):
            return _follow(i, named, data, "ai", a.prob)
        first = found[0] if found else None
        if first and not first.firm and names:                  # sprawa bez nazwy właśnie ją dostała
            return _follow(i, [first], data, "ai", a.prob, firm)
        # bez nazwy we wpisie: tylko sprawa, którą sam kod uważa za podobną, i bez obcej nazwy w tytule
        if first and first in cases.similar(i, lead) and not cases.foreign(title, found, by_ai=not names) and not cases.other_victim(title, first):
            return _follow(i, [first], data, "ai", prob=True)
        if not names and (same := cases.same_penalty(i)):
            return _follow(i, [same], data, "ai", prob=True)
        stats["osobno"] += 1        # brak sprawy albo w tytule stoi obca nazwa
        return _verdict("dalej", attack_type("dalej", _source_text(i)), [i.id], firm, data, "ai")

    known = [c for c in mine.values() if when - c.last <= cases.ACTIVE]
    if names and len(known) == len({firm_key(n) for n in names}):
        fresh = any(when - c.first > SAME_WAVE and (another_event(title) or set(data) - set(c.kinds))
                    or cases.new_event(i, c, lead) for c in known)
        if not fresh:               # „nowy” wyciek firmy, o której od kilku dni piszą wszyscy
            stats["scalone"] += 1
            return _follow(i, known, data, "ai", firm=firm)
    return _verdict(a.typ, attack_type(a.typ, _source_text(i)), [i.id], firm, data, "ai", a.prob)


# ───────────────────────────── Cloudflare ─────────────────────────────

# developers.cloudflare.com/workers-ai/platform/errors; 4006 nie ma w tabeli, ale API oddaje go przy wyczerpanym przydziale
MEANING = {
    3036: "Cloudflare: dzienny przydział wyczerpany",
    4006: "Cloudflare: dzienny przydział wyczerpany",
    3040: "Cloudflare: brak wolnych mocy",
    3023: "Cloudflare: konto zablokowane",
    5028: "Cloudflare: model wycofany",
    5035: "Cloudflare: model tylko w płatnym planie",
}


class ApiError(RuntimeError):
    """Kod HTTP i numer błędu Cloudflare. Tylko liczby i nasz opis, nigdy tekst z odpowiedzi."""
    def __init__(self, status: int, code: int | None = None):
        super().__init__(f"HTTP {status}" + (f", kod {code}" if code is not None else "")
                         + (f", {MEANING[code]}" if code in MEANING else ""))
        self.status, self.code = status, code


def reason(e: Exception) -> str:
    """Powód do dziennika (radar/journal.py): zawsze nasz opis, nigdy tekst cudzego błędu."""
    if isinstance(e, (ApiError, GeminiError, BothFailed)):
        return str(e)
    if isinstance(e, LimitReached):
        return "dzienny bezpiecznik radaru (ai.daily_neurons)"
    if isinstance(e, requests.ConnectionError):
        return "brak połączenia z Cloudflare"
    if isinstance(e, requests.Timeout):
        return "Cloudflare nie odpowiedział na czas"
    if type(e) is RuntimeError and str(e) in ("za wolno", "success=false"):
        return {"za wolno": "skończył się czas na ten etap"}.get(str(e), "Cloudflare zgłosił błąd bez kodu")
    return NO_ANSWER if isinstance(e, ValueError) else f"błąd {type(e).__name__}"


class BothFailed(RuntimeError):
    """Nie odpowiedział ani Cloudflare, ani zapas. Tylko nasze opisy z reason()."""
    def __init__(self, primary: Exception, backup: Exception):
        super().__init__(f"{reason(primary)}; {reason(backup)}")


NO_ANSWER = "odpowiedź przyszła, ale bez poprawnego wyniku"


def _error_code(r) -> int | None:
    """errors[0].code z odpowiedzi Cloudflare: sam numer; cokolwiek innego pomijamy."""
    try:
        code = r.json()["errors"][0]["code"]
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        return None
    return code if type(code) is int and 0 <= code <= 99_999 else None


# Modele z rozumowaniem: prosimy o krótkie i zostawiamy na nie miejsce (tokeny rozumowania liczą się do limitu
# odpowiedzi). Dokumentacja Cloudflare nie opisuje tych pól dokładnie, więc drugie podejście
# (JSON bez schematu) idzie bez nich: gdy model je odrzuci, i tak odpowie.
OPTIONS: dict[str, dict] = {
    "@cf/openai/gpt-oss-120b": {"extra_tokens": 3000, "body": {"reasoning_effort": "low"}},
    "@cf/openai/gpt-oss-20b": {"extra_tokens": 3000, "body": {"reasoning_effort": "low"}},
    "@cf/google/gemma-4-26b-a4b-it": {"extra_tokens": 3000, "body": {"chat_template_kwargs": {"enable_thinking": False}}},
}


def _content(rows: list[dict] | str) -> str:
    return rows if isinstance(rows, str) else json.dumps(rows, ensure_ascii=False)


def _post(session: requests.Session, account: str, token: str, model: str,
          system: str, rows: list[dict] | str, json_schema: dict | None, max_tokens: int, timeout: float = 120):
    """Jedno zapytanie → (odpowiedź, tokeny wejścia, tokeny wyjścia); tokeny None, gdy API ich nie podało.
    json_schema=None: zwykła odpowiedź tekstowa. rows jako tekst: pytanie z radar/prompt.py, wysyłane bez zmian."""
    opts = OPTIONS.get(model, {})
    body = {"messages": [{"role": "system", "content": system},
                         {"role": "user", "content": _content(rows)}],
            "max_tokens": max_tokens + opts.get("extra_tokens", 0), "temperature": 0}
    if json_schema:
        body["response_format"] = {"type": "json_schema", "json_schema": json_schema}
    if json_schema or isinstance(rows, str):
        body.update(opts.get("body", {}))
    r = session.post(
        f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{model}",
        headers={"Authorization": f"Bearer {token}"}, json=body,
        timeout=timeout, allow_redirects=False)
    if r.status_code != 200:
        # bez treści odpowiedzi w logu — mogłaby zawierać echo zapytania
        raise ApiError(r.status_code, _error_code(r))
    body = r.json()
    if not body.get("success", False):
        raise RuntimeError("success=false")
    return _read_result(body.get("result"))


def _read_result(result) -> tuple[object, int | None, int | None]:
    """Trzy kształty odpowiedzi: {response}, {choices: [{message}]} i {output: [{content: [{text}]}]}."""
    result = result if isinstance(result, dict) else {}
    out = result.get("response")
    if out is None and isinstance(result.get("choices"), list) and result["choices"]:
        out = ((result["choices"][0] or {}).get("message") or {}).get("content")
    if out is None and isinstance(result.get("output"), list):
        out = "".join(c.get("text") or "" for o in result["output"] if isinstance(o, dict) and o.get("type") == "message"
                      for c in o.get("content") or [] if isinstance(c, dict))
    u = result.get("usage") if isinstance(result.get("usage"), dict) else {}

    def count(*names: str) -> int | None:
        return next((int(u[n]) for n in names if isinstance(u.get(n), (int, float)) and u[n] > 0), None)
    return out, count("prompt_tokens", "input_tokens"), count("completion_tokens", "output_tokens")


def credentials() -> tuple[str, str] | None:
    account, token = os.getenv("CF_ACCOUNT_ID", "").strip(), os.getenv("CF_AI_TOKEN", "").strip()
    if not account or not token:
        return None
    if not _ACCOUNT.match(account):
        log.warning("AI: CF_ACCOUNT_ID ma zły format (32 znaki hex) — pomijam klasyfikację")
        return None
    return account, token


def cloudflare(cfg: dict, session: requests.Session):
    """call(system, rows, schemat | None, max_tokens) → odpowiedź; None bez sekretów albo przy złym modelu."""
    creds = credentials()
    if not creds:
        return None
    model = cfg.get("model") or DEFAULT_MODEL
    if not _MODEL.match(model) or ".." in model:
        log.warning("AI: niepoprawna nazwa modelu w config.yaml — pomijam klasyfikację")
        return None
    budget, usage, journal = cfg.get("_budget"), cfg.get("_usage"), cfg.get("_journal") or Journal()

    def ask(system: str, rows: list[dict] | str, js: dict | None, max_tokens: int):
        tok_in = tokens(system) + tokens(_content(rows))
        if budget and not budget.allows(neurons(model, tok_in, max_tokens // 2), backlog=bool(cfg.get("_backlog"))):
            raise LimitReached("dzienny bezpiecznik neuronów")
        left = cfg["_deadline"] - time.monotonic() if cfg.get("_deadline") else 120
        if left <= 0:
            raise RuntimeError("za wolno")
        start, out, real_in, real_out = time.monotonic(), None, None, None
        journal.request()
        try:
            out, real_in, real_out = _post(session, *creds, model, system, rows, js, max_tokens, min(120, max(5, left)))
        except (ApiError, requests.ConnectionError):
            tok_in, real_out = 0, 0              # odrzucone zapytanie nic nie kosztuje
            raise
        finally:
            text = out if isinstance(out, str) else json.dumps(out, ensure_ascii=False)
            a = tok_in if real_in is None else real_in
            b = real_out if real_out is not None else (tokens(text) if out is not None else max_tokens // 2)
            cost = neurons(model, a, b)
            journal.cost(cost)
            if budget:
                budget.add(cost)
            if usage is not None:
                usage.update({"in": a, "out": b, "neurons": cost, "ms": int(1000 * (time.monotonic() - start)),
                              "estimated": int(real_in is None and a > 0)})
        return out
    return ask


def connect(cfg: dict, session: requests.Session):
    """Jak cloudflare(), ale z zapasem: gdy Cloudflare nie odpowie, to samo pytanie dostaje Gemini.

    Zapas to cfg["_backup"] (radar/gemini.py); bez niego działa sam Cloudflare. Po odmowie Cloudflare nie pytamy go
    już do końca przebiegu. Odpowiedź w złym formacie to nie odmowa i nie uruchamia zapasu."""
    backup: Gemini | None = cfg.get("_backup")
    only_gemini = GEMINI_MODEL.match(str(cfg.get("model") or ""))
    primary = None if only_gemini else cloudflare(cfg, session)
    if backup is None:
        return primary
    journal = cfg.get("_journal") or Journal()

    def ask(system: str, rows: list[dict] | str, js: dict | None, max_tokens: int):
        failed = backup.primary
        if primary and not failed:
            try:
                return primary(system, rows, js, max_tokens)
            except Exception as e:
                if js and no_schema(e):
                    raise           # najpierw to samo pytanie bez schematu, dalej do Cloudflare
                failed = e
                # własny bezpiecznik neuronów zależy od pytania, a odmowa Cloudflare dotyczy wszystkich
                if not isinstance(e, LimitReached) and not no_schema(e):
                    backup.primary = e
                log.info("AI: Cloudflare nie odpowiedział (%s), pytam Gemini", reason(e))
        try:
            return backup.ask(session, journal, system, rows, js, max_tokens)
        except GeminiError as e:
            if failed is None or (js and no_schema(e)):
                raise
            raise BothFailed(failed, e) from None
    return ask


def no_schema(e: Exception) -> bool:
    """Model nie zna JSON Mode albo nie umiał spełnić schematu — pytamy jeszcze raz zwykłym tekstem."""
    return isinstance(e, (ApiError, GeminiError)) and e.status in (400, 422, 424)


def needs(i: Item) -> bool:
    a = i.extra.get("ai") or {}
    i.extra.pop("ai_try", None)    # licznik z pierwszej wersji (pusta lista od modelu) — próbujemy od nowa
    return i.kind == "news" and a.get("v") != VERSION and i.extra.get("ai_fail", 0) < MAX_TRIES


def _keep_firm(new: dict, old: dict | None) -> dict:
    """Przy ponownej ocenie ustalonej wcześniej firmy nie gubimy (też wpisanej ręcznie: „Sieć laboratoriów z karą” → ALAB)."""
    firm = (old or {}).get("firm")
    if firm and not new["firm"] and new["cat"] == "incydent" and not new.get("prob") and _is_name(firm):
        new["firm"] = firm
    return new


@lru_cache(maxsize=4096)
def _title_key(title: str, orig: str, summary: str) -> str | None:
    if _INJECTION.search(f"{title} {orig} {summary}"):
        return None
    words = _WORDS.findall(fold(title))
    return " ".join(words) if len(words) >= 5 else None


def _twin_key(i: Item) -> str | None:
    """Ten sam artykuł z dwóch źródeł (serwis i Google News) ma identyczny tytuł. Krótkie, ogólne tytuły
    („Naruszenie ochrony danych”) nie wystarczą, żeby uznać wpisy za ten sam artykuł. Wpis wyglądający na
    prompt injection nie ma bliźniaków: jego ocena nie może przejść na cudzy wpis o tym samym tytule."""
    return _title_key(i.title, i.extra.get("orig_title") or "", _clip(i.summary))


def _same_article(a: Item, b: Item) -> bool:
    key = _twin_key(a)
    return bool(key) and a.id != b.id and key == _twin_key(b) and abs(a.published_dt - b.published_dt) <= timedelta(days=3)


def _twin_of(i: Item, rated: list[Item]) -> Item | None:
    twins = [r for r in rated if r.kind == "news" and (r.extra.get("ai") or {}).get("v") == VERSION and _same_article(i, r)]
    return max(twins, key=lambda r: len(_clip(r.summary)), default=None)


def _copy(twin: Item) -> dict:
    a = twin.extra["ai"]
    return {**a, "data": list(a.get("data") or []), **({"cases": list(a["cases"])} if a.get("cases") else {})}


def copy_from_twins(items: list[Item], rated: list[Item]) -> int:
    """Wpis o tym samym tytule, opublikowany do 3 dni od już ocenionego, dostaje jego ocenę bez pytania modelu."""
    n = 0
    for i in items:
        if needs(i) and (twin := _twin_of(i, rated)):
            i.extra["ai"] = _keep_firm(_copy(twin), i.extra.get("ai"))
            i.extra.pop("ai_fail", None)
            n += 1
    return n


def classify_items(items: list[Item], cfg: dict, session: requests.Session, call=None,
                   rated: list[Item] | None = None, stats: Counter | None = None, rules: bool = True) -> int:
    """Ocenia nieocenione newsy: najpierw za darmo (bliźniak, reguły), resztę AI, od najstarszego, żeby początek sprawy
    był znany przed jej dalszym ciągiem. Zwraca liczbę ocenionych.
    rated: wpisy już ocenione, z nich są bliźniaki i lista znanych spraw. rules=False: tylko AI (pomiar trafności)."""
    cfg = cfg or {}
    if not cfg.get("enabled", False):
        return 0
    copy_from_twins(items, [*items, *(rated or [])])
    todo = [i for i in items if needs(i)]
    if not todo:
        return 0
    todo = sorted(todo, key=lambda i: i.published_dt, reverse=True)[: int(cfg.get("max_per_run", 60))]     # najnowsze
    todo.sort(key=lambda i: i.published_dt)          # ale po kolei
    chosen = {i.id for i in todo}
    cases = Cases([i for i in {i.id: i for i in [*(rated or []), *items]}.values() if i.id not in chosen])
    journal, stage = cfg.get("_journal") or Journal(), cfg.get("_stage", "nowe wpisy")
    stats = Counter() if stats is None else stats
    size = max(1, min(int(cfg.get("batch", 15)), 25))
    ask = None if call else connect(cfg, session)
    leads_of = cfg.get("_leads") if call or ask else None       # początki artykułów: tylko gdy jest kogo pytać

    def note(batch: list[Item], ok, why: str) -> None:
        journal.record(stage, [i.title for i in batch], [i.id in ok for i in batch], why)

    def save(i: Item, verdict: dict) -> None:
        i.extra["ai"] = _keep_firm(verdict, i.extra.get("ai"))
        i.extra.pop("ai_fail", None)
        cases.add(i)

    form = cfg.get("_form") or prompt
    settle = getattr(form, "resolve", resolve)

    if call is None and ask is not None:
        def call(q: prompt.Question):
            return ask(form.SYSTEM, q.text, None, form.max_tokens(len(q.batch)))

    second = None       # drugi model pyta tylko o wpisy, które pierwszy chce ukryć
    if ask and cfg.get("second") and cfg["second"] != (cfg.get("model") or DEFAULT_MODEL):
        second = cloudflare({**cfg, "model": cfg["second"]}, session)

    def look_again(batch: list[Item], answers: dict, leads: dict) -> dict[int, tuple]:
        """{numer wpisu: (odpowiedź, pytanie)} od drugiego modelu dla wpisów z oceną NIE, gdy on widzi zdarzenie.
        Bez odpowiedzi drugiego modelu zostaje ocena pierwszego."""
        nonlocal second
        doubt = [n for n, a in sorted(answers.items()) if a.typ == "nie"]
        if not doubt or not second or getattr(cfg.get("_backup"), "primary", None):      # Cloudflare już dziś odmówił
            return {}
        few = [batch[n - 1] for n in doubt]
        q = form.build(few, cases, {i.id: leads[i.id] for i in few if i.id in leads})
        try:
            got = form.parse(second(form.SYSTEM, q.text, None, form.max_tokens(len(few))), len(few), Counter())
        except Exception as e:
            log.warning("AI: drugi model nie odpowiedział (%s)", reason(e))
            journal.record("drugie sprawdzenie", [i.title for i in few], [False] * len(few), reason(e))
            second = None
            return {}
        journal.record("drugie sprawdzenie", [i.title for i in few], [n in got for n in range(1, len(few) + 1)], NO_ANSWER)
        out = {doubt[n - 1]: (a, q) for n, a in got.items() if a.typ != "nie"}
        stats["drugi_model_pytany"] += len(few)
        stats["drugi_model_przywrócił"] += len(out)
        return out

    def send(batch: list[Item]) -> int | None:
        """Liczba ocenionych; None = AI nie odpowiada, reszta poczeka do następnego przebiegu (bez kar dla wpisów)."""
        leads = leads_of(batch) if leads_of else {}
        q = form.build(batch, cases, leads)
        try:
            raw = call(q)
        except Exception as e:      # sieć, limit dzienny (429), zły token
            stats["przerwane"] += 1
            stats["limit"] += int(isinstance(e, LimitReached) or getattr(e, "status", 0) == 429)
            log.warning("AI: zapytanie nieudane (%s), reszta poczeka do następnego przebiegu",
                        str(e)[:200] if isinstance(e, RuntimeError) else type(e).__name__)
            note(batch, (), reason(e))
            return None
        try:
            answers = form.parse(raw, len(batch), stats)
        except Exception as e:      # AI to dodatek, błąd nie blokuje zbierania
            stats["zły_format"] += 1
            log.warning("AI: zła odpowiedź (%s) dla paczki %d wpisów", type(e).__name__, len(batch))
            answers = {}
        ok = {batch[n - 1].id for n in answers}
        note(batch, ok, NO_ANSWER)
        again = look_again(batch, answers, leads)
        for n, i in enumerate(batch, 1):
            if n in again:              # modele się różnią: wpis zostaje na liście, oznaczony jako niepewny
                verdict = settle(i, again[n][0], again[n][1], cases, leads.get(i.id, ""), stats)
                save(i, verdict if verdict["typ"] == "nie" else {**verdict, "unsure": True})
            elif n in answers:
                save(i, settle(i, answers[n], q, cases, leads.get(i.id, ""), stats))
            else:
                i.extra["ai_fail"] = i.extra.get("ai_fail", 0) + 1
        stats["poprawne"] += len(ok)
        return len(ok)

    done, batch, stopped = 0, [], call is None
    skipped: list[Item] = []        # bez kluczy albo po odmowie AI działają dalej same reguły
    for k, i in enumerate(todo, 1):
        twin = _twin_of(i, [*(rated or []), *items])
        verdict = _copy(twin) if twin else by_rule(i, cases) if rules and not _suspicious(i) else None
        if verdict:
            save(i, verdict)
            stats["bliźniak" if twin else "reguły"] += 1
            done += 1
        elif stopped:
            skipped.append(i)
        elif _suspicious(i):        # wygląda na polecenie dla modelu: osobne pytanie
            n = send([i])
            done, stopped = done + (n or 0), n is None
        elif (n := next((n for n, b in enumerate(batch) if _same_article(i, b)), None)) is not None:
            if len(_clip(i.summary)) > len(_clip(batch[n].summary)):
                batch[n] = i        # pytamy o bliźniaka z dłuższym opisem (Google News nie ma opisu), drugi przepisze ocenę
        else:
            batch.append(i)
        if batch and not stopped and (len(batch) == size or k == len(todo)):
            n = send(batch)
            done, stopped, batch = done + (n or 0), n is None, []
    if batch and not stopped:       # ostatni wpis z listy był oceniony bez AI
        done += send(batch) or 0
    done += copy_from_twins(todo, items)
    if call is None and skipped:
        note(skipped, (), NO_KEYS)
        log.info("AI: brak CF_ACCOUNT_ID/CF_AI_TOKEN, %d wpisów bez oceny (działają reguły)", len(skipped))
    # same liczby, bez treści wpisów — wystarczą do diagnozy, gdy coś jest nie tak
    log.info("AI: diagnostyka %s", ", ".join(f"{k}={v}" for k, v in sorted(stats.items()) if v) or "-")
    log.info("AI: oceniono %d z %d wpisów", done, len(todo))
    return done


def _known_firm(case: Case, root: Item, cases: Cases) -> Case | None:
    """Wcześniejsza, bieżąca sprawa tej samej firmy, gdy AI założyło jej drugą. Gdy kontrola (radar/judge.py) uznała wpis
    za nowe zdarzenie albo choć jedna z firm nie ma swojej sprawy, żadna."""
    if not case.firm or any(x.extra["ai"].get("checked") for x in case.items):
        return None
    hits = [cases.current(n, root.published_dt) for n in split_firms(case.firm)]
    found = hits[0] if hits else None
    return found if found and found.first < case.first and all(h is found for h in hits) else None


def rejoin(items: list[Item], rated: list[Item]) -> list[Item]:
    """Wpis bez nazwy ofiary, oceniony wcześniej osobno, dołącza do sprawy, która pasuje dopiero teraz: gdy nazwa firmy albo
    szczegóły pojawiły się w późniejszych artykułach. Tak samo sprawa założona na markę, gdy ofiarą był jej właściciel.
    Razem z nim idą wpisy, które radar już do niego dołączył. Same reguły, bez pytania AI. Ręcznych ocen nie rusza."""
    # najpierw sprawy z nazwą: gdy ta sama firma ma dwie, łączą się, zanim wpis bez nazwy zacznie szukać swojej
    news = {i.id: i for i in [*rated, *items] if i.kind == "news" and (i.extra.get("ai") or {}).get("v") == VERSION}
    cases = Cases(list(news.values()))
    newest = max((i.published_dt for i in news.values()), default=None)
    changed = []
    for key, case in sorted(cases.all.items(), key=lambda c: (not c[1].forms, c[1].first)):
        root = news.get(key)
        if (not root or root.extra.get("listed")        # wpis z listy incydentów szuka swojej sprawy sam, w radar/listed.py
                # stary artykuł, który Google News podało dopiero teraz, też dostaje swoje dni na znalezienie sprawy
                or newest - max(root.published_dt, parse_iso(root.first_seen)) > 2 * SAME_TRAITS
                or any(x.extra["ai"]["by"] == "reczna" or x.extra["ai"]["cases"] != [key] for x in case.items)):
            continue            # ręczna ocena
        if any(x.extra["ai"]["typ"] == "kara" for x in case.items):
            # kara bez nazwy ukaranego: późniejszy artykuł podał tę samą kwotę i nazwę
            same = None if case.forms or key != root.id else cases.same_penalty(root)
            if same and same.forms:
                del cases.all[key]
                for x in case.items:
                    x.extra["ai"] = _follow(x, [same], list(x.extra["ai"].get("data") or []), x.extra["ai"]["by"], prob=True)
                    same.add(x)
                    changed.append(x)
            continue
        del cases.all[key]
        sure = None if case.forms else cases.rule(root)         # tytuł sam wymienia ofiarę
        found = sure[0] if sure and len(sure) == 1 else cases.same_owner(root) if case.forms else cases.same_story(root)
        if not found and case.forms and (told := cases.told_by(case.firm or "", root.published_dt)):
            found, told_so = told, True         # „Salling Group” to właściciel Netto: ofiara ta sama, tylko pod inną nazwą
        elif not found and (mine := _known_firm(case, root, cases)):
            found, told_so = mine, True
        else:
            told_so = False
        if found and not case.forms and not found.forms and (found.first, found.key) > (case.first, key):
            found = None        # obie bez nazwy: młodsza dołącza do starszej, a nie odwrotnie
        own_site = bool(found) and not case.forms and cases.same_site(root) is found
        if not found or any(cases.new_event(x, found) or another_event(x.title[:TEXT_LIMIT]) if told_so else
                            not cases.may_join(x, found) if case.forms else cases.foreign(x.title[:TEXT_LIMIT], [found], by_ai=own_site) for x in case.items):
            cases.all[key] = case
            continue
        for x in case.items:
            old = x.extra["ai"]
            x.extra["ai"] = {**_follow(x, [found], list(old.get("data") or []), old["by"], prob=x is not root or not sure or len(sure) > 1),
                             **{k: old[k] for k in ("people", "unsure") if k in old}}
            found.add(x)
            changed.append(x)
    if changed:
        log.info("AI: do znanych spraw dołączyło później %d wpisów", len(changed))
    return changed


def recheck_items(items: list[Item], cfg: dict, session: requests.Session, call=None) -> list[Item]:
    """Zaległe: wpisy z oceną starej wersji albo archiwalne bez oceny — recheck_per_run na przebieg,
    od najnowszych. Nowe wpisy idą przed nimi, osobnym limitem. Zwraca wpisy, które się zmieniły."""
    cfg = cfg or {}
    limit = int(cfg.get("recheck_per_run", 40))
    if not cfg.get("enabled", False) or limit <= 0:
        return []
    todo = [i for i in items if needs(i)]
    if not todo:
        return []
    batch = todo[:limit]
    classify_items(batch, {**cfg, "max_per_run": limit, "_backlog": True, "_stage": "zaległe wpisy"}, session, call, rated=items)
    log.info("AI: zaległe wpisy — zostało %d z %d", sum(needs(i) for i in todo), len(todo))
    return batch


class Hide(tuple):
    """Ukrywane kategorie (config.yaml → ai.hide) razem z nazwami firm, o których incydentach już wiemy."""
    victims: tuple[tuple[str, ...], ...] = ()

    @classmethod
    def build(cls, cats, items: list[Item]) -> "Hide":
        out = cls(cats or ())
        names = {p for i in items if i.kind == "news" and (a := i.extra.get("ai") or {}).get("cat") == "incydent"
                 for p in re.split(r"\s*,\s*", a.get("firm") or "") if _is_name(p)}
        words = {tuple(fold(w) for w in _WORDS.findall(n) if len(w) >= 3) for n in names}
        out.victims = tuple(sorted(w for w in words if w))
        return out


def hidden(i: Item, hide: Hide | list[str] | tuple[str, ...]) -> bool:
    """Wpis, który AI uznało za poradnik, reklamę albo rzecz nie na temat (kategorie z config.yaml → ai.hide).
    W razie wątpliwości pokazujemy: zbędny wpis przeszkadza mniej niż przegapiona sprawa."""
    a = i.extra.get("ai") or {}
    if not a:       # AI jeszcze nie oceniło (np. Cloudflare odrzuca zapytania): tylko oczywiste przypadki
        return i.kind == "news" and bool(hide) and _noise(i, getattr(hide, "victims", ()))
    return (i.kind == "news" and a.get("cat") in set(hide or ())
            and not _doubtful(i, a, getattr(hide, "victims", ())))


# atak lub kradzież danych nazwane wprost; samo „wyciekł”, „incydent” i „zhakował” za często dotyczą gier i telefonów
_ATTACK = re.compile(r"cyberatak|cybernapad|ransomware|\batak\w* hakersk|\bhakerz|\bhakerów|zhakowan|zhackowan"
                     r"|wyciek\w* danych|wyciekły dane|kradzież\w* danych|kradzieży danych|wykrad\w+ dan", re.I)
# coś się stało, a nie „co by było, gdyby”: „wyciekły dane z…”, „kolejny cyberatak”, „cyberataki na koncerny”
_HAPPENED = re.compile(r"wyciekły dane|wykradziono|skradziono|zhakowano|\bkolejn\w+ (cyberatak|wyciek|atak)"
                       r"|\bcyberatak\w* na \w|\bpo cyberatak(u|ach)\b"
                       r"|\b(hakerz\w+|cyberprzestępc\w+|przestępc\w+|sprawc\w+) (przejęli|wykradli|ukradli|skradli|zdobyli|zaatakowali|włamali|uderzyli)"
                       r"|\bzosta(ł[aoy]?|li|ły) (zhakowan|zaatakowan)|\bpad(ł[aoy]?|li|ły) ofiarą", re.I)


# „Liczba cyberataków na systemy AI wzrosła”: to statystyka, a nie atak na kogoś
_COUNT = re.compile(r"\b(liczb\w+|wzrost\w*|przyrost\w*|statystyk\w*) (\w+ )?(cyber)?atak\w*( na\b)?", re.I)

# „Cyberataki na sektor finansowy”: ataki w ogóle, bez ofiary. „Kolejny cyberatak na sektor…” dalej jest zdarzeniem
_SECTOR = re.compile(r"(?<!\w)(cyber)?atak(i|ów|ami|ach|om) na (\w+ )?(sektor|branż|gospodark)\w*", re.I)


def _happened(title: str) -> bool:
    """Czy tytuł mówi, że coś się stało. Resztę tytułu po statystyce sprawdzamy normalnie („… wzrosła. Wyciekły dane z X”)."""
    return bool(_HAPPENED.search(_SECTOR.sub(" ", _COUNT.sub(" ", title))))


# „Największe cyberataki w drugiej połowie roku. Wyciekły dane milionów osób”: przegląd wielu spraw
_REVIEW = re.compile(r"\b(największe|najgłośniejsze|najgorsze|najważniejsze|najpoważniejsze) (\w+ )?((cyber)?ataki|wycieki|włamania|incydenty)\b"
                     r"|\b(podsumowanie|przegląd) (\w+ )?(roku|półrocza|kwartału|miesiąca|cyberataków|wycieków)\b", re.I)
_CLAUSE = re.compile(r"(?<=[.!?:;])\s+|\s+[–—-]\s+")
# „skąd masz wiedzieć, że Twój sklep został zhakowany?”: pytanie, a nie wiadomość
_HOW_TO_KNOW = re.compile(r"\b(jak|skąd|po czym)\b.*\b(wiedzieć|wiesz|poznać|sprawdzić|rozpoznać)\b", re.I)
_WARNING = re.compile(r"\bprzed (cyber)?atak\w*( na\b)?", re.I)       # „UODO ostrzega przed cyberatakami na infrastrukturę”
_HOW_TO = re.compile(r"^(jak|co|dlaczego|czy) (\w+ )?\w+[cć]\b", re.I)


def _event_title(title: str) -> bool:
    """Jak _happened(), ale bez poradników i podsumowań. „Wyciekły dane klientów. Jak sprawdzić, czy moje?” to nadal zdarzenie."""
    if _REVIEW.search(title):
        return False
    title = _WARNING.sub(" ", title)
    parts = [p for p in _CLAUSE.split(title) if not _HOW_TO_KNOW.search(p)]
    if any(_HOW_TO.search(p) for p in parts):
        parts = [re.sub(r"\b[Cc]yberataki na (?=[a-ząćęłńóśźż])", " ", p) for p in parts]     # atak w ogóle, bez ofiary z nazwy
    return any(map(_happened, parts))


def _doubtful(i: Item, a: dict, victims: tuple = ()) -> bool:
    """„Inne” o ataku (narada po cyberataku na Orlen) to zwykle dalszy ciąg sprawy. „Poradnik” zostaje na liście,
    gdy tytuł mówi o ataku i: model sam podał rodzaj ataku (sprzeczna odpowiedź), coś się już stało albo pada
    nazwa znanej ofiary. Działa od razu, także na wpisy ocenione wcześniej."""
    cat = a.get("cat")
    if a.get("by") in ("reczna", "regula"):
        return False
    if a.get("typ") == "nie":       # od wersji 5 „nie” znaczy: nie ma zdarzenia, czyli to, co dawniej „poradnik”
        cat = "poradnik"
    if cat == "inne":
        text = f"{i.title} {_clip(i.summary)}" if a.get("firm") else i.title
        return bool(_ATTACK.search(text))
    if cat != "poradnik" or not _ATTACK.search(i.title):
        return False
    if a.get("attack") not in (None, "inne") or _event_title(i.title):
        return True
    return _names_victim(i.title, victims)


def _names_victim(title: str, victims: tuple) -> bool:
    caps = {fold(w) for w in _WORDS.findall(title) if w[0].isupper() or w[0].isdigit()}
    return any(all(any(same_word(w, t) for t in caps) for w in v) for v in victims)


# statystyki zgłoszeń i dyskusja o przepisach: „Rekordowa liczba zgłoszeń do UODO”, „Trzeba zmienić RODO”
_STATISTICS = re.compile(r"(rekord|lawin|zalan|zalew|powód[źz])\w*\W+(\w+\W+){0,4}(zgłosze|wycieków)"
                         r"|(zgłosze\w*|wycieków)\W+(\w+\W+){0,6}rekord|\btys\w*\W+zgłosze|\b\d[\d \u00a0]{2,}\W*zgłosze\w+ (wyciek|narusz)"
                         r"|\b(rośnie|wzrosła|rekordowa) liczba (cyberatak|wyciek|atak|zgłosze)"
                         r"|\bliczba (cyberatak|wyciek|atak|zgłosze)\w*\W+(\w+\W+){0,4}(wzros|rośnie|spad)|zmieni\w+ RODO", re.I)
# przeciek o sprzęcie albo grze: „Nowy pad Xbox Elite wyciekł”
_GADGET = re.compile(r"\b(pad|kontroler|smartfon|telefon|konsol|xbox|playstation|iphone|galaxy|pixel|zwiastun|gameplay"
                     r"|specyfikacj|render)\w*\b", re.I)
_LEAKED = re.compile(r"\bwyciek(ł[aoy]?|ły)?\b", re.I)
_PEOPLE = re.compile(r"\bdan(e|ych|ymi)\b|haker|atak|włama|hase?ł|klient|użytkowni|kont[ao]?\b|kradzie|ransom|\bkar[ayęą]\b", re.I)


# „Zastrzegł PESEL, a oszuści i tak…”, „Zastrzeżenie PESEL nie chroni”: tekst o lukach w zastrzeżeniu, a nie o wycieku.
# „Firma radzi zastrzec PESEL” tu nie pasuje, bo tak pisze się po prawdziwym wycieku.
_PESEL_GAP = re.compile(r"\bzastrzeg(ł|ła|łeś|łaś|łem|łam|li) (swój |numer )*PESEL|\b(mimo|pomimo) zastrzeż\w+ (\w+ )?PESEL"
                        r"|\bzastrzeż(enie|ony) (numeru |numer )?PESEL\W+(\w+ )?nie (chroni|pomaga|pomoże|wystarcz|zawsze|blokuje|daje)", re.I)
_BREACH = re.compile(r"wycie[kc]|wykrad|skrad|kradzie\w+ dan|atak|hake|haker|włama|zhak|naruszeni|incyden|baz[ayęy] danych", re.I)


# „Wyciek gazu do kabiny”, „wyciek ropy na budowie”
_SPILL = re.compile(r"\bwyciek\w* (\w+ )?(gazu|ropy|wody|paliwa|oleju|amoniaku|chloru|benzyny|metanu|ścieków|substancji|chemikaliów|spalin)\b", re.I)


# „W Kijowie rozbito gang”, który wyłudzał pieniądze przez telefon: oszustwo, a nie włamanie ani wyciek
_BUSTED = re.compile(r"\b(rozbi(to|li|ła|ł|ty|ta)|zatrzyma\w+|aresztowa\w+|w rękach policji)\b.{0,60}\b(gang|szajk|grup|oszust)"
                     r"|\b(gang|szajk|grup|oszu[sś])\w*\b.{0,60}\b(rozbi(to|li|ła|ł|ty|ta)|zatrzyma\w+|aresztowa\w+|w rękach policji)\b", re.I)
_SWINDLE = re.compile(r"\bwyłudz|\boszu[sśk]", re.I)
# „banki wyłączają aplikacje zapobiegawczo”: ostrożność, dopóki tekst nie mówi, że komuś coś się stało
_JUST_IN_CASE = re.compile(r"\b(zapobiegawcz|prewencyjn|profilaktyczn)\w*", re.I)
_REAL = re.compile(r"\b(cyber)?atak(u|iem|owi)?\b|zaatak|wycie[kc]|wykrad|skrad|kradzie\w+ dan|hake|haker|włama|zhak|zhack|incyden|narusz|ofiar|ransom"
                   r"|nieuprawnion|nieautoryzowan|dan(e|ych) (klientów )?mogły", re.I)


# sucha informacja o luce w programie („CVE-2026-1234 w routerach X”, „Krytyczna podatność w Y”), a nie o ofierze.
# Numer CVE wystarcza, dopóki tytuł nie mówi o włamaniu lub wycieku; bez numeru także opis musi o tym milczeć
_CVE = re.compile(r"\bCVE-\d{4}-\d+", re.I)
_VULN = re.compile(r"\bpodatnoś(ć|ci|cią|ciami|ciach)\b.{0,40}\b(w|we)\b|\b(krytyczn|poważn|groźn|niezałatan)\w* (\w+ )?luk[aięą]\b"
                   r"|\b(łata|załatał\w*|naprawi\w*|usuw\w*|usunął|usunęł\w*) (\w+ )?luk[ięa]?\b", re.I)
_VICTIM = re.compile(r"wycie[kc]|wykrad|skrad|okrad|kradzie|włama|zhak|zhack|zaatakowan|ofiar|okup", re.I)


def _noise(i: Item, victims: tuple = ()) -> bool:
    """Zastępczo, do czasu oceny AI: oczywiście nie na temat. Trafia do panelu „pominięte wpisy”, a gdy AI wróci,
    decyduje jego ocena. Tytuł z nazwą znanej ofiary, karą albo faktem („wyciekły dane z…”) zostaje na liście."""
    t = i.title[:TEXT_LIMIT]        # wzorce są wolne na sztucznie długim tytule
    if _SPILL.search(t) and not _PEOPLE.search(_SPILL.sub(" ", f"{t} {_clip(i.summary)}")):
        return True
    if _REVIEW.search(t) and not _names_victim(t, victims):
        return True
    if _GADGET.search(t) and _LEAKED.search(t) and not _PEOPLE.search(t):
        return True
    if _PESEL_GAP.search(t) and not _BREACH.search(f"{t} {_clip(i.summary)}") and not _names_victim(t, victims):
        return True
    whole = f"{t} {_clip(i.summary)}"
    if not _names_victim(t, victims) and (_CVE.search(t) and not _VICTIM.search(t)
                                          or _VULN.search(t) and not (_REAL.search(whole) or _PEOPLE.search(whole))):
        return True
    if (_JUST_IN_CASE.search(whole) or _BUSTED.search(whole) and _SWINDLE.search(whole)) and not _REAL.search(whole) and not _names_victim(t, victims):
        return True
    return bool(_STATISTICS.search(t)) and not (
        re.search(r"\bkar[ayęą]\b|\bukara", t, re.I) or _happened(t) or _names_victim(t, victims))


if __name__ == "__main__":
    # Test połączenia: python -m radar.ai  (CF_ACCOUNT_ID i CF_AI_TOKEN w zmiennych środowiskowych)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    sample = [Item("t", "T", "Cyberatak na Tauron. Możliwy wyciek danych klientów", "https://x.pl/1",
                   "2026-12-17T10:00:00+00:00"),
              Item("t", "T", "Jak zastrzec PESEL? Poradnik krok po kroku", "https://x.pl/2",
                   "2026-12-17T10:00:00+00:00"),
              Item("t", "T", "Webinar: wygraj darmowy audyt bezpieczeństwa", "https://x.pl/3",
                   "2026-12-17T10:00:00+00:00")]
    n = classify_items(sample, {"enabled": True}, requests.Session())
    for i in sample:
        print(f"{i.title[:50]:50} → {i.extra.get('ai')}")
    raise SystemExit(0 if n == len(sample) else 1)

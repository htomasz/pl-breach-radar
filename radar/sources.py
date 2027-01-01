from __future__ import annotations

import html
import ipaddress
import json
import os
import signal
import socket
import threading
import time
import logging
import re
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable
from urllib.parse import urljoin, urlsplit

import feedparser
import requests

from .models import Item, clean_chars, is_onion, parse_iso, sane_date, safe_url
from .scam_rules import candidate

log = logging.getLogger(__name__)

_TAG_RE = re.compile(r"<[^<>]+>")   # bez „<” w środku: ciąg samych „<” nie blokuje procesora na minuty
_WS_RE = re.compile(r"\s+")


def clean_text(s: str, limit: int = 400) -> str:
    s = clean_chars(html.unescape(_TAG_RE.sub(" ", s or "")))
    s = _WS_RE.sub(" ", s).strip()
    return s if len(s) <= limit else s[: limit - 1].rstrip() + "…"


def matches(text: str, keywords: Iterable[str]) -> bool:
    t = text.lower()
    return any(k in t for k in keywords)


def _struct_to_iso(st) -> str | None:
    if not st:
        return None
    try:
        return datetime(*st[:6], tzinfo=timezone.utc).isoformat()
    except ValueError:
        return None


def _naive_date_iso(raw: str | None, src: dict) -> str | None:
    """Data bez strefy (np. WNP: „Mon, 21 Dec 2026 10:58:00”) — feedparser jej nie czyta.

    Bez tego wpis dostawał datę pobrania, więc stare artykuły wyglądały jak nowe.
    Brak strefy = czas lokalny źródła (src.tz, domyślnie Europe/Warsaw).
    """
    if not raw or not isinstance(raw, str):
        return None
    from email.utils import parsedate_to_datetime
    try:
        dt = parsedate_to_datetime(raw.strip())
    except (TypeError, ValueError, IndexError):
        return None
    if dt.tzinfo is None:
        try:
            from zoneinfo import ZoneInfo
            dt = dt.replace(tzinfo=ZoneInfo(src.get("tz", "Europe/Warsaw")))
        except Exception:  # brak bazy stref / zła nazwa — przyjmij UTC
            dt = dt.replace(tzinfo=timezone.utc)
    try:
        return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat()
    except OverflowError:
        return None


_EXCLUDE: dict = {}  # ustawiane z config.yaml przez set_excludes()


def set_excludes(cfg: dict) -> None:
    ex = cfg.get("exclude") or {}
    _EXCLUDE["title"] = [x.lower() for x in ex.get("title", [])]
    _EXCLUDE["url"] = [x.lower() for x in ex.get("url", [])]


def excluded(title: str, url: str, src: dict) -> bool:
    """Poradniki, rankingi itp. — mają słowa kluczowe, ale nie są incydentami."""
    t, u = title.lower(), (url or "").lower()
    ex_t = _EXCLUDE.get("title", []) + [x.lower() for x in src.get("exclude_title", [])]
    ex_u = _EXCLUDE.get("url", []) + [x.lower() for x in src.get("exclude_url", [])]
    return any(x in t for x in ex_t) or any(x in u for x in ex_u)


def passes_filter(title: str, summary: str, src: dict, keywords: list[str], url: str = "") -> bool:
    if excluded(title, url, src):
        return False
    # require_any: wpis musi dotyczyć np. Polski (tytuł + opis) — dla serwisów zagranicznych
    if req := src.get("require_any"):
        if not matches(f"{title} {summary}", [r.lower() for r in req]):
            return False
    if not src.get("filter"):
        return True
    kw = [k.lower() for k in src["keywords"]] if src.get("keywords") else keywords
    # domyślnie tylko tytuł — opisy w RSS-ach są długie i łapią szum
    haystack = title if src.get("filter_on", "title") == "title" else f"{title} {summary}"
    return matches(haystack, kw)


def parse_rss(content: bytes | str, src: dict, keywords: list[str]) -> list[Item]:
    feed = feedparser.parse(content)
    if feed.bozo and not feed.entries:
        raise ValueError(f"niepoprawny feed: {feed.bozo_exception}")
    dates = [d for e in feed.entries if (d := _struct_to_iso(e.get("published_parsed") or e.get("updated_parsed")))]
    src["_feed"] = {"entries": len(feed.entries), "newest": max(dates, default=None)}     # przed filtrem → status.json
    src["_scams"] = scams = []        # ostrzeżenia przed oszustwami → radar/scams.py; słowa kluczowe radaru ich nie łapią
    warn = src.get("lang", "pl") == "pl" and src.get("scams", True)
    items: list[Item] = []
    for e in feed.entries:
        title = clean_text(e.get("title", ""), 300)
        summary = clean_text(e.get("summary", "") or e.get("description", ""))
        if summary.startswith("Article URL:"):  # hnrss: same linki i punkty, zero treści
            summary = ""
        if src.get("gnews") and " - " in title:  # Google News: "Tytuł - Wydawca"
            title, publisher = title.rsplit(" - ", 1)
            summary = f"via {publisher}"
        keep = src.get("scams") != "only" and passes_filter(title, summary, src, keywords, e.get("link", ""))
        scam = warn and candidate(title, "" if src.get("gnews") else summary)
        if not keep and not scam:
            continue
        published = (
            _struct_to_iso(e.get("published_parsed"))
            or _struct_to_iso(e.get("updated_parsed"))
            or _naive_date_iso(e.get("published") or e.get("updated"), src)
            or datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        )
        # osobne obiekty: ocena oszustwa nie miesza się z oceną wycieku
        for wanted, out in ((keep, items), (scam, scams)):
            if wanted:
                out.append(Item(source=src["id"], source_name=src["name"], title=title, url=e.get("link", ""),
                                published=published, summary=summary, kind="news"))
    return items


def _first(d: dict, *keys: str, default: str = "") -> str:
    for k in keys:
        v = d.get(k)
        if v:
            return str(v)
    return default


def _to_iso(value: str) -> str:
    if not value:
        return datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    value = value.strip().replace(" ", "T", 1)
    try:
        return parse_iso(value).isoformat()
    except (ValueError, OverflowError):
        try:
            return datetime.strptime(value[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc).isoformat()
        except ValueError:
            return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _dicts(data) -> list[dict]:
    """Element, który nie jest obiektem, pomijamy — jeden śmieć nie kasuje reszty listy."""
    return [x for x in data if isinstance(x, dict)] if isinstance(data, list) else []


def parse_ransomware_live(data, src: dict) -> list[Item]:
    """Obsługuje odpowiedź /v2/countryvictims/<CC> i /v2/recentvictims (lista obiektów)."""
    if isinstance(data, dict):
        data = data.get("victims") or data.get("data") or []
    items: list[Item] = []
    for v in _dicts(data):
        # dane z leak site'ów piszą przestępcy — czyścimy i przycinamy jak tekst z RSS
        victim = clean_text(_first(v, "victim", "post_title", "name"), 200)
        group = clean_text(_first(v, "group", "group_name"), 60)
        if not victim:
            continue
        domain = clean_text(_first(v, "domain", "website"), 80)
        url = _first(v, "url", "post_url")
        if not url or is_onion(url):
            # nie linkujemy do .onion — tylko do strony ransomware.live
            url = (f"https://www.ransomware.live/group/{requests.utils.quote(group, safe='')}"
                   if group else "https://www.ransomware.live/")
        published = _to_iso(_first(v, "discovered", "published", "attackdate"))
        sector = clean_text(_first(v, "activity", "sector"), 60)
        desc = clean_text(_first(v, "description"), 300)
        summary_parts = [f"Grupa: {group}" if group else "", f"Sektor: {sector}" if sector else "",
                         f"Domena: {domain}" if domain else "", desc]
        items.append(
            Item(
                source=src["id"],
                source_name=src["name"],
                title=f"{victim} — {group}" if group else victim,
                url=url,
                published=published,
                summary=" · ".join(p for p in summary_parts if p),
                kind="ransomware",
                extra={"group": group, "domain": domain, "sector": sector,
                       "attackdate": _first(v, "attackdate")},
            )
        )
    return items


def parse_hibp(data: list, src: dict, retention_days: int = 30) -> list[Item]:
    """Have I Been Pwned /api/v3/breaches — nowo dodane wycieki (zweryfikowane bazy kont)."""
    cutoff = datetime.now(timezone.utc).timestamp() - retention_days * 86400
    suffixes = tuple(src.get("domain_suffix") or ())
    items = []
    for b in _dicts(data):
        added = _to_iso(b.get("AddedDate", ""))
        if parse_iso(added).timestamp() < cutoff or b.get("IsSpamList") or b.get("IsFabricated"):
            continue
        domain = clean_text(str(b.get("Domain") or ""), 80)
        if suffixes and not domain.endswith(suffixes):
            continue
        classes = ", ".join(b.get("DataClasses") or [])
        items.append(Item(
            source=src["id"], source_name=src["name"],
            title=clean_text(f"{b.get('Title') or b.get('Name')} — {b.get('PwnCount', 0):,} kont"
                             .replace(",", " "), 300),
            url=f"https://haveibeenpwned.com/Breach/{requests.utils.quote(str(b.get('Name') or ''), safe='')}",
            published=added,
            summary=" · ".join(x for x in [f"Domena: {domain}" if domain else "",
                                           f"Wyciek z: {b.get('BreachDate', '')}", classes] if x),
            kind="news",
            extra={"domain": domain, "pwn_count": b.get("PwnCount")},
        ))
    return items


def parse_rw_attacks(data, src: dict) -> list[Item]:
    """ransomware.live /v2/countrycyberattacks/<CC> — ataki opisane w mediach (z linkiem do artykułu)."""
    if isinstance(data, dict):
        data = data.get("attacks") or data.get("data") or []
    items = []
    for a in _dicts(data):
        victim = clean_text(_first(a, "victim", "name", "company"), 120)
        title = clean_text(_first(a, "title", "headline"), 300)
        url = _first(a, "url", "link", "source")
        if not (victim or title) or not url or is_onion(url):
            continue
        domain = clean_text(_first(a, "domain", "website"), 80)
        items.append(Item(
            source=src["id"], source_name=src["name"],
            title=f"{victim}: {title}" if victim and title else (title or victim),
            url=url,
            published=_to_iso(_first(a, "date", "published", "added", "discovered")),
            summary=clean_text(_first(a, "summary", "description"), 300),
            kind="news",
            extra={"domain": domain, "victim": victim},
        ))
    return items


def count_lines(text: str) -> int:
    return sum(1 for line in text.splitlines() if line.strip() and not line.startswith("#"))


MAX_BYTES = 15 * 1024 * 1024  # wrogi lub zepsuty serwer nie zapcha pamięci runnera
MAX_ITEMS = 500               # wpisów z jednego pobrania (największe źródło daje ok. 150)
SOURCE_SECONDS = 120          # na jedno źródło: pobranie z ponowieniami i odczyt
_NAT64 = ipaddress.ip_network("64:ff9b::/96")   # adres IPv4 (także prywatny) zapisany w IPv6


class _Deadline(BaseException):
    """Nie Exception, żeby „except Exception” w bibliotece jej nie połknął."""


@contextmanager
def time_limit(seconds: float):
    """Twardy limit czasu. Sam timeout w requests liczy się od nowa przy każdym bajcie, więc serwer
    wysyłający bajt co kilka sekund wstrzymywał cały przebieg. Działa w głównym wątku na Linuksie i macOS."""
    if threading.current_thread() is not threading.main_thread() or not hasattr(signal, "setitimer"):
        yield
        return

    def stop(*_):
        raise _Deadline
    old = signal.signal(signal.SIGALRM, stop)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    except _Deadline:
        raise TimeoutError(f"źródło nie zmieściło się w {seconds:g} s") from None
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old)


def _is_public(url: str) -> bool:
    """SSRF: feed (albo jego przekierowanie) nie może celować w LAN/localhost — w homelabie
    trafiłby w panel NPM, Home Assistanta, router… RADAR_ALLOW_PRIVATE=1 wyłącza (własne feedy w LAN)."""
    if os.getenv("RADAR_ALLOW_PRIVATE") == "1":
        return True
    p = urlsplit(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        return False
    try:
        infos = socket.getaddrinfo(p.hostname, p.port or (443 if p.scheme == "https" else 80))
    except socket.gaierror:
        return False
    for *_, sa in infos:
        ip = ipaddress.ip_address(sa[0])
        if not ip.is_global or ip.is_multicast or (ip.version == 6 and ip in _NAT64):
            return False
    return True


def _get(session: requests.Session, url: str, timeout: int, headers: dict | None = None,
         retries: int = 2) -> bytes:
    for attempt in range(retries + 1):
        try:
            return _get_once(session, url, timeout, headers)
        except (requests.ConnectionError, requests.Timeout) as e:
            if attempt == retries:
                raise
            wait = 5 * (attempt + 1) * 2  # 10 s, 20 s
            log.warning("%s: %s — ponawiam za %d s", urlsplit(url).hostname, type(e).__name__, wait)
            time.sleep(wait)


def _origin(url: str) -> tuple:
    p = urlsplit(url)
    return p.scheme, p.hostname, p.port


def _get_once(session: requests.Session, url: str, timeout: int, headers: dict | None) -> bytes:
    home = _origin(url)
    for _ in range(6):  # przekierowania obsługujemy sami, żeby sprawdzić każdy adres
        if not _is_public(url):
            raise ValueError(f"zablokowano adres niepubliczny: {urlsplit(url).hostname}")
        # klucz API (headers) tylko do serwera z config.yaml, nigdy tam, dokąd on przekieruje
        r = session.get(url, timeout=timeout, stream=True, allow_redirects=False,
                        headers=headers if _origin(url) == home else None)
        if r.is_redirect:
            nxt = urljoin(url, r.headers.get("location", ""))
            r.close()
            url = nxt
            continue
        with r:
            r.raise_for_status()
            buf = bytearray()
            for chunk in r.iter_content(65536):
                buf += chunk
                if len(buf) > MAX_BYTES:
                    raise ValueError(f"odpowiedź większa niż {MAX_BYTES // 1048576} MB — przerwano")
            return bytes(buf)
    raise ValueError("za dużo przekierowań")


def fetch_stat(src: dict, cfg: dict, session: requests.Session) -> int:
    """Źródła statystyczne (type: stat_lines) — zwracają liczbę, nie wpisy."""
    with time_limit(SOURCE_SECONDS):
        return count_lines(_get(session, src["url"], max(cfg.get("timeout", 20), 60)).decode("utf-8", "replace"))


def source_request(src: dict) -> tuple[str, dict | None]:
    """Jeśli źródło ma auth_env i ten sekret jest ustawiony → użyj url_auth + nagłówka z kluczem."""
    key = os.getenv(src["auth_env"], "").strip() if src.get("auth_env") else None
    if key and src.get("url_auth"):
        return src["url_auth"], {src.get("auth_header", "X-API-KEY"): key}
    return src["url"], None


# Wzorce danych osobowych, które NIE powinny trafić do publicznego zgłoszenia.
_PII = [
    ("adres e-mail", re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")),
    ("numer telefonu", re.compile(r"(?<!\d)(?:\+?48[ -]?)?(?:\d{3}[ -]?\d{3}[ -]?\d{3})(?!\d)")),
    ("PESEL", re.compile(r"(?<!\d)\d{11}(?!\d)")),
    ("numer konta (IBAN)", re.compile(r"\bPL\s?\d{2}(?:\s?\d{4}){6}\b", re.I)),
    ("numer karty", re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")),
    ("token w linku", re.compile(r"[?&](?:token|email|e-mail|uid|user|hash|key|sig|auth|code)=", re.I)),
    ("nagłówek maila", re.compile(r"^(?:From|To|Od|Do|Message-ID|Received):", re.I | re.M)),
    ("powitanie z imieniem", re.compile(r"\b(?:cześć|witaj|dzień dobry|drogi|droga|szanown\w+)\s+[A-ZŁŚŻŹĆŃÓĘĄ][a-ząćęłńóśźż]+", re.I)),
]
MAX_LINKS = 12
REPORT_REGIONS = {"polska": "pl", "zagranica": "swiat"}        # jak firm_region w config.yaml
_PII_FIELDS = ("title", "summary", "source", "url", "incident_dates")


def report_links(d: dict) -> list[dict[str, str]]:
    """Dodatkowe linki zgłoszenia: links: [{name: opis, url: https://…}]. Zły link to błąd pliku, a nie cichy brak."""
    out = []
    raw = d.get("links") or []
    if not isinstance(raw, list) or len(raw) > MAX_LINKS or not all(isinstance(x, dict) for x in raw):
        raise ValueError(f"links musi być listą do {MAX_LINKS} pozycji {{name, url}}")
    for x in raw:
        name, url = clean_text(str(x.get("name") or ""), 100), safe_url(str(x.get("url") or ""))
        if not name or not url.startswith("https://"):
            raise ValueError("każdy link w links musi mieć name i url zaczynający się od https://")
        out.append({"name": name, "url": url})
    return out


# Zendesk (pomoc wielu firm) numeruje artykuły 13–14 cyframi, czyli tak długo jak karta
_HELP_ARTICLE = re.compile(r"^(https://[\w.-]+/hc/[a-z]{2}(?:-[a-z]{2})?/articles/)([0-9]{13,14})(?=-|$)", re.I)


def _luhn(number: str) -> bool:
    """Suma kontrolna, którą ma każdy numer karty."""
    digits = [int(c) for c in reversed(number)]
    return (sum(digits[::2]) + sum(sum(divmod(2 * n, 10)) for n in digits[1::2])) % 10 == 0


def _without_article_id(url: str) -> str:
    """Link bez numeru artykułu pomocy. Numer, który mógłby być kartą (zgadza się suma), zostaje do sprawdzenia."""
    return _HELP_ARTICLE.sub(lambda m: m[0] if _luhn(m[2]) else m[1], url)


def pii_findings(d: dict) -> list[str]:
    """Co w zgłoszeniu wygląda na dane osobowe. Pole data_leaked opisuje TYPY danych (np. "email") — to OK."""
    found = []
    for field in _PII_FIELDS:
        text = str(d.get(field) or "")
        if field == "url":
            text = _without_article_id(text)
        for name, rx in _PII:
            if rx.search(text):
                found.append(f"{field}: wygląda na {name}")
    for x in d.get("links") or []:
        for name, rx in _PII:
            if rx.search(str(x.get("name") or "")) or rx.search(_without_article_id(str(x.get("url") or ""))):
                found.append(f"links: wygląda na {name}")
    for x in d.get("data_leaked") or []:
        for name, rx in _PII[:5]:
            if rx.search(str(x)):
                found.append(f"data_leaked: „{str(x)[:20]}…” wygląda na konkretny {name}, a ma być TYP danych")
    return found


def load_reported(src: dict, cfg: dict, root: Path) -> tuple[list[Item], list[str]]:
    """Ręczne zgłoszenia: reported/*.yaml (pliki z "_" na początku to wzory). Zwraca (wpisy, błędy)."""
    import yaml
    from datetime import date as _date
    folder = (root / src.get("path", "reported")).resolve()
    if root.resolve() not in folder.parents and folder != root.resolve():
        return [], [f"ścieżka poza repo: {src.get('path')}"]
    items, errors = [], []
    cutoff = datetime.now(timezone.utc).timestamp() - cfg.get("retention_days", 30) * 86400
    for f in sorted(folder.glob("*.y*ml")) if folder.is_dir() else []:
        if f.name.startswith("_"):
            continue
        try:
            d = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
            if not isinstance(d, dict):
                raise ValueError("plik musi być mapą pól (title:, date: …)")
            links = report_links(d)
            if pii := pii_findings(d):
                raise ValueError("możliwe dane osobowe — " + "; ".join(pii))
            title = clean_text(str(d.get("title") or ""), 200)
            day = d.get("date")
            if not title:
                raise ValueError("brak pola title")
            if isinstance(day, str):
                day = _date.fromisoformat(day)
            if not isinstance(day, _date):
                raise ValueError("pole date musi mieć format RRRR-MM-DD")
            hh, mm = 12, 0
            if d.get("time"):
                m = re.fullmatch(r"(\d{1,2}):(\d{2})", str(d["time"]).strip())
                if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
                    raise ValueError("time musi mieć format GG:MM")
                hh, mm = int(m.group(1)), int(m.group(2))
            from zoneinfo import ZoneInfo
            published = datetime(day.year, day.month, day.day, hh, mm,
                                 tzinfo=ZoneInfo(cfg.get("timezone", "Europe/Warsaw"))).astimezone(timezone.utc)
            if published.timestamp() < cutoff:
                continue                                   # starsze niż retencja — nie wskrzeszamy
            leaked = [clean_text(str(x), 40) for x in (d.get("data_leaked") or [])][:12]
            parts = [clean_text(str(d.get("summary") or ""), 500)]
            if leaked:
                parts.append("Dane: " + ", ".join(leaked) + ".")
            if d.get("incident_dates"):
                parts.append(f"Incydent: {clean_text(str(d['incident_dates']), 60)}.")
            if d.get("source"):
                parts.append(f"Źródło: {clean_text(str(d['source']), 80)}.")
            sev = d.get("severity")
            if sev not in (None, "") and not (isinstance(sev, int) and 1 <= sev <= 5):
                raise ValueError("severity musi być liczbą 1–5 albo puste")
            region = str(d.get("region") or "polska").strip().lower()
            if region not in REPORT_REGIONS:
                raise ValueError("region musi być: polska albo zagranica")
            items.append(Item(
                id="rep-" + re.sub(r"[^a-z0-9]+", "-", f.stem.lower()).strip("-"),
                source=src["id"], source_name=src["name"], title=title,
                url=str(d.get("url") or ""), published=published.isoformat(),
                summary=" ".join(p for p in parts if p), kind="reported",
                extra={"domain": clean_text(str(d.get("domain") or ""), 80).lower(),
                       "severity_override": sev, "file": f.name,
                       "data_leaked": leaked, **({"links": links} if links else {}),
                       **({"region": REPORT_REGIONS[region]} if d.get("region") else {})},
            ))
        except Exception as e:  # jeden zły plik nie blokuje reszty — błąd widać w panelu sources
            errors.append(f"{f.name}: {e}")
    return items, errors


def fetch_source(src: dict, cfg: dict, session: requests.Session) -> list[Item]:
    url, headers = source_request(src)
    with time_limit(SOURCE_SECONDS):
        items = _parse(src, _get(session, url, cfg.get("timeout", 20), headers), cfg)
    for i in (*items, *src.get("_scams", ())):
        i.published = sane_date(i.published)
    del src.get("_scams", [])[MAX_ITEMS:]
    if len(items) > MAX_ITEMS:
        log.warning("%s: %d wpisów naraz, biorę %d najnowszych", src["id"], len(items), MAX_ITEMS)
        items = sorted(items, key=lambda i: i.published_dt, reverse=True)[:MAX_ITEMS]
    return items


def _parse(src: dict, body: bytes, cfg: dict) -> list[Item]:
    if src["type"] == "rss":
        return parse_rss(body, src, cfg.get("keywords", []))
    if src["type"] == "ransomware_live":
        return parse_ransomware_live(json.loads(body), src)
    if src["type"] == "hibp":
        return parse_hibp(json.loads(body), src, cfg.get("retention_days", 30))
    if src["type"] == "ransomware_live_attacks":
        return parse_rw_attacks(json.loads(body), src)
    if src["type"] == "attacks_page":
        from .listed import parse       # tutaj, bo listed.py korzysta z modułów, które importują ten plik
        return [i for i in parse(body, src, cfg.get("retention_days", 30)) if passes_filter(i.title, i.summary, src, [], i.url)]
    raise ValueError(f"nieznany typ źródła: {src['type']}")

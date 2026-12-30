"""Podstrona oszustwa.html. Tytuły i nazwy z internetu przechodzą przez escape(), opisy to gotowe zdania z scam_rules.py."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path

from . import scam_rules as R
from .cases import clip
from .dedup import _from_google
from .models import Item
from .page import breadcrumbs, publisher, subpage
from .pages import day, outlet
from .scams import ACTIVE_DAYS, Scam

LOC = "oszustwa.html"
TITLE = "Trwające oszustwa"
DESC = ("Pod kogo podszywają się teraz oszuści w Polsce: fałszywe SMS-y, maile i telefony. Zobacz, jak działają, "
        "co wyłudzają i co zrobić.")
SOURCES = 5             # odnośników przy jednym oszustwie
_APT = '<span class="sev s4">grupa APT</span>'


def _name(i: Item) -> str:
    return outlet(i).strip(" -–") or i.source_name


def _sources(s: Scam) -> list[Item]:
    """Po jednym artykule z redakcji; najpierw prosto z serwisu, potem przez Google News, od najnowszych."""
    items = sorted(s.items, key=lambda i: i.published_dt, reverse=True)
    items.sort(key=_from_google)
    return list({_name(i).casefold(): i for i in reversed(items)}.values())[::-1][:SOURCES]


def _link(i: Item, text: str) -> str:
    return (f'<a href="{escape(i.url)}" target="_blank" rel="noopener noreferrer nofollow" title="{escape(i.title)}">{escape(text)}</a>'
            if i.url else escape(text))


def _seen(s: Scam) -> tuple[int, int]:
    """Kiedy radar pierwszy raz zobaczył to oszustwo i kiedy ukazał się ostatni artykuł."""
    return min(int(datetime.fromisoformat(i.first_seen).timestamp()) for i in s.items), int(s.last.timestamp())


def times(scams: list[Scam], active_days: int = ACTIVE_DAYS, now: datetime | None = None) -> list[tuple[int, int]]:
    """Dla strony głównej: same liczby, z których app.js liczy nowe oszustwa. Tylko wiersze z górnej listy."""
    since = (now or datetime.now(timezone.utc)) - timedelta(days=active_days)
    return [_seen(s) for s in scams if s.last >= since]


def _row(s: Scam) -> str:
    texts = [f"{i.title}. {clip(i.summary, 600)}" for i in s.items]
    ways, src = s.way_list(), _sources(s)
    warner = next((w for t in texts if (w := R.warner(t))), "")
    says = ", ".join(_link(i, _name(i)) for i in src)
    if warner and not any(warner.casefold() == _name(i).casefold() for i in src):
        says = f"{escape(warner)}, za: {says}"
    apt = any(map(R.is_apt, texts))
    loot = ", ".join(R.LOOT[x][0] for x in s.loot())
    facts = [("Jak działa", escape(R.how(ways, s.lure, s.page())), ""),
             ("Co wyłudza", escape(loot) or "nie podano", ' class="w"' if loot else ""),
             ("Co zrobić", escape(R.advice(ways, s.lure)), "")]
    if apt:
        facts.append(("Kto za tym stoi", "Według źródła zorganizowana grupa hakerów. Takie grupy często działają na zlecenie obcego państwa.", ""))
    facts.append(("Kto ostrzega", says, ""))
    first, last = _seen(s)
    return (f'<details class="grp scam" data-fs="{first}" data-ts="{last}"><summary class="nav"><span class="t">{day(s.last, False)}</span><span class="c">'
            f'<span class="gh"><span class="chev">▶</span><span class="gname">{escape(", ".join(s.who[:4]))}</span>'
            + "".join(f'<span class="sect">{R.WAYS[w].label}</span>' for w in ways) + (_APT if apt else "")
            + f'</span><span class="last">{escape(s.hook())}</span></span></summary><dl class="sc">'
            + "".join(f"<dt>{k}</dt><dd{cls}>{v}</dd>" for k, v, cls in facts) + "</dl></details>")


def body(scams: list[Scam], active_days: int = ACTIVE_DAYS, now: datetime | None = None) -> str:
    since = (now or datetime.now(timezone.utc)) - timedelta(days=active_days)
    fresh, old = [s for s in scams if s.last >= since], [s for s in scams if s.last < since]
    rows = "".join(map(_row, fresh)) or ('<p class="empty">Nie mamy teraz świeżych ostrzeżeń. To nie znaczy, że oszuści odpuścili, '
                                         'więc dalej uważaj na linki w wiadomościach.</p>')
    later = (f'<details class="later"><summary class="nav"><span class="dchev">▶</span>wcześniejsze ostrzeżenia '
             f'<span class="lcnt">({len(old)})</span></summary>{"".join(map(_row, old))}</details>') if old else ""
    return f"""<p class="lead2">Oszuści podszywają się teraz pod te firmy i urzędy. Kliknij wiersz, żeby zobaczyć szczegóły.</p>
<div class="what"><b>Masz taką wiadomość?</b> Nie klikaj w link i nie kopiuj go. Podejrzany SMS prześlij na <b>8080</b>, a stronę lub mail zgłoś na \
<a href="https://incydent.cert.pl/" target="_blank" rel="noopener noreferrer">incydent.cert.pl</a>. \
Dane karty już podane? Od razu zadzwoń do banku.</div>
<h2 class="fh2">Ostrzeżenia z ostatnich {active_days} dni <span class="dim">({len(fresh)})</span></h2>
{rows}
{later}
<p class="note">Wpisy wybiera automat i może się pomylić. Firma na liście nie jest winna: oszuści tylko używają jej nazwy. \
<a href="https://github.com/htomasz/pl-breach-radar/issues/new/choose" target="_blank" rel="noopener noreferrer">Zgłoś błąd</a></p>"""


def write(scams: list[Scam], out: Path, site: str, active_days: int = ACTIVE_DAYS) -> None:
    mod = {"dateModified": scams[0].last.isoformat()} if scams else {}
    subpage(out / LOC, f"{TITLE}: fałszywe SMS-y, maile i telefony", body(scams, active_days), heading=TITLE, crumb="trwające oszustwa",
            desc=DESC, site=site, loc=LOC, schema=[
                {"@type": "WebPage", "name": TITLE, "description": DESC, "url": site + LOC, "inLanguage": "pl", **mod,
                 "publisher": publisher(site)}, breadcrumbs(site, (TITLE, LOC))])

"""Część dla każdego: start na stronie głównej, strony firm (firma/<adres>.html), spis firm, poradnik, sitemap.

Wszystko z internetu (tytuły, nazwy firm i źródeł) przechodzi przez escape(). Adresy stron firm to slugi
z companies.py: tylko a-z, 0-9 i myślnik, więc nie wyjdą poza katalog firma/.
"""
from __future__ import annotations

import re
import shutil
from collections import Counter
from datetime import datetime
from html import escape
from pathlib import Path
from xml.etree import ElementTree as ET

from . import guide, people, report
from .companies import Companies, Company
from .dedup import _from_google
from .group import fold, headline
from .leak import KINDS
from .models import Item
from .page import base_url, breadcrumbs, compact, not_found, publisher, redirect, subpage
from .traits import places
from .weekly import PL

_VIA = re.compile(r"^via\s+(.{2,60})$")
SHOWN = 5       # tyle wpisów najnowszej sprawy widać na stronie firmy bez rozwijania
CLAIM = ("Jedyna informacja o tej sprawie pochodzi od przestępców, którzy wpisali firmę na swoją stronę. "
         "Radar nie znalazł jej potwierdzenia i może być nieprawdziwa.")


def pl(n: int, one: str, few: str, many: str) -> str:
    if n == 1:
        return one
    return few if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14 else many


def day(dt: datetime, year: bool = True) -> str:
    d = dt.astimezone(PL)
    return f"{d.day} {guide.MONTHS[d.month - 1]}" + (f" {d.year}" if year else "")


def outlet(i: Item) -> str:
    """Redakcja: przy Google News wydawca jest w opisie („via Bankier.pl”)."""
    m = _VIA.match((i.summary or "").strip())
    return m.group(1) if m else i.source_name


def outlets(items: list[Item]) -> int:
    return len({fold(outlet(i)) for i in items})


def _tag(k: str, root: str) -> str:
    return (f'<a class="dt" href="{root}co-zrobic.html#{k}" title="Co zrobić, jak żyć, gdy wyciekło? {escape(KINDS[k])}">'
            f'{escape(KINDS[k])}</a>')


def data_tags(kinds, root: str = "", limit: int = len(KINDS)) -> str:
    """Znaczniki „jakie dane wyciekły”; każdy prowadzi do porady dla tego rodzaju danych.
    Ponad limit: przycisk „+N”, który po najechaniu, dotknięciu albo z klawiatury pokazuje resztę (sam CSS, .dm)."""
    kinds = [k for k in kinds if k in KINDS]
    out, rest = "".join(_tag(k, root) for k in kinds[:limit]), kinds[limit:]
    if not rest:
        return out
    names = escape(", ".join(KINDS[k] for k in rest))
    return (f'{out}<span class="dm"><button type="button" class="dt plus" aria-label="Jeszcze {len(rest)}: {names}">+{len(rest)}</button>'
            f'<span class="dpop">{"".join(_tag(k, root) for k in rest)}</span></span>')


def _link(i: Item) -> str:
    t = escape(i.title)
    return (f'<a href="{escape(i.url)}" target="_blank" rel="noopener noreferrer nofollow">{t}</a>' if i.url else t)


# ───────────────────────────── strona główna ─────────────────────────────

def start_section(companies: Companies, now: datetime, sev_cfg: dict | None = None,
                  regions: dict[str, str] | None = None, attacks: str = "") -> str:
    """Pierwszy ekran: wyszukiwarka, zwinięta mapa ataków (gotowy HTML z attack_map.panel) i sprawy z 7 dni. Do poradnika prowadzi przycisk na górnym pasku."""
    cards = []
    for c, its in companies.top(now, sev_cfg, regions=regions):
        n = outlets(its)
        tags = data_tags(c.data(its), limit=3)
        title = escape(headline(its, c.name).title)
        cards.append(
            f'<li><a class="cname" href="firma/{c.slug}.html">{escape(c.name)}</a>'
            f'<span class="cmeta">{n} {pl(n, "źródło", "źródła", "źródeł")} · {day(its[0].published_dt, False)}</span>'
            f'<span class="ctitle" title="{title}">{title}</span>'
            + (f'<span class="cdata">Mogły wyciec: {tags}</span>' if tags else "") + "</li>")
    week = (f'<h2 class="wk">Najważniejsze w ostatnich 7 dniach</h2><ol class="cards">{"".join(cards)}</ol>' if cards else "")
    return f"""<section class="start" id="start">
<h2 id="fh">Sprawdź firmę, sklep lub urząd</h2>
<div class="inp find"><input id="fq" type="search" maxlength="60" aria-labelledby="fh" aria-describedby="fnote" placeholder="Wpisz nazwę firmy, np. Tauron" autocomplete="off" spellcheck="false"></div>
<div id="fres" role="status"></div>
<p class="fnote" id="fnote">Nie wpisuj swoich danych, wystarczy nazwa firmy. Tego, co wpiszesz, nigdzie nie wysyłamy.</p>
{attacks}{week}
</section>"""


# ───────────────────────────── strona firmy ─────────────────────────────

def _case(c: Company, its: list[Item], open_title: bool, attacks: dict[str, str], attack_of) -> str:
    first, last = its[-1].published_dt, its[0].published_dt
    same = first.astimezone(PL).date() == last.astimezone(PL).date()
    when = day(last) if same else f"{day(first, first.year != last.year)} – {day(last)}"
    data = c.data(its)
    atk = Counter(a for i in its if i.id in c.own and i.kind != "ransomware" and (a := attack_of(i))).most_common(1)
    n = outlets(its)
    parts = [f"<h2>{when}</h2>",
             f'<p>{len(its)} {pl(len(its), "wpis", "wpisy", "wpisów")} z {n} {pl(n, "źródła", "źródeł", "źródeł")}'
             + (f" · najczęściej opisywane jako: {escape(attacks[atk[0][0]])}" if atk else "") + "</p>"]
    if not c.claims_only and all(i.kind == "ransomware" for i in its):     # inaczej ostrzeżenie jest już u góry
        parts.append(f'<p class="warn">⚠ {CLAIM}</p>')
    if data:
        rows = "".join(f'<li>{data_tags([k], "../")} <span class="dim">'
                       f'{m} {pl(m, "wpis", "wpisy", "wpisów")}</span></li>' for k, m in data.items())
        parts.append(f'<h3>Jakie dane mogły wyciec</h3><ul class="dlist">{rows}</ul>')
    elif open_title and not c.claims_only:
        parts.append("<p>Z zebranych wpisów nie wynika, jakie dane wyciekły.</p>")
    rows = [
        f'<li><span class="hd">{day(i.published_dt)} · {escape(outlet(i))}'
        + (' · <span class="rwtxt">deklaracja przestępców</span>' if i.kind == "ransomware" else "")
        + f"</span>{_link(i)}</li>" for i in its]
    # najnowsza sprawa: kilka wpisów od razu, reszta zwinięta, żeby „co zrobić” nie uciekło daleko w dół
    head, rest = (rows[:SHOWN], rows[SHOWN:]) if open_title else ([], rows)
    if head:
        parts.append(f'<ul class="hist">{"".join(head)}</ul>')
    if rest:
        label = f"Pokaż pozostałe wpisy ({len(rest)})" if head else f"Pokaż wpisy ({len(rest)})"
        parts.append(f'<details><summary>{label}</summary><ul class="hist">{"".join(rest)}</ul></details>')
    return f'<section class="week">{"".join(parts)}</section>'


def company_page(c: Company, path: Path, site: str, attacks: dict[str, str], attack_of) -> None:
    cases = c.cases()
    data = list(c.data(cases[0]))
    n = len(c.items)
    if c.claims_only:
        intro = f'<p class="warn">⚠ {CLAIM}</p>'
        desc = f"{c.name}: niepotwierdzona deklaracja grupy ransomware."
    else:
        src = outlets(c.items)
        intro = (f'<p class="lead">Radar zebrał {n} {pl(n, "doniesienie", "doniesienia", "doniesień")} '
                 f'z {src} {pl(src, "źródła", "źródeł", "źródeł")}. Ostatnie: {day(c.items[0].published_dt)}.</p>')
        what = f" Mogły wyciec: {', '.join(KINDS[k] for k in data[:5])}." if data else ""
        desc = f"{c.name}: doniesienia o wyciekach i atakach, stan na {day(c.items[0].published_dt)}.{what} Sprawdź, co zrobić."
    latest, *older = [_case(c, its, k == 0, attacks, attack_of) for k, its in enumerate(cases)]
    history = f'<h2>Wcześniejsze sprawy</h2>{"".join(older)}' if older else ""
    body = f"""<div class="prose">{intro}
<p class="share"><button type="button" class="btn alt" id="share" hidden>Wyślij komuś tę stronę</button> <span id="shared" role="status"></span></p>
{latest}
<section class="week todo"><h2>{'Na wszelki wypadek' if c.claims_only else 'Jesteś klientem? Co możesz zrobić'}</h2>{guide.short_tips(data, "../")}</section>
{guide.rules("../")}
{history}
<p class="note">Lista powstaje automatycznie: firmę i rodzaj danych rozpoznaje AI na podstawie nagłówków i początku artykułów, więc może się pomylić.
To przegląd doniesień, a nie ustalenia radaru. Obecność na liście nie znaczy, że firma zawiniła ani że wyciekły akurat Twoje dane. Szczegóły sprawdź w źródle i w komunikacie firmy.
<a href="https://github.com/htomasz/pl-breach-radar/issues/new/choose" target="_blank" rel="noopener noreferrer">Zgłoś błąd lub sprostowanie</a> · <a href="../firmy.html">Wszystkie firmy</a></p></div>"""
    loc = f"firma/{c.slug}.html"
    subpage(path, f"{c.name}: doniesienia o wyciekach i atakach", body, heading=c.name, crumb=c.name, desc=desc,
            site=site, loc=loc, root="../", noindex=c.claims_only, schema=[
                {"@type": "WebPage", "name": f"{c.name}: doniesienia o wyciekach i atakach", "url": site + loc, "inLanguage": "pl",
                 "dateModified": c.items[0].published_dt.isoformat(), "publisher": publisher(site)},
                breadcrumbs(site, ("Wszystkie firmy", "firmy.html"), (c.name, loc))])


# ───────────────────────────── całość ─────────────────────────────

def write_pages(companies: Companies, out: Path, site_url: str, attacks: dict[str, str], attack_of) -> None:
    site = base_url(site_url)
    d = out / "firma"
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    for c in companies.list:
        company_page(c, d / f"{c.slug}.html", site, attacks, attack_of)
    for old, new in companies.redirects.items():
        redirect(d / f"{old}.html", new, site)

    # indeks wyszukiwarki na stronie głównej (app.js): nazwa, adres, zapisy nazwy, liczba wpisów, ostatni dzień
    (out / "firmy.json").write_text(compact([{
        "n": c.name, "s": c.slug, "c": len(c.items), "d": day(c.items[0].published_dt),
        "k": " ".join(sorted({fold(x) for x in (*c.forms, c.name)} | {fold(str(i.extra.get("domain") or "")) for i in c.items
                                                                     if i.id in c.own} - {""})),
        **({"u": 1} if c.claims_only else {})} for c in companies.list]), encoding="utf-8")

    rows = "".join(
        f'<li><a href="firma/{c.slug}.html">{escape(c.name)}</a> <span class="dim">{len(c.items)} '
        f'{pl(len(c.items), "wpis", "wpisy", "wpisów")} · {day(c.items[0].published_dt)}'
        + (" · niepotwierdzone" if c.claims_only else "") + "</span></li>" for c in companies.list)
    subpage(out / "firmy.html", "Firmy i instytucje w doniesieniach o wyciekach",
            f'<div class="prose"><p class="lead">Wybierz firmę, żeby zobaczyć, co o niej pisano i co zrobić.</p>'
            f'<ul class="firms">{rows or "<li>Jeszcze żadnej.</li>"}</ul>'
            f'<p class="dim">Nie ma Twojej firmy? To nie znaczy, że nic nie wyciekło. '
            f'Sprawdź się na <a href="{guide.CHECK_URL}" target="_blank" rel="noopener noreferrer">bezpiecznedane.gov.pl</a>. '
            f'Firma napisała Ci o wycieku? <a href="zglos.html">Zgłoś to</a>.</p></div>',
            heading="Wszystkie firmy", crumb="firmy",
            desc="Lista firm, sklepów i urzędów, o których wyciekach danych i cyberatakach pisały media. "
                 "Sprawdź, co mogło wyciec i co zrobić.",
            site=site, loc="firmy.html", schema=[breadcrumbs(site, ("Wszystkie firmy", "firmy.html"))])
    subpage(out / "co-zrobic.html", guide.TITLE, guide.body(), crumb="poradnik", desc=guide.DESC,
            site=site, loc="co-zrobic.html", kind="article", schema=[
                {"@type": "Article", "headline": guide.TITLE, "description": guide.DESC, "inLanguage": "pl",
                 "mainEntityOfPage": site + "co-zrobic.html", "image": site + "og.png",
                 "datePublished": guide.PUBLISHED, "dateModified": guide.checked_iso(),
                 "author": publisher(site), "publisher": publisher(site)},
                breadcrumbs(site, (guide.TITLE, "co-zrobic.html"))])
    subpage(out / "zglos.html", report.TITLE, report.body(), "report.js", crumb="zgłoszenie", desc=report.DESC,
            site=site, loc="zglos.html", schema=[breadcrumbs(site, (report.TITLE, "zglos.html"))])
    not_found(out / "404.html", site)
    if site:
        write_sitemap(companies, out / "sitemap.xml", site)


def write_sitemap(companies: Companies, path: Path, site: str) -> None:
    """Dla Google. Bez stron opartych tylko na deklaracjach przestępców (mają też noindex)."""
    root = ET.Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")

    def add(loc: str, mod: str = "") -> None:
        u = ET.SubElement(root, "url")
        ET.SubElement(u, "loc").text = site + loc
        if mod:
            ET.SubElement(u, "lastmod").text = mod
    today = datetime.now(PL).strftime("%Y-%m-%d")
    for p in ("", "oszustwa.html", "firmy.html", "weekly.html", "archive.html"):     # zmieniają się przy każdym przebiegu
        add(p, today)
    add("zglos.html", report.CHANGED)
    add("co-zrobic.html", guide.checked_iso())
    for c in companies.list:
        if not c.claims_only:
            add(f"firma/{c.slug}.html", c.items[0].published_dt.strftime("%Y-%m-%d"))
    ET.indent(root)
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


# nazwa własna w środku zdania albo opis, z którego wiadomo, o kogo chodzi („rejestr cen nieruchomości”)
_POINTS = re.compile(r"[^\W\d_A-Z][,\d]* (?!Polak|Polsk|Polk)[A-ZĆŁŚŹŻ][^\W\d_A-Z]|(?i:\b(?:rejestr|urz[ęą]d|rząd|fiskus|minister|resort|szpital))")


def _nameless(items: list[Item]) -> bool:
    """Same newsy i żaden nie mówi, czyje dane wyciekły: ani AI nie znalazło nazwy, ani tytuł nie wskazuje ofiary."""
    return all(i.kind == "news" and not i.extra.get("domain") and not (i.extra.get("ai") or {}).get("firm")
               and not places(i.title) and not _POINTS.search(i.title) for i in items)


def doubtful(items: list[Item]) -> bool:
    """Główny model nie widzi tu zdarzenia, a drugi widzi. Od 25 do 29.12.2026 osiem takich wpisów na osiem to nie był nowy wyciek
    („Rząd chce zlikwidować departament od hakerów”). Nie znikają, ale nie stoją na wierzchu. Wpis, który tylko czeka na odpowiedź
    kontroli (judge_try), zostaje na wierzchu."""
    return bool(items) and all((i.extra.get("ai") or {}).get("unsure") and not i.extra.get("judge_try") for i in items)


def unnamed(state: list[Item]) -> set[str]:
    """Wpisy, które są samym tytułem z Google News, bez nazwy ofiary i bez znanej sprawy: często to kolejny tekst o czymś, co już
    jest na stronie, więc nie stoją jako osobny nowy wyciek. Tak samo wpisy, co do których modele się nie zgadzają (doubtful). Sprawa z nazwą albo z artykułem prosto z serwisu tu nie trafia,
    a wpis bez oceny AI zostaje na wierzchu. Liczone od nowa przy każdym przebiegu."""
    cases: dict[str, list[Item]] = {}
    for i in state:
        for k in (i.extra.get("ai") or {}).get("cases") or ():
            cases.setdefault(k, []).append(i)
    alone = {k: all(map(_from_google, its)) and _nameless(its) and all(i.extra["ai"].get("typ") != "kara" for i in its)
             or doubtful(its) for k, its in cases.items()}
    return {i.id for k, its in cases.items() for i in its if all(alone[c] for c in i.extra["ai"]["cases"])}


def _facts(kinds: list[str], n: int | None, limit: int = len(KINDS), nameless: bool = False) -> str:
    """Nazwa firmy (tylko gdy nikt jej nie podał), rodzaje danych i liczba osób; przy każdym wycieku w tej samej kolejności,
    a czego nie znamy, to „nie podano”."""
    why = ' title="Nie ma tego w tytułach, opisach ani początkach artykułów, które przeczytał radar"'
    if not kinds and not n:
        return f'<span class="np"{why}>{"nazwa firmy, " if nameless else ""}jakie dane i ilu osób: nie podano</span>'
    who = f'<span class="np"{why}>nazwa firmy: nie podano</span>' if nameless else ""
    data = data_tags(kinds, limit=limit) if kinds else f'<span class="np"{why}>jakie dane: nie podano</span>'
    count = (f'<span class="np" title="Tyle podają artykuły, czasem to szacunek">ilu osób: <b>{people.label(n)}</b></span>' if n
             else f'<span class="np"{why}>ilu osób: nie podano</span>')
    return who + data + count


def item_line(i: Item, companies: Companies, in_group: bool) -> str:
    """Wiersz pod tytułem wpisu: rodzaje danych, a poza wątkiem też liczba osób, „co zrobić” i strona firmy."""
    kinds = companies.kinds_of(i)
    if in_group:
        out = data_tags(kinds)
    else:
        leak = bool(kinds) or (i.extra.get("ai") or {}).get("attack") == "wyciek"
        out = _facts(kinds, people.of_item(i), nameless=not companies.of_item(i) and _nameless([i])) + '<a class="todo" href="co-zrobic.html">co zrobić?</a>' if leak else ""
        if c := companies.of_item(i):
            out += f'<a class="firm" href="firma/{c.slug}.html">{escape(c.name)}: wszystko o sprawie</a>'
    return f'<span class="dl">{out}</span>' if out else ""


def group_line(grp: list[Item], companies: Companies, attack: str) -> str:
    """To samo dla nagłówka wątku: ze wszystkich jego wpisów o jednej firmie."""
    c = companies.of_group(grp)
    kinds = list(c.data(grp)) if c else [k for k in KINDS if any(k in companies.kinds_of(i) for i in grp)]
    out = ""
    if kinds or attack == "wyciek":
        n = people.of_items([i for i in grp if not c or i.id in c.own])
        out = _facts(kinds, n, limit=5, nameless=not c and _nameless(grp)) + '<a class="todo" href="co-zrobic.html">co zrobić?</a>'
    if c:
        out += f'<a class="firm" href="firma/{c.slug}.html">strona firmy</a>'
    return f'<span class="dl">{out}</span>' if out else ""

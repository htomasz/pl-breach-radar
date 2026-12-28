"""Tygodniowe podsumowanie: weekly.xml (RSS, jeden wpis na zamknięty tydzień) i weekly.html.

Tydzień = poniedziałek–niedziela czasu polskiego. Bieżący, niezamknięty tydzień pokazujemy
tylko na stronie (jako „w toku”), w RSS go nie ma — czytnik dostaje każdy tydzień raz,
z kompletnymi liczbami. Liczone ze stanu + archiwum, więc działa też dla tygodni
starszych niż retencja.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from html import escape
from pathlib import Path
from xml.etree import ElementTree as ET
from .group import assign_groups, headline, members_of
from .models import Item
from .sector import assign_sectors, sector_names
from .severity import item_severity

try:
    from zoneinfo import ZoneInfo
    PL = ZoneInfo("Europe/Warsaw")
except Exception:  # obraz bez tzdata (np. slim) — zimą Polska to UTC+1
    PL = timezone(timedelta(hours=1))


def week_start(dt: datetime) -> datetime:
    local = dt.astimezone(PL)
    monday = (local - timedelta(days=local.weekday())).date()
    return datetime(monday.year, monday.month, monday.day, tzinfo=PL)


def summarize(items: list[Item], start: datetime, cfg: dict, unnamed: set[str] | frozenset[str] = frozenset()) -> dict:
    """unnamed: wpisy bez nazwy firmy (pages.unnamed); liczą się w sumie, ale nie trafiają do wyróżnionych."""
    end = start + timedelta(days=7)
    its = [i for i in items if start <= i.published_dt < end and i.kind != "kev"]
    its.sort(key=lambda i: i.published_dt, reverse=True)
    groups = assign_groups(its, {**(cfg.get("grouping") or {}), "_keywords": cfg.get("keywords", [])})
    sectors = assign_sectors(its, cfg.get("sectors"), cfg.get("_firms"), groups)
    names = sector_names(cfg.get("sectors"))
    sev_cfg = cfg.get("severity") or {}
    members = members_of(its, groups)
    threads = sorted(members.items(), key=lambda kv: (-len(kv[1]), kv[0].lower()))[:5]
    solo = [i for i in its if i.id not in groups and i.id not in unnamed]
    top = sorted(solo, key=lambda i: (-item_severity(i, sev_cfg), -i.published_dt.timestamp()))[:5]
    iso = start.isocalendar()
    return {
        "id": f"{iso[0]}-W{iso[1]:02d}",
        "start": start, "end": end - timedelta(days=1),
        "total": len(its),
        "rw": sum(1 for i in its if i.kind == "ransomware"),
        "reported": sum(1 for i in its if i.kind == "reported"),
        "threads": [(g, len(m), len({x.source for x in m}), headline(m, g)) for g, m in threads],
        "top": top,
        "sectors": [(names.get(s, s), n) for s, n in
                    Counter(s for v in sectors.values() for s in v).most_common(5)],
        "sources": Counter(i.source_name for i in its).most_common(3),
    }


def weeks(items: list[Item], cfg: dict, n: int = 8, now: datetime | None = None,
          unnamed: set[str] | frozenset[str] = frozenset()) -> list[dict]:
    """n ostatnich tygodni, najnowszy pierwszy; [0] to bieżący (w toku)."""
    now = now or datetime.now(timezone.utc)
    cur = week_start(now)
    return [summarize(items, cur - timedelta(weeks=k), cfg, unnamed) for k in range(n)]


def _fmt(w: dict) -> str:
    return f'{w["start"]:%d.%m} – {w["end"]:%d.%m.%Y}'


def _link(i: Item) -> str:
    t = escape(i.title)
    return f'<a href="{escape(i.url)}" rel="noopener noreferrer nofollow">{t}</a>' if i.url else t


def week_html(w: dict) -> str:
    """Fragment HTML jednego tygodnia — wszystko z internetu przechodzi przez escape()."""
    parts = [f'<p><b>{w["total"]}</b> wpisów · <b>{w["rw"]}</b> niepotwierdzonych, od przestępców'
             + (f' · <b>{w["reported"]}</b> zgłoszonych' if w["reported"] else "") + "</p>"]
    if w["threads"]:
        parts.append("<h3>Największe sprawy</h3><ol>" + "".join(
            f'<li><b>{escape(g)}</b> ({n} {"wpis" if n == 1 else "wpisy" if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else "wpisów"}): {_link(last)}</li>'
            for g, n, _, last in w["threads"]) + "</ol>")
    if w["top"]:
        parts.append("<h3>Pojedyncze wpisy</h3><ul>" + "".join(
            f'<li>{_link(i)} <span class="dim">{escape(i.source_name)}</span></li>' for i in w["top"]) + "</ul>")
    if w["sectors"]:
        parts.append("<p>Branże: " + ", ".join(f"{escape(s)} {n}" for s, n in w["sectors"]) + "</p>")
    return "".join(parts)


def write_weekly_rss(ws: list[dict], path: Path, site_url: str = "") -> None:
    rss = ET.Element("rss", version="2.0")
    ch = ET.SubElement(rss, "channel")
    ET.SubElement(ch, "title").text = "PL Breach Radar — tydzień w wyciekach"
    ET.SubElement(ch, "link").text = (site_url or "https://github.com/") + ("weekly.html" if site_url else "")
    ET.SubElement(ch, "description").text = "Cotygodniowe podsumowanie: największe sprawy, ataki z żądaniem okupu, branże"
    ET.SubElement(ch, "language").text = "pl"
    for w in ws[1:]:   # tylko zamknięte tygodnie
        if not w["total"]:
            continue
        e = ET.SubElement(ch, "item")
        ET.SubElement(e, "title").text = f'Tydzień {_fmt(w)}: {w["total"]} wpisów, w tym {w["rw"]} niepotwierdzonych, od przestępców'
        ET.SubElement(e, "link").text = (site_url or "") + f'weekly.html#{w["id"]}'
        ET.SubElement(e, "guid", isPermaLink="false").text = f'weekly-{w["id"]}'
        ET.SubElement(e, "pubDate").text = format_datetime((w["end"] + timedelta(days=1)).astimezone(timezone.utc))
        ET.SubElement(e, "description").text = week_html(w)   # ElementTree koduje HTML jako encje
    ET.indent(rss)
    ET.ElementTree(rss).write(path, encoding="utf-8", xml_declaration=True)


def weekly_body(ws: list[dict]) -> str:
    out = []
    for k, w in enumerate(ws):
        if not w["total"] and k:
            continue
        badge = ' <span class="dim">jeszcze trwa</span>' if k == 0 else ""
        out.append(f'<section class="week" id="{w["id"]}"><h2>{_fmt(w)}{badge}</h2>{week_html(w)}</section>')
    return "".join(out)

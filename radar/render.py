from __future__ import annotations

import csv
import json
import re
import shutil
from collections import Counter
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from html import escape
from pathlib import Path
from xml.etree import ElementTree as ET

from .ai import hidden
from .archive import public_row
from .badges import write_badges
from .companies import Companies, slug
from .dedup import unique
from .group import headline, members_of, threads_of
from .leak import leaked
from .meta import quiet
from .models import Item, parse_iso, safe_url
from .page import CSP, ROBOTS, STATIC, TITLE, base_url, breadcrumbs, icons, json_ld, publisher, social, subpage, ver
from .pages import day as day_name
from .pages import group_line, item_line, start_section, unnamed, write_pages
from . import attack_map, scam_page
from .region import PL, assign_regions
from .sector import assign_sectors, sector_names
from .severity import group_severity, item_severity
from .weekly import PL as WARSAW
from .weekly import weekly_body, weeks, write_weekly_rss

DESC = "Agregator polskich doniesień o wyciekach, włamaniach i ofiarach ransomware"
META_DESC = ("Sprawdź, z jakiej firmy, sklepu lub urzędu wyciekły dane i co z tym zrobić. "
             "Polskie wycieki danych, włamania i ataki ransomware w jednym miejscu.")
# nazwy dla każdego; fachowa jest w dymku znacznika
ATTACKS = {"wyciek": "wyciek danych", "wlamanie": "włamanie", "ransomware": "atak z żądaniem okupu",
           "ddos": "zablokowanie strony", "phishing": "podszywanie się"}
JARGON = {"ransomware": "ransomware", "ddos": "DDoS", "phishing": "phishing"}
WEEKDAYS = ("poniedziałek", "wtorek", "środa", "czwartek", "piątek", "sobota", "niedziela")
ASSETS = (*attack_map.FILES, "app.css", "app.js", "archive.js", "page.js", "report.js", "favicon.svg", "favicon.ico", "icon-180.png", "icon-192.png",
          "icon-512.png", "og.png")
FULL_DAYS = 3       # tyle najnowszych dni jest od razu w index.html; resztę app.js dobiera z starsze.html
SPARK = "▁▂▃▄▅▆▇█"


# ───────────────────────────── helpers ─────────────────────────────

def _pl(n: int, one: str = "wpis", few: str = "wpisy", many: str = "wpisów") -> str:
    if n == 1:
        return one
    return few if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14 else many


def sparkline(values: list[int]) -> str:
    if not values:
        return ""
    lo, hi = min(values), max(values)
    if hi == lo:
        return SPARK[3] * len(values)
    return "".join(SPARK[round((v - lo) / (hi - lo) * (len(SPARK) - 1))] for v in values)


def bar(n: int, top: int, width: int = 18) -> str:
    full = max(1, round(n / top * width)) if top else 0
    return "█" * full + "░" * (width - full)


def _ts(s: str) -> int:
    return int(parse_iso(s).timestamp())


def _fs(i: Item) -> int:
    """Kiedy radar pierwszy raz zobaczył wpis — do znacznika „nowe od Twojej wizyty”."""
    try:
        return _ts(i.first_seen)
    except (ValueError, TypeError, AttributeError):
        return _ts(i.published)


def attack_of(i: Item) -> str:
    """Typ ataku: leak site → ransomware, newsy → ocena AI (tylko incydenty). "" = nieznany."""
    if i.kind == "ransomware":
        return "ransomware"
    a = i.extra.get("ai") or {}
    return a["attack"] if a.get("cat") == "incydent" and a.get("attack") in ATTACKS else ""


# ───────────────────────────── data outputs ─────────────────────────────

def write_json(items: list[Item], path: Path, groups: dict[str, str] | None = None,
               sev: dict[str, int] | None = None, sectors: dict[str, list[str]] | None = None, kinds_of=leaked,
               regions: dict[str, str] | None = None) -> None:
    groups, sev, sectors = groups or {}, sev or {}, sectors or {}
    payload = {
        "generated": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "count": len(items),
        "items": [{**i.to_dict(), "group": groups.get(i.id), "severity": sev.get(i.id),
                   "sectors": sectors.get(i.id, []), "attack": attack_of(i) or None,
                   "data": kinds_of(i), "region": (regions or {}).get(i.id, PL)} for i in items],
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")


def _cell(v) -> str:
    """Excel/LibreOffice wykonują komórki zaczynające się od = + - @ (CSV injection)."""
    v = "" if v is None else str(v)
    return "'" + v if v[:1] in ("=", "+", "-", "@", "\t", "\r") else v


def write_csv(items: list[Item], path: Path, groups: dict[str, str], sev: dict[str, int],
              sectors: dict[str, list[str]] | None = None, kinds_of=leaked,
              regions: dict[str, str] | None = None) -> None:
    sectors = sectors or {}
    with path.open("w", newline="", encoding="utf-8-sig") as f:  # BOM → Excel czyta UTF-8
        w = csv.writer(f)
        w.writerow(["published", "source", "kind", "severity", "group", "sectors", "title", "url", "summary", "attack",
                    "data", "region"])
        for i in items:
            w.writerow([_cell(x) for x in (i.published, i.source_name, i.kind, sev.get(i.id, ""),
                                           groups.get(i.id, ""), " ".join(sectors.get(i.id, [])),
                                           i.title, i.url, i.summary, attack_of(i), " ".join(kinds_of(i)),
                                           (regions or {}).get(i.id, PL))])


_MD = re.compile(r"([\\`*_{}\[\]()#+!|<>~])")


def md_safe(text: str, limit: int = 160) -> str:
    """Tekst z internetu do karty Markdown w HA: bez składni Markdown/HTML (np. ![](tracker.gif))."""
    text = " ".join((text or "").split())
    if len(text) > limit:
        text = text[: limit - 1].rstrip() + "…"
    return _MD.sub(r"\\\1", text)


def md_url(url: str) -> str:
    """Link do [tytuł](link) w karcie HA: nawias w adresie zamknąłby link i dokleił np. obrazek śledzący."""
    return re.sub(r"[()\[\]\\`|]", lambda m: f"%{ord(m.group()):02X}", url)


def write_ha(items: list[Item], path: Path, groups: dict[str, str], sev_cfg: dict, rows: int = 10) -> None:
    """ha.json — mały, stabilny format dla Home Assistant (REST sensor + karta Markdown).
    Jeden wiersz na wątek albo pojedynczy wpis, najnowsze na górze, ~3 KB (limit atrybutów HA: 16 KB)."""
    now = datetime.now(timezone.utc)
    members: dict[str, list[Item]] = {}
    for i in items:
        if g := groups.get(i.id):
            members.setdefault(g, []).append(i)
    out, seen = [], set()
    for i in items:  # posortowane od najnowszych
        g = groups.get(i.id)
        if g and g in seen:
            continue
        grp = members[g] if g else [i]
        if g:
            seen.add(g)
        latest = grp[0]
        out.append({
            "title": md_safe(latest.title),
            "url": md_url(latest.url),               # już przefiltrowany do http(s) przez safe_url
            "source": md_safe(latest.source_name, 40),
            "kind": latest.kind,
            "severity": group_severity(grp, sev_cfg) if g else item_severity(latest, sev_cfg),
            "group": md_safe(g, 40) if g else None,
            "count": len(grp),
            "sources": len({x.source for x in grp}),
            "published": latest.published,
        })
        if len(out) >= rows:
            break
    day = [i for i in items if (now - i.published_dt).total_seconds() < 86400]
    payload = {
        "version": 1,
        "generated": now.replace(microsecond=0).isoformat(),
        "count_24h": len(day),
        "rw_24h": sum(1 for i in day if i.kind == "ransomware"),
        # spójne z kartą: wątek z 24 h liczy się swoją wagą wątku (np. Orlen ×15 → S4)
        "max_severity_24h": max([item_severity(i, sev_cfg) for i in day] +
                                [r["severity"] for r in out
                                 if (now - parse_iso(r["published"])).total_seconds() < 86400] or [0]),
        "rows": out,
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def write_rss(items: list[Item], path: Path, site_url: str = "",
              groups: dict[str, str] | None = None, title: str = TITLE) -> None:
    groups = groups or {}
    rss = ET.Element("rss", version="2.0")
    ch = ET.SubElement(rss, "channel")
    ET.SubElement(ch, "title").text = title
    ET.SubElement(ch, "link").text = site_url or "https://github.com/"
    ET.SubElement(ch, "description").text = DESC
    ET.SubElement(ch, "language").text = "pl"
    ET.SubElement(ch, "lastBuildDate").text = format_datetime(datetime.now(timezone.utc))
    for i in items:
        e = ET.SubElement(ch, "item")
        prefix = {"ransomware": "[ransomware] ", "reported": "[zgłoszone] "}.get(i.kind, "")
        ET.SubElement(e, "title").text = f"{prefix}{i.title}"
        ET.SubElement(e, "link").text = i.url
        ET.SubElement(e, "guid", isPermaLink="false").text = i.id
        ET.SubElement(e, "pubDate").text = format_datetime(i.published_dt)
        ET.SubElement(e, "category").text = i.source_name
        if g := groups.get(i.id):
            ET.SubElement(e, "category").text = g
        ET.SubElement(e, "description").text = i.summary
    ET.indent(rss)
    ET.ElementTree(rss).write(path, encoding="utf-8", xml_declaration=True)


def write_sub_feeds(items: list[Item], out: Path, site_url: str, groups: dict[str, str]) -> None:
    d = out / "feeds"
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    by_group = members_of(items, groups)
    by_src: dict[tuple[str, str], list[Item]] = {}
    for i in items:
        by_src.setdefault((i.source, i.source_name), []).append(i)
    for g, its in by_group.items():
        write_rss(its, d / f"group-{slug(g)}.xml", site_url, groups, f"{TITLE} — {g}")
    for (sid, name), its in by_src.items():
        write_rss(its, d / f"source-{slug(sid)}.xml", site_url, groups, f"{TITLE} — {name}")


# ───────────────────────────── HTML pieces ─────────────────────────────

def _sev_badge(n: int) -> str:
    word = "bardzo poważne" if n >= 5 else "poważne"
    return f'<span class="sev s{n}" title="Ocena automatyczna: {n} na 5">{word}</span>' if n >= 4 else ""


def local(dt: datetime) -> datetime:
    """Czas polski: strona jest dla ludzi w Polsce. W plikach (JSON, CSV) zostaje UTC."""
    return dt.astimezone(WARSAW)


def _found(i: Item) -> datetime | None:
    """Lista incydentów podaje sam dzień, więc pokazujemy, kiedy radar znalazł wpis. None: zwykły wpis albo nie wiadomo
    (pierwsze pobranie listy, __main__.py: first_seen = published)."""
    return parse_iso(i.first_seen) if i.extra.get("listed") and _fs(i) > _ts(i.published) else None


def _moment(i: Item) -> datetime:
    """Kiedy wpis się pojawił: do kolejności w dniu i „ostatniej doby”. Znaleziony innego dnia zostaje przy dacie ze źródła."""
    found = _found(i)
    return found if found and local(found).date() == local(i.published_dt).date() else i.published_dt


def _clock(i: Item, tag: str, show_date: bool = False) -> str:
    """Godzina po lewej; „ile temu” dopisuje app.js z data-ts. Godzina z innego dnia niż nagłówek ma przy sobie datę."""
    found, day = _found(i), local(i.published_dt)
    dt = local(found) if found else day
    why = ""
    if i.extra.get("listed"):
        why = f"Radar znalazł ten wpis {dt:%d.%m o %H:%M}. Źródło podaje sam dzień: {day:%d.%m}" if found else "Źródło podaje sam dzień, bez godziny"
    return (f'<{tag} class="t" data-ts="{int(dt.timestamp())}"' + (f' title="{why}"' if why else "")
            + f'>{dt.strftime("%d.%m %H:%M" if show_date or dt.date() != day.date() else "%H:%M")}</{tag}>')


def _title(i: Item) -> str:
    """Deklaracja przestępców: sama nazwa firmy, bo nazwa grupy jest w opisie pod spodem."""
    return i.title.split(" — ")[0] if i.kind == "ransomware" else i.title


def _tags(attack: str, sect: list[str], names: dict[str, str]) -> str:
    """Znaczniki typu ataku i branży; klik = filtr (tabindex=-1: z klawiatury są panele i paleta)."""
    out = (f'<button type="button" tabindex="-1" class="sect atk" data-attack="{escape(attack)}" '
           f'title="Pokaż tylko: {escape(ATTACKS[attack])}{f" ({JARGON[attack]})" if attack in JARGON else ""}">'
           f'{escape(ATTACKS[attack])}</button>') if attack else ""
    return out + "".join(
        f'<button type="button" tabindex="-1" class="sect" data-sector="{escape(s)}" '
        f'title="Pokaż tylko: {escape(names.get(s, s))}">{escape(names.get(s, s))}</button>' for s in sect[:2])


def in_scope(region: str) -> bool:
    return region == PL


def _article(i: Item, sev: int, show_date: bool = False, sect: list[str] | None = None,
             names: dict[str, str] | None = None, skip: tuple[str, ...] | set[str] = (), line: str = "",
             region: str = PL, dup: bool = False, badge: str = "", inner: bool = False) -> str:
    """badge: znacznik ze stage().
    skip: znaczniki już widoczne w nagłówku wątku — w środku ich nie powtarzamy.
    inner: wpis w sprawie albo w panelu; nagłówkiem jest wtedy nazwa sprawy, a nie każdy tytuł z osobna.
    dup: ten sam wpis w drugim wątku (artykuł o kilku firmach), nieliczony w sumach."""
    sect, names = sect or [], names or {}
    attack = attack_of(i)
    # przy ofiarach z leak site'ów „RANSOMWARE” jest już przy źródle
    shown_attack = "" if i.kind == "ransomware" or attack in skip else attack
    dt = local(i.published_dt)
    kind_cls = {"ransomware": " rw", "reported": " reported"}.get(i.kind, "")
    text = "" if i.summary.startswith("Article URL:") else i.summary  # stare wpisy z hnrss
    summary = f'<div class="sum">{escape(text)}</div>' if text else ""
    if orig := i.extra.get("orig_title"):
        summary += f'<div class="orig">{escape(orig)}</div>'
    if links := "".join(f'<li><a href="{escape(u)}" target="_blank" rel="noopener noreferrer nofollow">{escape(str(x.get("name") or u))}</a></li>'
                        for x in i.extra.get("links") or [] if (u := safe_url(str(x.get("url") or "")))):
        summary += f'<ul class="links">{links}</ul>'
    domain = i.extra.get("domain") or ""
    tag = "span" if inner else "h3"
    return (
        f'<article class="nav{kind_cls}" data-id="{escape(i.id)}" data-src="{escape(i.source)}" '
        f'data-srcname="{escape(i.source_name)}" data-kind="{escape(i.kind)}" data-sev="{sev}" '
        f'data-ts="{int(_moment(i).timestamp())}" data-fs="{_fs(i)}" data-day="{dt:%Y-%m-%d}" '
        f'data-domain="{escape(domain)}" data-sector="{escape(" ".join(sect))}" data-attack="{attack}" data-region="{region}"'
        + (" data-dup" if dup else "") + ">"
        f'{_clock(i, "div", show_date)}<div class="c">'
        f'<span class="tag">{escape(i.source_name)}</span>{_sev_badge(sev)}'
        + ("" if in_scope(region) else '<span class="reg">zagranica</span>')
        + _stage_badge(badge) + _tags(shown_attack, [s for s in sect if s not in skip], names)
        + f'<{tag} class="ti">' + (f'<a href="{escape(i.url)}" target="_blank" rel="noopener noreferrer nofollow">{escape(_title(i))}</a>'
                               if i.url else f'<a>{escape(_title(i))}</a>') + f"</{tag}>" +
        f"{line}{summary}</div></article>"
    )


def _heatmap(items: list[Item], days: int = 30) -> str:
    today = local(datetime.now(timezone.utc)).date()
    cnt = Counter(local(i.published_dt).date() for i in items)
    top = max([cnt.get(today - timedelta(d), 0) for d in range(days)] + [1])
    cells = []
    for d in range(days - 1, -1, -1):
        day = today - timedelta(d)
        n = cnt.get(day, 0)
        lvl = 0 if n == 0 else min(4, 1 + int(n / top * 3.999))
        cells.append(f'<button class="hm l{lvl}" data-day="{day}" title="{day:%d.%m}: {n} {_pl(n)}"></button>')
    return (f'<div class="heat">{"".join(cells)}</div>'
            f'<div class="heatlg"><span>{today - timedelta(days - 1):%d.%m}</span><span>mniej '
            f'<i class="hm l0"></i><i class="hm l1"></i><i class="hm l2"></i><i class="hm l3"></i>'
            f'<i class="hm l4"></i> więcej</span><span>{today:%d.%m}</span></div>')


def _bars(counter: Counter, n: int = 6) -> str:
    if not counter:
        return '<div class="dim">Brak danych</div>'
    top = counter.most_common(1)[0][1]
    return "".join(f'<div class="brow"><span class="bl">{escape(k or "?")}</span>'
                   f'<span class="bb">{bar(v, top)}</span><span class="bv">{v}</span></div>'
                   for k, v in counter.most_common(n))


def _rw_panel(items: list[Item]) -> str:
    rw = [i for i in items if i.kind == "ransomware"]
    groups = Counter(i.extra.get("group", "") for i in rw)
    sectors = Counter(i.extra.get("sector", "") for i in rw if i.extra.get("sector"))
    return (f'<div class="cols"><div><div class="ph">kto atakuje (nazwy grup przestępczych)</div>{_bars(groups)}</div>'
            f'<div><div class="ph">kogo atakują</div>{_bars(sectors)}</div></div>'
            f'<div class="dim">{len(rw)} {_pl(len(rw), "firma, którą", "firmy, które", "firm, które")} przestępcy wpisali na swoje strony '
            f'w ostatnich 30 dniach. To ich słowa, a nie potwierdzone ataki. Źródło: ransomware.live</div>')


def _status_panel(status: dict, sources: list[dict]) -> str:
    rows = []
    for src in sources:
        s = status.get(src["id"], {})
        ok = s.get("ok")
        calm = quiet(s)
        dot = "ok" if ok and not calm else "warn" if ok else ("bad" if s else "unk")
        last = s.get("last_ok")
        last_html = f'<span class="t" data-ts="{_ts(last)}">{last[11:16]}</span>' if last else "—"
        if s.get("error"):
            info = f'<span class="err" title="{escape(s["error"])}">✖ {escape(s["error"][:70])}</span>'
        elif calm:
            info = f'<span class="quiet">{escape(calm)}</span>'
        elif "value" in s:
            info = f'{s["value"]:,}'.replace(",", " ")
        else:
            info = f'{s.get("fetched", 0)} pobr. · <b>{s.get("new", 0)}</b> nowych'
        feed = ("" if src["type"].startswith("stat_")
                else f'<a href="feeds/source-{slug(src["id"])}.xml" title="RSS tylko z tego źródła">rss</a>')
        rows.append(f'<tr><td><i class="dot {dot}"></i></td><td>{escape(src["name"])}</td>'
                    f'<td class="dim">{escape(src["type"])}</td><td>{last_html}</td><td>{info}</td><td>{feed}</td></tr>')
    okc = sum(1 for src in sources if status.get(src["id"], {}).get("ok"))
    silent = sum(1 for src in sources if quiet(status.get(src["id"], {})))
    return (f'<table class="st"><thead><tr><th></th><th>źródło</th><th>typ</th><th>ostatnio ok</th>'
            f'<th>wynik</th><th></th></tr></thead><tbody>{"".join(rows)}</tbody></table>'
            f'<div class="dim">Działa {okc} z {len(sources)} źródeł'
            + (f', w tym {silent} {_pl(silent, "milczy", "milczą", "milczy")} (pusty kanał albo dawno nic nowego)' if silent else "")
            + '. „Pobr.” to liczba wpisów na temat.</div>'), okc


def _sector_panel(items: list[Item], sectors: dict[str, list[str]], names: dict[str, str]) -> str:
    cnt = Counter(s for i in items for s in sectors.get(i.id, []))
    if not cnt:
        return '<div class="dim">Brak danych</div>'
    top = max(cnt.values())
    rows = "".join(
        f'<button type="button" class="brow sb" data-sector="{escape(sid)}" title="Pokaż tylko: {escape(name)}">'
        f'<span class="bl">{escape(name)}</span><span class="bb">{bar(cnt[sid], top)}</span>'
        f'<span class="bv">{cnt[sid]}</span></button>'
        for sid, name in names.items() if cnt.get(sid))
    return (f'<div class="sects">{rows}</div><div class="dim">Kliknij, żeby zobaczyć tylko te sprawy. '
            f'Branżę rozpoznaje AI, więc może się pomylić.</div>')


def _attack_panel(items: list[Item]) -> str:
    cnt = Counter(a for i in items if (a := attack_of(i)))
    if not cnt:
        return '<div class="dim">Brak danych</div>'
    top = max(cnt.values())
    rows = "".join(
        f'<button type="button" class="brow sb" data-attack="{a}" title="Pokaż tylko: {name}">'
        f'<span class="bl">{name}</span><span class="bb">{bar(cnt[a], top)}</span>'
        f'<span class="bv">{cnt[a]}</span></button>'
        for a, name in ATTACKS.items() if cnt.get(a))
    return (f'<div class="sects">{rows}</div><div class="dim">Kliknij, żeby zobaczyć tylko te sprawy. Rodzaj ataku rozpoznaje AI, więc może się pomylić. '
            f'Ataki z żądaniem okupu to także niepotwierdzone wpisy ze stron przestępców.</div>')


def _filtered_panel(items: list[Item], sev_cfg: dict, out: Path, site: str = "", backup: bool = False) -> str:
    """Panel i pominiete.html, z którego app.js bierze wiersze po rozwinięciu. Wpisy, które AI uznało za poradnik, reklamę albo rzecz nie na temat — ukryte z listy, ale do podejrzenia (AI się myli)."""
    page = out / "pominiete.html"
    if not items:
        page.unlink(missing_ok=True)
        return ""
    cats = Counter((i.extra.get("ai") or {}).get("cat") or "bez oceny" for i in items)
    what = " · ".join(f"{escape(c)} {n}" for c, n in cats.most_common())
    rows = "".join(_article(i, item_severity(i, sev_cfg), show_date=True, inner=True) for i in items)
    subpage(page, "Pominięte wpisy", f'<div id="rows">{rows}</div>', crumb="pominięte wpisy", site=site, loc=page.name, noindex=True,
            desc="Wpisy, które model AI uznał za poradniki, reklamy albo teksty nie na temat. Może się mylić.")
    return (f'<div class="panels"><details class="panel" id="p-ai"><summary class="nav"><span class="dchev">▶</span>'
            f'pominięte wpisy <span class="dim">AI uznała, że to nie wycieki: {what}</span></summary>'
            f'<div class="pbody"><div class="rows" data-from="{page.name}"><p><a href="{page.name}">Zobacz pominięte wpisy</a></p></div><div class="dim">Ocenia model AI (Cloudflare Workers AI{", zapasowo Google Gemini" if backup else ""}) '
            f'i może się mylić.</div></div></details></div>')


def _phish_tile(stats: dict) -> str:
    series = [v for _, v in sorted(stats.get("certpl_hole", {}).items())][-14:]
    if not series:
        return ""
    delta = series[-1] - series[-2] if len(series) > 1 else 0
    sign = "+" if delta >= 0 else "−"
    return (f'<a class="tile p" href="https://cert.pl/lista-ostrzezen/" target="_blank" rel="noopener" '
            f'title="Lista Ostrzeżeń CERT Polska — liczba domen phishingowych (otwiera cert.pl)">'
            f'<b>{series[-1]:,}</b>'.replace(",", " ") +
            f'fałszywych stron na liście CERT Polska <span class="spark">{sparkline(series)}</span> '
            f'<span class="dl">{sign}{abs(delta)}</span></a>')


def _group_tags(label: str, grp: list[Item], sectors: dict[str, list[str]], firms,
                names: dict[str, str]) -> tuple[list[str], str]:
    """(branże, typ ataku) wątku: branża firmy z nazwy wątku, a gdy nieznana — ta, którą ma
    co najmniej połowa wpisów; typ ataku — najczęstszy."""
    known = firms.lookup(label) if firms else None
    if known is not None:
        sect = [s for s in known if s in names]
    else:
        cnt = Counter(s for x in grp for s in sectors.get(x.id, []))
        sect = [s for s, n in cnt.most_common(1) if n * 2 >= len(grp)]
    atk = Counter(a for x in grp if (a := attack_of(x))).most_common(1)
    return sect, atk[0][0] if atk else ""


def _verification(cfg: dict | None) -> str:
    """Potwierdzenie własności strony w Google i Bing (config.yaml → seo). Kod jest publiczny, to nie sekret."""
    seo = (cfg or {}).get("seo") or {}
    return "".join(f'<meta name="{name}" content="{code}">'
                   for key, name in (("google", "google-site-verification"), ("bing", "msvalidate.01"))
                   if re.fullmatch(r"[A-Za-z0-9_-]{16,100}", code := str(seo.get(key) or "")))


def _start(rated: list[tuple[Item, dict]], state: dict[str, Item]) -> Item | None:
    """Pierwszy wpis sprawy, którego nie ma wśród pokazanych. Przy kilku sprawach ta, o której jest najwięcej wpisów,
    a przy remisie najnowsza: lepiej pokazać starą sprawę na wierzchu, niż schować nową."""
    n = Counter(k for _, a in rated for k in a["cases"])
    roots = [i for k in n if (i := state.get(k)) and k in ((i.extra.get("ai") or {}).get("cases") or [])]
    return max(roots, key=lambda i: (n[i.id], i.published_dt), default=None)


UNSURE = "niepewne"


def stage(grp: list[Item], day: str, state: dict[str, Item] | None = None) -> tuple[bool, str]:
    """Miejsce i znacznik; „niepewne”, gdy dwa modele AI różnie oceniły każdy wpis sprawy."""
    top, badge = _stage(grp, day, state)
    return top, badge or (UNSURE if all((i.extra.get("ai") or {}).get("unsure") for i in grp) else "")


def _stage(grp: list[Item], day: str, state: dict[str, Item] | None = None) -> tuple[bool, str]:
    """(na wierzchu dnia?, znacznik) dla wątku albo pojedynczego wpisu.

    Nowa jest sprawa, której pierwszy wpis jest z tego samego dnia albo z poprzedniego. Wcześniejsze sprawy i kary idą do
    zwijanej części dnia. Wpis bez oceny, deklaracja z leak site'u i wszystko niepewne zostaje na wierzchu.
    state: wszystkie wpisy {id: wpis}, także powtórki. Pierwszy wpis sprawy bywa powtórką z Google News, zamiast której
    strona pokazuje wersję prosto z serwisu; początek sprawy bierzemy wtedy stąd."""
    reports = [i for i in grp if i.kind == "reported"]      # zgłoszenia nie mają oceny, liczy się ich data
    rated = [(i, a) for i in grp if i.kind == "news" and (a := i.extra.get("ai") or {}).get("cases")]
    if not rated or len(rated) + len(reports) < len(grp):
        return True, ""
    root = next((i for i, a in rated if i.id in a["cases"]), None) or _start(rated, state or {})
    typ = root.extra["ai"].get("typ") if root else ""
    if typ == "kara" or all(a.get("typ") == "kara" for _, a in rated):
        return False, "kara"
    if root is None:
        return False, "dalszy ciąg"
    if typ not in ("wyciek", "atak"):       # AI nie umiało wskazać sprawy
        return True, ""
    start = local(min(i.published_dt for i in [root, *reports]))
    if (datetime.strptime(day, "%Y-%m-%d").date() - start.date()).days <= 1:
        return True, ""
    return False, f"od {start:%d.%m}"


def _stage_badge(text: str) -> str:
    why = ' title="Dwa modele AI oceniły to różnie: może nie chodzić o konkretny wyciek ani atak"' if text == UNSURE else ""
    return f'<span class="stan"{why}>{escape(text)}</span>' if text else ""


# ───────────────────────────── page ─────────────────────────────

def write_html(items: list[Item], path: Path, groups: dict[str, str] | None = None,
               ctx: dict | None = None) -> None:
    groups, ctx = groups or {}, ctx or {}
    sev_cfg = ctx.get("severity") or {}
    sources_cfg = ctx.get("sources") or []
    status = ctx.get("status") or {}
    # heatmapa i panel ransomware: cały stan, także gdy max_items przytnie listę
    everything = {i.id: i for i in ctx.get("state") or items}
    state = unique([i for i in everything.values() if not hidden(i, ctx.get("hide") or ())])
    sev = {i.id: item_severity(i, sev_cfg) for i in items}
    names = sector_names(ctx.get("sectors"))
    sectors = assign_sectors(items, ctx.get("sectors"), ctx.get("firms"), groups)
    regions = ctx.get("regions") or assign_regions(items, groups, ctx.get("firms"))
    companies = ctx.get("companies") or Companies().build(state, ctx.get("cfg"))
    art = lambda x, show_date=False, skip=(), in_group=False, dup=False, badge="": _article(  # noqa: E731
        x, sev[x.id], show_date, sectors.get(x.id), names, skip, item_line(x, companies, in_group), regions[x.id], dup, badge, in_group)

    srcs = sorted({(i.source, i.source_name) for i in items}, key=lambda x: x[1].lower())
    opts = "".join(f'<option value="{escape(sid)}">{escape(n)}</option>' for sid, n in srcs)

    members = members_of(items, groups)          # od najnowszych; wpis o kilku firmach jest w kilku wątkach

    def in_thread(x: Item) -> str:
        """Znacznik wpisu w wątku: tylko to, czego nie mówi nagłówek."""
        a = x.extra.get("ai") or {}
        return "prawdopodobnie ta sprawa" if a.get("prob") else "kara" if a.get("typ") == "kara" else UNSURE if a.get("unsure") else ""

    def thread(g: str, badge: str) -> str:
        grp = members[g]
        gsev = group_severity(grp, sev_cfg)
        nsrc = len({x.source for x in grp})
        gsect, gatk = _group_tags(g, grp, sectors, ctx.get("firms"), names)
        inner = "".join(art(x, show_date=True, skip={*gsect, gatk}, in_group=True, dup=groups[x.id] != g,
                            badge=in_thread(x)) for x in grp)
        return (
            f'<details class="grp{"" if len(grp) > 1 else " solo"}" data-name="{escape(g)}" data-sev="{gsev}"><summary class="nav">'
            + _clock(grp[0], "span") + '<span class="c">'
            f'<span class="gh"><span class="chev">▶</span><span class="gname" role="heading" aria-level="3">{escape(g)}</span>'
            f'<span class="cnt">{len(grp)} {_pl(len(grp))}</span>{_sev_badge(gsev)}'
            f'{_stage_badge(badge)}{_tags(gatk, gsect, names)}'
            f'<span class="gsrc">{nsrc} {_pl(nsrc, "źródło", "źródła", "źródeł")}</span>'
            f'<a class="grss" href="feeds/group-{slug(g)}.xml" title="Kanał RSS tylko o tej sprawie">RSS</a></span>'
            f'<span class="last">{escape(_title(headline(grp, g)))}</span>{group_line(grp, companies, gatk)}</span></summary>'
            f'<div class="inner">{inner}</div></details>'
        )

    seen_rows: Counter = Counter()      # (dzień, część) → ile wierszy; tak samo liczy app.js
    newest: dict[str, int] = {}         # dzień → kiedy radar zobaczył jego najświeższy wpis
    days: dict[str, tuple[list[str], list[str], list[str]]] = {}       # dzień → (na wierzchu, dalszy ciąg i kary, bez nazwy firmy)
    no_name = unnamed(list(everything.values()))
    done: set = set()
    # od najnowszych według godziny widocznej po lewej; o miejscu sprawy decyduje jej najnowszy wpis
    for i in sorted(items, key=lambda x: _moment(x) if all(members[g][0] is x for g in threads_of(x, groups)) else x.published_dt, reverse=True):
        day = local(i.published_dt).strftime("%Y-%m-%d")
        rows = days.setdefault(day, ([], [], []))
        mine = threads_of(i, groups)
        if not mine:
            top, badge = stage([i], day, everything)
            part = 2 if top and i.id in no_name else int(not top)
            rows[part].append(art(i, badge=badge))
            seen_rows[day, part] += 1
            newest[day] = max(newest.get(day, 0), _fs(i))
        for g in mine:
            if g not in done:
                done.add(g)
                top, badge = stage(members[g], day, everything)
                part = 2 if top and all(x.id in no_name for x in members[g]) else int(not top)
                rows[part].append(thread(g, badge))
                seen_rows[day, part] += 1
                newest[day] = max(newest.get(day, 0), *map(_fs, members[g]))
    days = {d: r for d, r in days.items() if any(r)}

    def later(rows: list[str], label: str = "wcześniejsze sprawy i kary", cls: str = "", why: str = "") -> str:
        return (f'<details class="later{cls}"><summary class="nav"{why}><span class="dchev">▶</span>{label} '
                f'<span class="lcnt">({len(rows)})</span></summary>{"".join(rows)}</details>') if rows else ""

    def nameless(rows: list[str]) -> str:
        return later(rows, "bez nazwy firmy lub niepewne", " noname", ' title="Znamy tylko tytuł albo AI nie jest pewne, że coś się stało. Może to nowa sprawa, a może kolejny tekst o znanej"')

    def day_head(d: str) -> str:
        dt = datetime.strptime(d, "%Y-%m-%d").replace(tzinfo=WARSAW)
        return f'<span class="dname" data-day="{d}">{WEEKDAYS[dt.weekday()]}, {day_name(dt, False)}</span>'

    def day_cases(n: int, rest: int) -> str:
        """Tyle, ile wierszy widać pod dniem; wcześniejsze sprawy mają własną liczbę."""
        return f'{n} {_pl(n, "sprawa", "sprawy", "spraw")}' if n else "tylko wcześniejsze sprawy" if rest else "tylko bez nazwy firmy lub niepewne"

    # najnowszy dzień z czymś do pokazania jest otwarty od razu; gdyby otwierał go dopiero app.js, strona by skakała
    first_day = next(iter(days), "")

    def day_box(d: str, full: bool = True) -> str:
        """full=False: sam nagłówek dnia. Wpisy tego dnia są w starsze.html i dochodzą, zanim ktoś ich potrzebuje."""
        top, rest, unk = days[d]
        n = [seen_rows[d, part] for part in range(3)]
        attrs = (" open" if d == first_day else "") if full else " data-lazy"
        body = f'{"".join(top)}{later(rest)}{nameless(unk)}' if full else '<p class="dim"><a href="starsze.html">Zobacz starsze dni</a></p>'
        return (f'<details class="dayg"{attrs}><summary class="day nav"><span class="dchev">▶</span>{day_head(d)}'
                f'<span class="dcnt">{day_cases(n[0], n[1])}</span></summary><div class="dbody">{body}</div></details>')

    old_days = list(days)[FULL_DAYS:]
    feed = "".join(day_box(d, d not in old_days) for d in days)
    old_page = path.parent / "starsze.html"
    if old_days:
        subpage(old_page, "Starsze dni", f'<h2 class="vh">Dzień po dniu</h2><div id="rows">{"".join(day_box(d) for d in old_days)}</div>', crumb="starsze dni",
                site=base_url(ctx.get("site_url") or ""), loc=old_page.name, noindex=True,
                desc="Starsze wpisy z ostatnich 30 dni o wyciekach danych i cyberatakach w Polsce, dzień po dniu.")
    else:
        old_page.unlink(missing_ok=True)

    now = datetime.now(timezone.utc)
    generated = f"{day_name(now, False)}, {local(now):%H:%M}"
    last24 = sum(1 for i in items if (now - _moment(i)).total_seconds() < 86400)
    n_rw = sum(1 for i in items if i.kind == "ransomware")
    status_html, okc = _status_panel(status, sources_cfg)
    n_threads = sum(len(m) > 1 for m in members.values())
    n_world = sum(not in_scope(regions[i.id]) for i in items)
    stats_tiles = (
        f'<button class="tile" data-act="all" title="Wszystkie wpisy z ostatnich 30 dni (czyści filtry)"><b>{len(items)}</b>{_pl(len(items))}</button>'
        f'<button class="tile g" data-act="24h" title="Tylko ostatnie 24 godziny"><b>{last24}</b>ostatnia doba</button>'
        f'<button class="tile a" data-act="threads" title="Tylko sprawy opisane w co najmniej dwóch artykułach"><b>{n_threads}</b>{_pl(n_threads, "głośna sprawa", "głośne sprawy", "głośnych spraw")}</button>'
        f'<button class="tile r" data-act="rw" title="Tylko firmy, które przestępcy wpisali na swoje strony"><b>{n_rw}</b>niepotwierdzone, od przestępców</button>'
    )
    phish = _phish_tile(ctx.get("stats") or {})
    # informacja o AI tylko wtedy, gdy AI faktycznie coś oceniło (bez sekretów CF nic się nie zmienia)
    filtered = ctx.get("filtered") or []
    ai_name = "Cloudflare, zapasowo Google Gemini" if ctx.get("ai_backup") else "Cloudflare"
    ai_note = ""
    if filtered or any(i.extra.get("ai") for i in items):
        wait = int(ctx.get("ai_waiting") or 0)
        pause = (f" <b>Teraz ma przerwę ({wait} {_pl(wait, 'wpis czeka', 'wpisy czekają', 'wpisów czeka')})</b>, "
                 "więc na liście może być coś nie na temat.") if wait else ""
        ai_note = (f'<div><h3>Kto wybiera</h3><p>Model AI ({ai_name}). Może się mylić, dlatego zostają '
                   f'<a href="#p-ai">pominięte wpisy</a> ({len(filtered)}).{pause}</p></div>')
    boot_info = json.dumps({"items": len(items), "threads": len(members), "rw": n_rw,
                            "sources": len(sources_cfg), "ok": okc, "world": n_world,
                            "retention": ctx.get("retention", 30),
                            "sectors": names, "attacks": ATTACKS,
                            "generated": int(now.timestamp()),
                            # kiedy radar pierwszy raz zobaczył najświeższy wpis ze starszych dni: czy może tam być coś nowego
                            "older": max((t for d, t in newest.items() if d in old_days), default=0),
                            # trwające oszustwa: [pierwszy raz w radarze, ostatni artykuł], do liczby nowych na przycisku
                            "scams": ctx.get("scam_times") or [],
                            "schedule": ctx.get("schedule") or {}})

    site = base_url(ctx.get("site_url") or "")
    page_title = f"{TITLE}: wycieki danych i cyberataki w Polsce"
    schema = json_ld({"@context": "https://schema.org", "@type": "WebSite", "name": TITLE, "url": site,
                      "description": META_DESC, "inLanguage": "pl", "publisher": publisher(site)}) if site else ""

    doc = f"""<!DOCTYPE html>
<html lang="pl" data-theme="green"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{page_title}</title>{social(page_title, META_DESC, site, site)}
<meta name="robots" content="{ROBOTS}">{_verification(ctx.get("cfg"))}{schema}
<meta http-equiv="Content-Security-Policy" content="{CSP}">
<meta name="referrer" content="strict-origin-when-cross-origin">
<link rel="alternate" type="application/rss+xml" href="feed.xml" title="{TITLE}">
{icons()}
<link rel="stylesheet" href="app.css?v={ver("app.css")}">
</head><body data-radar="{escape(boot_info)}">
<div id="boot" hidden><pre id="bootlog"></pre></div>
<main>
<section class="term">
<div class="tbar"><i></i><i></i><i></i><nav class="tnav" aria-label="Na skróty"><a href="#feed" id="leaks">Wycieki</a><a href="oszustwa.html" id="scams">Trwające oszustwa</a><a href="co-zrobic.html">Co zrobić, jak żyć, gdy wyciekło?</a><a href="firmy.html">Wszystkie firmy</a><a class="tip" href="zglos.html" title="Wiesz o wycieku danych? Zgłoś go">Bądź 60: zgłoś, co masz</a></nav></div>
<div class="thead">
<div class="hl"><h1>PL<span class="us"> </span>Breach<span class="us"> </span>Radar <small>wycieki danych i cyberataki w Polsce</small></h1><span class="live" id="live">aktualizacja: {generated}</span><span class="next" id="next" hidden></span></div>
<p class="sub"><span class="wide">PL Breach Radar zbiera to, co media i firmy piszą o wyciekach danych. Wpisy wybiera automat i może się pomylić.</span><span class="narrow">Wybiera automat, może się mylić.</span> <a href="#about">Skąd to wiemy?</a></p>
</div>
</section>
{start_section(companies, now, sev_cfg, regions, attack_map.panel(ctx.get("attack_map")))}
<section id="feed"><h2 class="fh2">Co się działo dzień po dniu</h2>
<p id="seen" class="seen">&nbsp;</p>
<p id="scope" class="seen"{"" if n_world else " hidden"}>&nbsp;</p>
<details class="panel" id="p-find"><summary><span class="dchev">▶</span>Szukaj i wybieraj wpisy</summary><div class="pbody">
<div class="bar">
<div class="inp"><label for="q">Szukaj</label><input id="q" type="search" placeholder="np. Tauron, szpital, PESEL" autocomplete="off" spellcheck="false"></div>
<select id="s" aria-label="Źródło"><option value="">wszystkie źródła</option>{opts}</select>
<button id="xa" type="button">rozwiń wszystkie dni</button>
<button id="xc" type="button">zwiń wszystko</button>
</div>
<div class="stats">{stats_tiles}</div>
</div></details>
<div id="chips"></div>
{feed or '<p class="empty">Brak wpisów.</p>'}</section>
<p class="seen" id="older" role="status" hidden></p>
<p class="nores" id="nores" hidden>Nic nie znaleziono. <a href="#" id="clr">Pokaż wszystkie wpisy</a> albo <a href="archive.html" id="arch">szukaj w archiwum</a>.</p>

<section class="more"><h2 class="fh2">Liczby i wykresy</h2>
<div class="panels">
<details class="panel" id="p-heat"><summary class="nav"><span class="dchev">▶</span>ile się dzieje <span class="dim">liczba wpisów każdego dnia</span></summary><div class="pbody">{_heatmap(state)}</div></details>
<details class="panel" id="p-atk"><summary class="nav"><span class="dchev">▶</span>rodzaje ataków <span class="dim">wyciek, włamanie, żądanie okupu…</span></summary><div class="pbody">{_attack_panel(items)}</div></details>
<details class="panel" id="p-sect"><summary class="nav"><span class="dchev">▶</span>branże <span class="dim">kogo dotyczą sprawy</span></summary><div class="pbody">{_sector_panel(items, sectors, names)}</div></details>
<details class="panel" id="p-rw"><summary class="nav"><span class="dchev">▶</span>ataki z żądaniem okupu <span class="dim">co o polskich firmach piszą przestępcy</span></summary><div class="pbody">{_rw_panel(state)}</div></details>
<details class="panel" id="p-status"><summary class="nav"><span class="dchev">▶</span>źródła <span class="dim">skąd są wpisy i czy wszystko działa</span><i class="dot {"ok" if okc == len(sources_cfg) else "bad"}"></i></summary><div class="pbody">{status_html}</div></details>
</div>
{_filtered_panel(filtered, sev_cfg, path.parent, site, bool(ctx.get("ai_backup")))}
{f'<div class="term"><div class="stats">{phish}</div></div>' if phish else ""}
</section>

<section class="about" id="about"><h2 class="fh2">Skąd to wiemy?</h2>
<div class="facts">
<div><h3>Skąd wpisy</h3><p>Co godzinę z polskich serwisów, mediów i komunikatów firm. Każdy ma link do źródła.</p></div>
{ai_note}
<div><h3 class="rwtxt">Tak twierdzą przestępcy</h3><p>To wpisy z ich stron. Nikt ich nie potwierdził, mogą być nieprawdą.</p></div>
</div>
</section>

<footer><a href="oszustwa.html">Trwające oszustwa</a><a href="co-zrobic.html">Co zrobić, jak żyć, gdy wyciekło?</a><a href="firmy.html">Wszystkie firmy</a><a href="zglos.html">Zgłoś wyciek</a><a href="weekly.html">Tydzień po tygodniu</a><a href="archive.html">Archiwum</a>
<details class="adv" id="adv"><summary>Dla zaawansowanych</summary><div>
<button id="bcmd" type="button" title="Klawisz :">komendy</button><button id="bhelp" type="button" title="Klawisz ?">skróty klawiszowe</button>
<a href="feed.xml">RSS</a><a href="weekly.xml">RSS tygodniowy</a><a href="items.json">JSON</a><a href="items.csv">CSV</a><a href="https://github.com/htomasz/pl-breach-radar">kod źródłowy</a>
<span>dane: ZTS · Niebezpiecznik · Sekurak · CyberDefence24 · ransomware.live · HIBP · CERT Polska i inne</span></div></details></footer>
</main>

<div id="palette" hidden><div class="pbox"><div class="prow"><span>:</span><input id="pin" autocomplete="off" spellcheck="false" placeholder="help · src sekurak · since 24h · rw · sev 4 · sector zdrowie · attack wyciek · theme amber · check domena.pl"></div><div id="pout"></div></div></div>

<div id="help" hidden><div class="hbox">
<div class="hh">// skróty klawiszowe <span class="dim">— Esc zamyka</span></div>
<div class="hcols"><dl>
<dt>j / k</dt><dd>następny / poprzedni</dd><dt>o, Enter</dt><dd>otwórz link · rozwiń</dd>
<dt>x, Space</dt><dd>zwiń / rozwiń</dd><dt>h / l</dt><dd>wyjdź poziom wyżej / wejdź</dd>
<dt>g g / G</dt><dd>początek / koniec</dd><dt>/</dt><dd>szukaj</dd><dt>:</dt><dd>paleta komend</dd>
<dt>r</dt><dd>tylko deklaracje przestępców</dd><dt>t</dt><dd>zmień motyw</dd>
<dt>Esc</dt><dd>wyczyść filtry</dd></dl>
<dl><dt>:src &lt;id&gt;</dt><dd>źródło (all = wszystkie)</dd><dt>:since 24h</dt><dd>okno czasu (h/d/w, all)</dd>
<dt>:sev 4</dt><dd>minimalna waga 1–5</dd><dt>:rw</dt><dd>tylko deklaracje przestępców</dd>
<dt>:day 2026-12-18</dt><dd>jeden dzień</dd><dt>:sector zdrowie</dt><dd>branża (all = wszystkie)</dd><dt>:attack wyciek</dt><dd>typ ataku (all = wszystkie)</dd><dt>:theme amber</dt><dd>green · amber · blue</dd>
<dt>:world</dt><dd>pokaż / ukryj zagranicę</dd><dt>:new</dt><dd>tylko nowe od poprzedniego wejścia</dd><dt>:forget</dt><dd>zapomnij, co widziałeś</dd>
<dt>:check domena.pl</dt><dd>czy domena jest w danych</dd><dt>:export csv</dt><dd>csv · json</dd>
<dt>:open · :close</dt><dd>rozwiń / zwiń wszystko</dd><dt>:status · :boot</dt><dd>panel źródeł · intro</dd></dl></div>
<div class="dim">// filtry lądują w URL — link z #q=tauron&amp;src=sekurak otwiera ten sam widok</div>
</div></div>

<script src="app.js?v={ver("app.js")}" defer></script>
</body></html>"""
    path.write_text(doc, encoding="utf-8")


def write_archive(archive, out_dir: Path, state: list[Item] | None = None, site: str = "") -> int:
    """public/archive/RRRR-MM.json (archiwum + bieżące 30 dni) i index.json z liczbą wpisów.
    Strona archive.html pobiera plik miesiąca dopiero po jego rozwinięciu albo przy szukaniu."""
    d = out_dir / "archive"
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    rows = {i.id: i for i in (archive.items() if archive else [])}
    rows.update({i.id: i for i in state or []})
    by_month: dict[str, list[Item]] = {}
    for i in sorted(rows.values(), key=lambda i: i.published_dt, reverse=True):
        by_month.setdefault(local(i.published_dt).strftime("%Y-%m"), []).append(i)
    index = []
    for m, its in by_month.items():
        (d / f"{m}.json").write_text(json.dumps([public_row(i) for i in its], ensure_ascii=False,
                                                separators=(",", ":")), encoding="utf-8")
        index.append({"month": m, "count": len(its)})
    (d / "index.json").write_text(json.dumps({"months": index}), encoding="utf-8")
    body = ("""<div class="bar"><div class="inp"><label for="aq">Szukaj</label>"""
            """<input id="aq" type="search" placeholder="np. Tauron, szpital, PESEL" autocomplete="off" spellcheck="false"></div></div>"""
            """<p class="dim">Wszystko, co zebraliśmy. Szukać można też po dacie, np. 5 grudnia 2026 albo 2026-12-05.</p>"""
            """<p class="dim" id="ainfo">Wczytuję archiwum…</p><div id="ares"></div><div id="atree"></div>""")
    subpage(out_dir / "archive.html", "Archiwum wycieków danych i cyberataków", body, "archive.js",
            heading="Archiwum", crumb="archiwum", site=site, loc="archive.html",
            desc="Archiwum polskich wycieków danych, włamań i ataków ransomware. Szukaj po firmie, domenie lub dacie, "
                 "rok po roku i dzień po dniu.", schema=[breadcrumbs(site, ("Archiwum", "archive.html"))])
    return len(index)


def render_all(items: list[Item], out_dir: Path, site_url: str = "",
               groups: dict[str, str] | None = None, ctx: dict | None = None) -> None:
    groups, ctx = groups or {}, ctx or {}
    out_dir.mkdir(parents=True, exist_ok=True)
    # malutki plik, który strona odpytuje, żeby wiedzieć, czy są nowe dane (bez pobierania 200 KB)
    (out_dir / "meta.json").write_text(json.dumps({
        "generated": int(datetime.now(timezone.utc).timestamp()), "count": len(items)}), encoding="utf-8")
    sev = {i.id: item_severity(i, ctx.get("severity") or {}) for i in items}
    sectors = assign_sectors(items, ctx.get("sectors"), ctx.get("firms"), groups)
    regions = assign_regions(items, groups, ctx.get("firms"))
    archive = ctx.get("archive")
    state = ctx.get("state") or items
    # strony firm: bieżące 30 dni i całe archiwum, bez wpisów ukrytych (poradniki, reklamy)
    history = {i.id: i for i in (archive.items() if archive else [])}
    history.update({i.id: i for i in state})
    companies = Companies(ctx.get("companies_path")).build(
        unique([i for i in history.values() if not hidden(i, ctx.get("hide") or ())]), ctx.get("cfg"))
    scams = ctx.get("scams")
    scam_rows, scam_days = (scams.scams(), scams.active) if scams else ([], scam_page.ACTIVE_DAYS)
    ctx = {**ctx, "companies": companies, "regions": regions, "site_url": site_url, "scam_times": scam_page.times(scam_rows, scam_days)}
    names = sector_names(ctx.get("sectors"))
    ctx["attack_map"] = attack_map.build(items, groups, lambda name, grp: _group_tags(name, grp, sectors, ctx.get("firms"), names)[0],
                                         ctx.get("firms"), int(ctx.get("retention", 30)), history=history)
    attack_map.write(ctx["attack_map"], out_dir)
    write_json(items, out_dir / "items.json", groups, sev, sectors, companies.kinds_of, regions)
    write_csv(items, out_dir / "items.csv", groups, sev, sectors, companies.kinds_of, regions)
    write_ha(items, out_dir / "ha.json", groups, ctx.get("severity") or {})
    write_badges(out_dir, len(items), ctx.get("status") or {}, ctx.get("sources") or [], ctx.get("retention", 30))
    write_rss(items, out_dir / "feed.xml", site_url, groups)
    write_sub_feeds(items, out_dir, site_url, groups)
    write_html(items, out_dir / "index.html", groups, ctx)
    write_pages(companies, out_dir, site_url, ATTACKS, attack_of)
    companies.save()
    site = base_url(site_url)
    scam_page.write(scam_rows, out_dir, site, scam_days)
    write_archive(archive, out_dir, state, site)
    # tydzień: cały stan + archiwum z ostatnich miesięcy (8 tygodni wychodzi poza retencję)
    hist = {i.id: i for i in (archive.items(archive.months()[-4:]) if archive else [])}
    hist.update({i.id: i for i in state})
    hist = {k: i for k, i in hist.items() if not hidden(i, ctx.get("hide") or ())}
    ws = weeks(unique(list(hist.values())), ctx.get("cfg") or {"sectors": ctx.get("sectors"),
                                                       "severity": ctx.get("severity")}, unnamed=unnamed(list(hist.values())))
    write_weekly_rss(ws, out_dir / "weekly.xml", site_url)
    subpage(out_dir / "weekly.html", "Wycieki danych w Polsce tydzień po tygodniu",
            f'<p class="dim">Każdy tydzień liczymy od poniedziałku do niedzieli. <a href="weekly.xml">RSS</a></p>{weekly_body(ws)}',
            heading="Tydzień w wyciekach", crumb="tydzień", site=site, loc="weekly.html",
            desc="Podsumowanie ostatnich tygodni: największe wycieki danych i cyberataki w Polsce, ofiary ransomware "
                 "i najczęściej atakowane branże.", schema=[breadcrumbs(site, ("Tydzień w wyciekach", "weekly.html"))])
    for f in ASSETS:
        shutil.copy(STATIC / f, out_dir / f)
    shutil.copytree(STATIC / "fonts", out_dir / "fonts", dirs_exist_ok=True)

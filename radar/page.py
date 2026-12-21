"""Wspólny szkielet podstron: ten sam wygląd i ten sam CSP co strona główna."""
from __future__ import annotations

import hashlib
import json
import re
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

TITLE = "PL Breach Radar"
ROBOTS = "index,follow,max-image-preview:large,max-snippet:-1"
STATIC = Path(__file__).parent / "static"
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' data:; "
       "connect-src 'self'; base-uri 'none'; form-action 'none'")


def ver(name: str) -> str:
    """Hash pliku w URL — po każdej zmianie przeglądarka pobiera nową wersję zamiast starej z cache."""
    return hashlib.sha256((STATIC / name).read_bytes()).hexdigest()[:10]


def base_url(site_url: str) -> str:
    """Adres strony z ukośnikiem na końcu albo "" (lokalnie, bez SITE_URL)."""
    return site_url.rstrip("/") + "/" if re.match(r"^https?://[^\s\"'<>]+$", site_url or "") else ""


def clip(text: str, limit: int = 158) -> str:
    """Opis dla wyszukiwarki: jedna linia, ucięta na granicy słowa (Google pokazuje ok. 155–160 znaków)."""
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit - 1].rsplit(" ", 1)[0].rstrip(" ,;:.–—") + "…"


def json_ld(data: dict) -> str:
    """Dane strukturalne schema.org. To dane, a nie skrypt, więc CSP zostaje bez zmian. Nazwy firm pochodzą
    z internetu, dlatego < > & zamieniamy na \\uXXXX: tekst nie zamknie znacznika ani nie otworzy komentarza."""
    s = compact(data)
    for ch in "<>&\u2028\u2029":
        s = s.replace(ch, f"\\u{ord(ch):04x}")
    return f'<script type="application/ld+json">{s}</script>'


def breadcrumbs(site: str, *path: tuple[str, str]) -> dict:
    """Okruszki dla Google: (nazwa, adres względem strony głównej)."""
    return {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": n, "name": name, "item": site + loc}
        for n, (name, loc) in enumerate(((TITLE, ""), *path), 1)]}


def publisher(site: str) -> dict:
    return {"@type": "Organization", "name": TITLE, "url": site,
            "logo": {"@type": "ImageObject", "url": site + "icon-512.png", "width": 512, "height": 512}}


def icons(root: str = "") -> str:
    """Adresy ikon bez ?v=…: Google prosi, żeby adres favicony się nie zmieniał."""
    return (f'<link rel="icon" href="{root}favicon.ico" sizes="32x32">'
            f'<link rel="icon" href="{root}favicon.svg" type="image/svg+xml" sizes="any">'
            f'<link rel="icon" href="{root}icon-192.png" type="image/png" sizes="192x192">'
            f'<link rel="apple-touch-icon" href="{root}icon-180.png">'
            '<meta name="theme-color" content="#07090b">')


def social(title: str, desc: str, url: str, site: str = "", kind: str = "website") -> str:
    """Tytuł i opis dla Google oraz podglądu linku w komunikatorach."""
    desc = clip(desc)
    out = f'<meta name="description" content="{escape(desc)}">'
    if url:
        out += (f'<link rel="canonical" href="{escape(url)}"><meta property="og:type" content="{kind}">'
                f'<meta property="og:locale" content="pl_PL"><meta property="og:site_name" content="{TITLE}">'
                f'<meta property="og:title" content="{escape(title)}">'
                f'<meta property="og:description" content="{escape(desc)}"><meta property="og:url" content="{escape(url)}">')
    if url and site:
        img = escape(f'{site}og.png?v={ver("og.png")}')
        out += (f'<meta property="og:image" content="{img}"><meta property="og:image:type" content="image/png">'
                '<meta property="og:image:width" content="1280"><meta property="og:image:height" content="640">'
                f'<meta property="og:image:alt" content="{TITLE}: polskie wycieki danych w jednym miejscu">'
                '<meta name="twitter:card" content="summary_large_image">')
    return out


def subpage(path: Path, title: str, body: str, script: str = "page.js", *, heading: str | None = None,
            crumb: str | None = None, desc: str = "", site: str = "", loc: str = "", root: str = "", noindex: bool = False,
            kind: str = "website", schema: list[dict] | None = None) -> None:
    """root: ścieżka do katalogu głównego („../” dla stron w podkatalogu); site + loc: pełny adres strony.
    schema: dane strukturalne; pomijane bez adresu strony i na stronach z noindex."""
    head = social(title, desc, site + loc if site else "", site, kind) if desc else ""
    head += f'<meta name="robots" content="{"noindex" if noindex else ROBOTS}">'
    if schema and site and not noindex:
        head += json_ld({"@context": "https://schema.org", "@graph": schema})
    path.write_text(f"""<!DOCTYPE html>
<html lang="pl" data-theme="green"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(title)} — {TITLE}</title>
<meta http-equiv="Content-Security-Policy" content="{CSP}">
<meta name="referrer" content="strict-origin-when-cross-origin">{head}
{icons(root)}
<link rel="stylesheet" href="{root}app.css?v={ver("app.css")}">
</head><body class="subpage">
<main>
<section class="term"><div class="tbar"><i></i><i></i><i></i><span>radar@pl-breach: ~/{escape(crumb or title)}</span></div>
<div class="thead"><div class="prompt"><a href="{root or "./"}">← radar</a></div><h1>{escape(heading or title)}</h1></div></section>
{body}
</main><script src="{root}{script}?v={ver(script)}" defer></script>
</body></html>""", encoding="utf-8")


def not_found(path: Path, site: str) -> None:
    """404.html: GitHub Pages pokazuje ją pod każdym nieistniejącym adresem, dlatego linki są od korzenia domeny."""
    root = escape(urlsplit(site).path or "/")
    subpage(path, "Nie ma takiej strony", f"""<div class="prose"><p class="lead">Adres jest błędny albo strona zniknęła.</p>
<p><a class="btn" href="{root}">Sprawdź firmę, sklep lub urząd</a></p>
<ul><li><a href="{root}firmy.html">Wszystkie firmy</a></li><li><a href="{root}co-zrobic.html">Co zrobić, jak żyć, gdy wyciekło?</a></li></ul></div>""",
            crumb="404", root=root, noindex=True)


def redirect(path: Path, target: str, site: str = "") -> None:
    """Stary adres firmy → nowy. target to zawsze nasz slug (małe litery, cyfry, myślniki).
    Bez noindex: natychmiastowe przekierowanie i canonical przenoszą pozycję w Google na nowy adres."""
    if not re.fullmatch(r"[a-z0-9-]+", target):
        raise ValueError(target)
    canon = f'<link rel="canonical" href="{escape(site)}firma/{target}.html">' if site else ""
    path.write_text(f"""<!DOCTYPE html>
<html lang="pl"><head><meta charset="utf-8"><title>{TITLE}</title>
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; base-uri 'none'; form-action 'none'">
{canon}<meta http-equiv="refresh" content="0; url={target}.html">
</head><body><a href="{target}.html">Strona została przeniesiona</a></body></html>""", encoding="utf-8")


def compact(data) -> str:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))

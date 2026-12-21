"""Wspólny szkielet podstron: ten sam wygląd i ten sam CSP co strona główna."""
from __future__ import annotations

import hashlib
import json
import re
from html import escape
from pathlib import Path

TITLE = "PL Breach Radar"
STATIC = Path(__file__).parent / "static"
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' data:; "
       "connect-src 'self'; base-uri 'none'; form-action 'none'")


def ver(name: str) -> str:
    """Hash pliku w URL — po każdej zmianie przeglądarka pobiera nową wersję zamiast starej z cache."""
    return hashlib.sha256((STATIC / name).read_bytes()).hexdigest()[:10]


def base_url(site_url: str) -> str:
    """Adres strony z ukośnikiem na końcu albo "" (lokalnie, bez SITE_URL)."""
    return site_url.rstrip("/") + "/" if re.match(r"^https?://[^\s\"'<>]+$", site_url or "") else ""


def social(title: str, desc: str, url: str) -> str:
    """Tytuł i opis dla Google oraz podglądu linku w komunikatorach."""
    out = f'<meta name="description" content="{escape(desc)}">'
    if url:
        out += (f'<link rel="canonical" href="{escape(url)}"><meta property="og:type" content="website">'
                f'<meta property="og:locale" content="pl_PL"><meta property="og:site_name" content="{TITLE}">'
                f'<meta property="og:title" content="{escape(title)}">'
                f'<meta property="og:description" content="{escape(desc)}"><meta property="og:url" content="{escape(url)}">')
    return out


def subpage(path: Path, title: str, body: str, script: str = "page.js", *, heading: str | None = None,
            crumb: str | None = None, desc: str = "", url: str = "", root: str = "", noindex: bool = False) -> None:
    """root: ścieżka do katalogu głównego („../” dla stron w podkatalogu)."""
    head = (social(title, desc, url) if desc else "") + ('<meta name="robots" content="noindex">' if noindex else "")
    path.write_text(f"""<!DOCTYPE html>
<html lang="pl" data-theme="green"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(title)} — {TITLE}</title>
<meta http-equiv="Content-Security-Policy" content="{CSP}">
<meta name="referrer" content="strict-origin-when-cross-origin">{head}
<link rel="icon" href="data:,">
<link rel="stylesheet" href="{root}app.css?v={ver("app.css")}">
</head><body class="subpage">
<main>
<section class="term"><div class="tbar"><i></i><i></i><i></i><span>radar@pl-breach: ~/{escape(crumb or title)}</span></div>
<div class="thead"><div class="prompt"><a href="{root or "./"}">← radar</a></div><h1>{escape(heading or title)}</h1></div></section>
{body}
</main><script src="{root}{script}?v={ver(script)}" defer></script>
</body></html>""", encoding="utf-8")


def redirect(path: Path, target: str) -> None:
    """Stary adres firmy → nowy. target to zawsze nasz slug (małe litery, cyfry, myślniki)."""
    if not re.fullmatch(r"[a-z0-9-]+", target):
        raise ValueError(target)
    path.write_text(f"""<!DOCTYPE html>
<html lang="pl"><head><meta charset="utf-8"><title>{TITLE}</title>
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; base-uri 'none'; form-action 'none'">
<meta name="robots" content="noindex"><meta http-equiv="refresh" content="0; url={target}.html">
</head><body><a href="{target}.html">Strona została przeniesiona</a></body></html>""", encoding="utf-8")


def compact(data) -> str:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))

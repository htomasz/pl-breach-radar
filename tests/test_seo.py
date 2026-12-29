"""Google i podgląd linków: opisy, adresy kanoniczne, dane strukturalne, ikony, sitemap, 404."""
import json
import re
from datetime import datetime, timedelta, timezone
from html import unescape
from xml.etree import ElementTree as ET

import pytest

from radar import ai, guide
from radar.models import Item
from radar.page import clip, json_ld, redirect
from radar.render import render_all
from radar.weekly import PL

NOW = datetime.now(timezone.utc).replace(microsecond=0)
SITE = "https://radar.example/r/"
EVIL = '</script><!--<script>alert(1)</script>"\u2028&'
LD = re.compile(r'<script type="application/ld\+json">(.*?)</script>', re.S)


def _i(title, firm=None, kind="news", n=0):
    extra = {"ai": {"v": ai.VERSION, "cat": "incydent", "firm": firm, "date": None, "attack": "wyciek", "data": []}}
    return Item("s", "S", title, f"https://x.pl/{n}", (NOW - timedelta(days=1)).isoformat(), "", kind,
                extra if kind == "news" else {})


def _pages(tmp_path, items, site=SITE, **ctx):
    render_all(items, tmp_path, site, {}, {"companies_path": tmp_path / "data" / "companies.json", **ctx})
    return {str(p.relative_to(tmp_path)): p.read_text(encoding="utf-8") for p in tmp_path.rglob("*.html")}


@pytest.fixture
def pages(tmp_path):
    return _pages(tmp_path, [_i("Wyciek z Taurona", "Tauron"), _i("Firma X — Akira", kind="ransomware", n=1)])


def _meta(html, name):
    m = re.search(rf'<meta (?:name|property)="{re.escape(name)}" content="([^"]*)"', html)
    return unescape(m.group(1)) if m else None


def test_every_page_has_unique_title_description_and_canonical(pages):
    pages.pop("404.html")
    titles = [re.search("<title>(.*?)</title>", h).group(1) for h in pages.values()]
    descs = [_meta(h, "description") for h in pages.values()]
    assert len(set(titles)) == len(set(descs)) == len(pages)
    for name, h in pages.items():
        url = SITE + ("" if name == "index.html" else name)
        assert f'<link rel="canonical" href="{url}">' in h and _meta(h, "og:url") == url, name
        assert 40 <= len(_meta(h, "description")) <= 160, name
        assert h.count("<h1") == 1 and _meta(h, "og:image").startswith(SITE + "og.png"), name


def test_only_claims_and_404_are_hidden_from_google(pages):
    hidden = {n for n, h in pages.items() if "noindex" in _meta(h, "robots")}
    assert hidden == {"404.html", "firma/firma-x.html"}
    assert all(bool(LD.search(h)) == (n not in hidden) for n, h in pages.items())


def test_structured_data_is_valid_and_cannot_break_out(tmp_path):
    out = json_ld({"name": EVIL})
    body = LD.fullmatch(out).group(1)
    assert not set("<>&\u2028") & set(body) and json.loads(body) == {"name": EVIL}
    for name, h in _pages(tmp_path, [_i(f"Wyciek {EVIL}", f"Zła {EVIL}")]).items():
        assert "<script>alert" not in h and "<!--" not in h, name
        for block in LD.findall(h):
            assert json.loads(block)["@context"] == "https://schema.org"


def test_icons_are_static_files_without_scripts(tmp_path, pages):
    for f in ("favicon.ico", "favicon.svg", "icon-180.png", "icon-192.png", "icon-512.png", "og.png"):
        assert (tmp_path / f).stat().st_size > 100
    svg = (tmp_path / "favicon.svg").read_text()
    assert not re.search(r"<script|<style|<animate|\son\w+=|href", svg)
    assert all("favicon.svg" in h and "apple-touch-icon" in h for h in pages.values())


def test_404_works_at_any_depth(pages):
    assert set(re.findall(r'(?:href|src)="([^"]+)"', pages["404.html"])) and all(
        u.startswith("/r/") for u in re.findall(r'(?:href|src)="([^"]+)"', pages["404.html"]))


def test_sitemap_has_dates_and_only_indexed_pages(tmp_path, pages):
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    urls = {u.findtext("s:loc", "", ns): u.findtext("s:lastmod", "", ns)
            for u in ET.parse(tmp_path / "sitemap.xml").getroot().findall("s:url", ns)}
    indexed = {SITE + ("" if n == "index.html" else n) for n, h in pages.items() if "noindex" not in _meta(h, "robots")}
    assert set(urls) == indexed and all(re.fullmatch(r"\d{4}-\d\d-\d\d", d) for d in urls.values())
    assert urls[SITE + "co-zrobic.html"] == guide.checked_iso() >= guide.PUBLISHED


def test_verification_codes_from_config(tmp_path):
    good = "abcDEF_-0123456789abcDEF"
    home = _pages(tmp_path, [_i("Wyciek", "Tauron")], cfg={"seo": {"google": good, "bing": '"><script>alert(1)</script>'}})
    assert _meta(home["index.html"], "google-site-verification") == good and "msvalidate" not in home["index.html"]


def test_without_site_url_no_absolute_addresses(tmp_path):
    for h in _pages(tmp_path, [_i("Wyciek", "Tauron")], site="").values():
        assert "canonical" not in h and "og:" not in h and not LD.search(h)


def test_home_is_light_and_older_days_are_not_indexed_twice(tmp_path):
    noon = datetime.now(PL).replace(hour=12, minute=0, second=0, microsecond=0)      # sześć różnych dni, także przy zmianie czasu
    items = [Item("s", "S", f"Wyciek {n}", f"https://x.pl/{n}", (noon - timedelta(days=n)).isoformat(), "opis", "news", {})
             for n in range(6)]
    pages = _pages(tmp_path, items)
    home = pages["index.html"]
    assert home.count("<article") == 3 and home.count("data-lazy") == 3 and pages["starsze.html"].count("<article") == 3
    assert "noindex" in _meta(pages["starsze.html"], "robots") and "starsze" not in (tmp_path / "sitemap.xml").read_text()
    h1 = re.sub("<[^>]+>", "", re.search("<h1>(.*?)<small>", home).group(1)).strip()
    assert h1 == "PL Breach Radar" and f"{h1} zbiera" in home                # nazwa z nagłówka jest też w treści
    assert "starsze.html" not in _pages(tmp_path, items[:3])                 # stary plik nie zostaje


def test_clip_and_redirect(tmp_path):
    assert clip("a  b\nc") == "a b c"
    long = clip("słowo " * 60)
    assert len(long) <= 158 and long.endswith("słowo…")
    redirect(tmp_path / "a.html", "nowa", SITE)
    html = (tmp_path / "a.html").read_text()
    assert f'rel="canonical" href="{SITE}firma/nowa.html"' in html and "noindex" not in html

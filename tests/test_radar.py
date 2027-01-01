import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from xml.etree import ElementTree as ET

from radar.models import Item, normalize_url
from radar.render import render_all
from radar.group import assign_groups
from radar.sources import parse_hibp, parse_ransomware_live, parse_rss, passes_filter
from radar.store import Store

FIX = Path(__file__).parent / "fixtures"
KW = ["wyciek", "ransomware", "atak"]
SRC = {"id": "t", "name": "Test", "filter": True}


def test_normalize_url():
    assert normalize_url("https://Ex.pl/a/?utm_source=x&id=1#f") == "https://ex.pl/a?id=1"


def test_rss_keyword_filter_and_cleanup():
    items = parse_rss((FIX / "feed.xml").read_bytes(), SRC, KW)
    titles = [i.title for i in items]
    assert titles == ["Wyciek danych klientów Tauronu", "Atak ransomware na Orlen"]
    assert items[0].summary == "Możliwy wyciek & PESEL"
    assert items[0].published.startswith("2026-12-17T14:00")


def test_rss_title_only_by_default():
    # "Recenzja routera" nie ma słów w tytule; opis Tauronu ma "wyciek" też w tytule
    items = parse_rss((FIX / "feed.xml").read_bytes(), SRC, ["pesel"])
    assert items == []                      # "PESEL" tylko w opisie
    items = parse_rss((FIX / "feed.xml").read_bytes(), {**SRC, "filter_on": "all"}, ["pesel"])
    assert [i.title for i in items] == ["Wyciek danych klientów Tauronu"]


def test_rss_no_filter_keeps_all():
    items = parse_rss((FIX / "feed.xml").read_bytes(), {**SRC, "filter": False}, KW)
    assert len(items) == 3


def test_rss_date_without_timezone_is_warsaw_time():
    # WNP podaje pubDate bez strefy; wcześniej wpis dostawał datę pobrania
    xml = (b'<?xml version="1.0"?><rss version="2.0"><channel><title>x</title>'
           b'<item><title>Wyciek danych</title><link>https://ex.pl/a</link>'
           b'<pubDate>Mon, 21 Dec 2026 10:58:00</pubDate></item>'
           b'<item><title>Wyciek bez daty</title><link>https://ex.pl/b</link>'
           b'<pubDate>zepsuta data</pubDate></item></channel></rss>')
    items = parse_rss(xml, SRC, KW)
    assert items[0].published.startswith("2026-12-21T09:58")   # CET = UTC+1
    assert items[1].published                                   # fallback: data pobrania


def test_ransomware_live_parsing():
    data = [
        {"victim": "Firma SA", "group": "akira", "discovered": "2026-12-15 08:12:00.123",
         "domain": "firma.pl", "url": "http://abc.onion/x", "activity": "Manufacturing"},
        {"post_title": "Inna Sp. z o.o.", "group_name": "qilin", "published": "2026-12-10"},
        {"group": "x"},  # bez ofiary — pomijany
    ]
    items = parse_ransomware_live(data, {"id": "rl", "name": "RL"})
    assert len(items) == 2
    assert items[0].title == "Firma SA — akira"
    assert ".onion" not in items[0].url
    assert "Domena: firma.pl" in items[0].summary
    assert items[1].published.startswith("2026-12-10")
    assert all(i.kind == "ransomware" for i in items)


def test_store_dedupe_prune_roundtrip(tmp_path):
    st = Store(tmp_path / "s.json")
    now = datetime.now(timezone.utc)
    a = Item("t", "T", "A", "https://x.pl/a?utm_medium=1", now.isoformat())
    a2 = Item("t", "T", "A dup", "https://x.pl/a/", now.isoformat())
    old = Item("t", "T", "Old", "https://x.pl/old", (now - timedelta(days=60)).isoformat())
    assert len(st.add([a, old])) == 2
    assert st.add([a2]) == []           # ten sam URL po normalizacji
    assert st.remove({i.id for i in st.expired(30)}) == 1
    st.save()
    st2 = Store(tmp_path / "s.json")
    assert [i.title for i in st2.sorted()] == ["A"]


def test_render_outputs(tmp_path):
    items = parse_rss((FIX / "feed.xml").read_bytes(), SRC, KW)
    # tytuł z tagiem podany wprost (parsery już je wycinają) — sprawdzamy samo escapowanie przy renderze
    items.append(Item("rl", "RL", "<script>x</script>", "", "2026-12-17T00:00:00+00:00", kind="ransomware"))
    render_all(items, tmp_path)
    ET.parse(tmp_path / "feed.xml")                    # poprawny XML
    assert json.loads((tmp_path / "items.json").read_text())["count"] == 3
    html = (tmp_path / "index.html").read_text()
    assert "<script>x</script>" not in html and "&lt;script&gt;" in html


def test_store_retain(tmp_path):
    st = Store(tmp_path / "s.json")
    st.add([Item("t", "T", "Wyciek X", "https://x.pl/1", "2026-12-17T00:00:00+00:00"),
            Item("t", "T", "3 mld na cyber", "https://x.pl/2", "2026-12-17T00:00:00+00:00")])
    assert st.retain(lambda i: "wyciek" in i.title.lower()) == 1
    assert [i.title for i in st.sorted()] == ["Wyciek X"]


def test_require_any_and_source_keywords():
    src = {"id": "x", "name": "X", "require_any": ["poland"]}
    assert passes_filter("Hackers hit Poland's grid", "", src, [])
    assert not passes_filter("Hackers hit Spain", "", src, [])
    src = {"id": "x", "name": "X", "filter": True, "keywords": ["breach"]}
    assert passes_filter("Big Breach at X", "", src, ["wyciek"])
    assert not passes_filter("Wyciek", "", src, ["wyciek"])


def test_hibp():
    now = datetime.now(timezone.utc).isoformat()
    data = [{"Name": "Ex", "Title": "Ex", "Domain": "ex.pl", "AddedDate": now,
             "BreachDate": "2026-11-01", "PwnCount": 12345, "DataClasses": ["Emails"]},
            {"Name": "Old", "Title": "Old", "Domain": "old.com", "AddedDate": "2020-01-01T00:00:00Z"},
            {"Name": "Com", "Title": "Com", "Domain": "x.com", "AddedDate": now}]
    items = parse_hibp(data, {"id": "h", "name": "HIBP"})
    assert [i.title for i in items] == ["Ex — 12 345 kont", "Com — 0 kont"]
    assert len(parse_hibp(data, {"id": "h", "name": "HIBP", "domain_suffix": [".pl"]})) == 1


def _n(title, src="s"):
    return Item(src, src.upper(), title, f"https://x.pl/{abs(hash(title))}", "2026-12-17T10:00:00+00:00")


def test_grouping_declension_and_tiebreak():
    items = [_n("Orlen „stanął na nogi” po cyberataku"), _n("Cyberatak na Orlen"),
             _n("Służby są w Orlenie i Tauronie"), _n("ORLEN potwierdza atak"),
             _n("Incydent w Comarch BI Point"), _n("Comarch informuje o incydencie"),
             _n("Samotny wpis o Impel")]
    g = assign_groups(items, {"_keywords": ["cyberatak", "incydent"]})
    names = [g.get(i.id) for i in items]
    assert names[:4] == ["Orlen"] * 4
    assert names[4:6] == ["Comarch"] * 2
    assert names[6] is None


def test_render_groups(tmp_path):
    items = [_n("Cyberatak na Orlen"), _n("ORLEN potwierdza atak"), _n("Inny wpis")]
    g = assign_groups(items, {})
    render_all(items, tmp_path, groups=g)
    html = (tmp_path / "index.html").read_text()
    assert html.count('<details class="grp"') == 1 and html.count('class="dayg"') == 1 and 'class="cnt">2 wpisy<' in html


class _Resp:
    def __init__(self, data): self._d = data
    def raise_for_status(self): pass
    def json(self): return self._d


class _Sess:
    def __init__(self, data): self.data, self.calls = data, []
    def post(self, url, **kw):
        self.calls.append((url, kw)); return _Resp(self.data)


def test_translate_deepl(monkeypatch, tmp_path):
    from radar.translate import translate_items
    monkeypatch.setenv("DEEPL_API_KEY", "abc:fx")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    en = Item("bc", "BC", "Polish bank hacked", "https://x.com/1", "2026-12-17T00:00:00+00:00", "Data stolen")
    pl = Item("zts", "ZTS", "Wyciek", "https://x.pl/2", "2026-12-17T00:00:00+00:00")
    sess = _Sess({"translations": [{"text": "Zhakowano polski bank"}]})
    n = translate_items([en, pl], {"bc": "en", "zts": "pl"}, sess)
    assert n == 1 and sess.calls[0][0] == "https://api-free.deepl.com/v2/translate"
    assert en.title == "Zhakowano polski bank" and en.extra["orig_title"] == "Polish bank hacked"
    assert en.summary == "Data stolen"                        # opis bez zmian
    assert sess.calls[0][1]["json"]["text"] == ["Polish bank hacked"]
    assert pl.title == "Wyciek"
    assert translate_items([en], {"bc": "en"}, sess) == 0     # drugi raz nie tłumaczy
    # oryginał przeżywa zapis i ponowne filtrowanie po angielskich słowach
    st = Store(tmp_path / "s.json"); st.add([en]); st.save()
    it = Store(tmp_path / "s.json").sorted()[0]
    assert passes_filter(it.extra["orig_title"], "", {"filter": True, "keywords": ["hacked"]}, [])


def test_translate_disabled(monkeypatch):
    from radar.translate import translate_items
    monkeypatch.setenv("TRANSLATE_BACKEND", "none")
    en = Item("bc", "BC", "Hacked", "https://x.com/1", "2026-12-17T00:00:00+00:00")
    assert translate_items([en], {"bc": "en"}, _Sess({})) == 0 and en.title == "Hacked"


def test_translate_google_default(monkeypatch):
    import radar.translate as tr
    monkeypatch.delenv("DEEPL_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("TRANSLATE_BACKEND", raising=False)
    monkeypatch.setattr(tr.time, "sleep", lambda s: None)

    class G:
        calls = []
        def get(self, url, params=None, **kw):
            G.calls.append(params["q"])
            return _Resp([[["Polskie firmy ", "Polish firms ", None], ["zaatakowane", "hit", None]], None, "en"])
    en = Item("bc", "BC", "Polish firms hit", "https://x.com/1", "2026-12-17T00:00:00+00:00", "Body text")
    assert tr.translate_items([en], {"bc": "en"}, G()) == 1
    assert en.title == "Polskie firmy zaatakowane" and en.extra["translated"] == "google"
    assert G.calls == ["Polish firms hit"]          # opis nie idzie do Google
    assert en.summary == "Body text"


def test_translate_anthropic(monkeypatch):
    from radar.translate import translate_items
    monkeypatch.delenv("DEEPL_API_KEY", raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    en = Item("bc", "BC", "Hacked", "https://x.com/1", "2026-12-17T00:00:00+00:00", "Long text")
    sess = _Sess({"content": [{"type": "text", "text": '["Zhakowano"]'}]})
    assert translate_items([en], {"bc": "en"}, sess) == 1
    assert en.title == "Zhakowano" and en.summary == "Long text"


def test_excludes():
    from radar.sources import set_excludes
    set_excludes({"exclude": {"title": ["jak zastrzec"], "url": ["/poradniki/"]}})
    src = {"id": "tp", "name": "TP", "filter": True}
    kw = ["pesel", "wyciek"]
    assert not passes_filter("Jak zastrzec numer PESEL? Musisz wiedzieć po ostatnich wyciekach", "", src, kw)
    assert not passes_filter("Wyciek PESEL", "", src, kw, "https://telepolis.pl/artykuly/poradniki/x")
    assert passes_filter("Wyciek PESEL z Tauronu", "", src, kw, "https://telepolis.pl/wiadomosci/x")
    assert not passes_filter("Wyciek w X", "", {**src, "exclude_title": ["w x"]}, kw)
    set_excludes({})


def test_attacks_and_stats(tmp_path):
    from radar.sources import parse_rw_attacks, count_lines
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    at = parse_rw_attacks([{"victim": "Orlen", "title": "Cyberattack", "url": "https://news.pl/a", "date": now},
                           {"victim": "X", "url": "http://y.onion/z"}], {"id": "a", "name": "A"})
    assert [i.title for i in at] == ["Orlen: Cyberattack"]
    assert count_lines("a.pl\n\n#c\nb.pl\n") == 2


def test_severity():
    from radar.severity import item_severity, group_severity
    rw = Item("r", "R", "Firma — akira", "https://x/1", "2026-12-17T00:00:00+00:00", kind="ransomware")
    big = Item("n", "N", "Wyciek PESEL klientów Tauronu", "https://x/2", "2026-12-17T00:00:00+00:00")
    small = Item("n", "N", "Wyciek w sklepie", "https://x/3", "2026-12-17T00:00:00+00:00")
    assert item_severity(rw) == 3 and item_severity(big) == 3 and item_severity(small) == 1
    grp = [big, Item("a", "A", "Tauron", "https://x/4", "2026-12-17T00:00:00+00:00"),
           Item("b", "B", "Tauron", "https://x/5", "2026-12-17T00:00:00+00:00")]
    assert group_severity(grp) == 4


def test_status_and_stats(tmp_path):
    from radar.meta import Status, Stats
    s = Status(tmp_path / "status.json")
    src = {"id": "a", "name": "A", "type": "rss"}
    s.ok(src, 5, 2); s.save()
    s2 = Status(tmp_path / "status.json"); s2.fail(src, RuntimeError("boom"))
    assert s2.data["a"]["ok"] is False and s2.data["a"]["last_ok"] and s2.data["a"]["fails"] == 1
    st = Stats(tmp_path / "stats.json"); st.record("certpl_hole", 100); st.record("certpl_hole", 110)
    assert len(st.series("certpl_hole")) == 1 and st.series("certpl_hole")[0][1] == 110


def test_full_render(tmp_path):
    from radar.render import sparkline, slug
    assert slug("Łódź Vienna Life!") == "lodz-vienna-life"
    assert sparkline([1, 2, 3]) == "▁▅█"
    items = [_n("Cyberatak na Orlen"), _n("ORLEN potwierdza atak"), _n("Wyciek PESEL")]
    g = assign_groups(items, {})
    ctx = {"status": {"s": {"ok": True, "last_ok": "2026-12-18T10:00:00+00:00", "fetched": 3, "new": 1}},
           "stats": {"certpl_hole": {"2026-12-17": 100, "2026-12-18": 130}},
           "sources": [{"id": "s", "name": "S", "type": "rss"}]}
    render_all(items, tmp_path, groups=g, ctx=ctx)
    for f in ["index.html", "feed.xml", "items.json", "items.csv", "app.js", "app.css",
              "feeds/group-orlen.xml", "feeds/source-s.xml"]:
        assert (tmp_path / f).exists(), f
    html = (tmp_path / "index.html").read_text()
    assert "+30" in html and "Działa 1 z 1 źródeł" in html and 'id="palette"' in html


def test_security_hostile_feed(tmp_path):
    """Wrogie dane z feedu nie mogą wykonać kodu na stronie ani w arkuszu."""
    from html.parser import HTMLParser
    from radar.models import safe_url
    assert safe_url("javascript:alert(1)") == "" and safe_url(" JaVaScRiPt:x") == ""
    assert safe_url("data:text/html,x") == "" and safe_url("vbscript:x") == ""
    assert safe_url('https://a/4"onmouseover="x') == ""
    assert safe_url("https://ok.pl/a?b=1") == "https://ok.pl/a?b=1"
    items = [Item("t", "T", "js", "javascript:alert(1)", "2026-12-18T10:00:00+00:00"),
             Item("t", "T", '=HYPERLINK("http://evil","x")', "https://a/3", "2026-12-18T10:00:00+00:00"),
             Item("t", "T", "</script><script>alert(1)</script>", "https://a/4", "2026-12-18T10:00:00+00:00",
                  '"><svg onload=alert(1)>', extra={"domain": '" onfocus="alert(1)'})]
    render_all(items, tmp_path, groups={}, ctx={"status": {"t": {"ok": False, "error": "<script>x</script>"}},
                                               "sources": [{"id": "t", "name": "<b>", "type": "rss"}]})

    class P(HTMLParser):
        bad = []
        scripts = []
        def handle_starttag(self, t, attrs):
            for k, v in attrs:
                if k.startswith("on") or (k == "href" and (v or "").lower().startswith(("javascript:", "vbscript:"))):
                    self.bad.append((t, k, v))
            if t == "script":
                self.scripts.append(dict(attrs).get("src"))
    p = P(); p.feed((tmp_path / "index.html").read_text())
    assert p.bad == [] and len(p.scripts) == 1 and p.scripts[0].startswith("app.js?v=")  # zero inline <script>
    assert "Content-Security-Policy" in (tmp_path / "index.html").read_text()
    csv_text = (tmp_path / "items.csv").read_text(encoding="utf-8-sig")
    assert "'=HYPERLINK" in csv_text and ',=HYPERLINK' not in csv_text


def test_fetch_size_limit():
    import radar.sources as S

    class R:
        status_code = 200
        is_redirect = False
        def close(self): pass
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def raise_for_status(self): pass
        def iter_content(self, n):
            while True: yield b"x" * n

    class Sess:
        def get(self, *a, **k): return R()
    import pytest
    S_is_public = S._is_public
    S._is_public = lambda u: True
    try:
        with pytest.raises(ValueError, match="MB"):
            S._get(Sess(), "https://x", 5)
    finally:
        S._is_public = S_is_public


def test_ssrf_guard(monkeypatch):
    import socket
    import radar.sources as S
    monkeypatch.delenv("RADAR_ALLOW_PRIVATE", raising=False)
    fake = {"lan.example": "192.168.1.10", "lo.example": "127.0.0.1", "meta.example": "169.254.169.254",
            "v6.example": "::1", "pub.example": "93.184.216.34"}
    monkeypatch.setattr(socket, "getaddrinfo", lambda h, p: [(0, 0, 0, "", (fake[h], p))])
    assert not S._is_public("http://lan.example/feed") and not S._is_public("http://lo.example/")
    assert not S._is_public("http://meta.example/latest") and not S._is_public("http://v6.example/")
    assert not S._is_public("file:///etc/passwd") and S._is_public("https://pub.example/feed")

    class Redir:
        is_redirect = True
        headers = {"location": "http://lan.example/admin"}
        def close(self): pass

    class Sess:
        calls = []
        def get(self, url, **k):
            Sess.calls.append(url); return Redir()
    import pytest
    with pytest.raises(ValueError, match="niepubliczny"):
        S._get(Sess(), "https://pub.example/feed", 5)
    assert Sess.calls == ["https://pub.example/feed"]     # do LAN-u nawet nie zapukał
    monkeypatch.setenv("RADAR_ALLOW_PRIVATE", "1")
    assert S._is_public("http://lan.example/feed")


def test_config_sane():
    import yaml
    from collections import Counter
    cfg = yaml.safe_load(open(Path(__file__).parent.parent / "config.yaml", encoding="utf-8"))
    ids = [s["id"] for s in cfg["sources"]]
    assert [k for k, v in Counter(ids).items() if v > 1] == []          # bez zdublowanych źródeł
    assert all(s["url"].startswith("https://") for s in cfg["sources"] if "url" in s)  # tylko https


def test_retry_on_connection_error(monkeypatch):
    import requests
    import radar.sources as S
    monkeypatch.setattr(S, "_is_public", lambda u: True)
    monkeypatch.setattr(S.time, "sleep", lambda s: None)

    class OK:
        is_redirect = False
        def close(self): pass
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def raise_for_status(self): pass
        def iter_content(self, n): yield b'{"ok": 1}'

    class Flaky:
        n = 0
        def get(self, url, **k):
            Flaky.n += 1
            if Flaky.n < 3:
                raise requests.ConnectionError("SSLEOFError")
            return OK()
    assert S._get(Flaky(), "https://x", 5) == b'{"ok": 1}' and Flaky.n == 3


def test_source_request_auth(monkeypatch):
    from radar.sources import source_request
    src = {"url": "https://free/v2", "url_auth": "https://pro/x", "auth_env": "RL_KEY", "auth_header": "X-API-KEY"}
    monkeypatch.delenv("RL_KEY", raising=False)
    assert source_request(src) == ("https://free/v2", None)
    monkeypatch.setenv("RL_KEY", "abc")
    assert source_request(src) == ("https://pro/x", {"X-API-KEY": "abc"})
    assert source_request({**src, "url_auth": None}) == ("https://free/v2", None)   # bez url_auth → darmowe


def test_min_interval_skips_fetch(tmp_path, monkeypatch):
    import json as _json
    import radar.__main__ as M
    from radar.models import utcnow_iso
    calls = []
    monkeypatch.setattr(M, "fetch_source", lambda src, cfg, s: calls.append(src["id"]) or [])
    monkeypatch.setattr(M, "translate_items", lambda *a, **k: 0)
    (tmp_path / "status.json").write_text(_json.dumps({"slow": {"ok": True, "last_ok": utcnow_iso()}}))
    cfg = {"sources": [{"id": "slow", "name": "S", "type": "rss", "url": "https://x", "min_interval_minutes": 60},
                       {"id": "fast", "name": "F", "type": "rss", "url": "https://y"}], "keywords": []}
    M.run_once(cfg, tmp_path / "items.json", tmp_path / "out", False)
    assert calls == ["fast"]


def test_cron_minutes(tmp_path):
    from radar.__main__ import cron_minutes
    w = tmp_path / "w.yml"
    for cron, want in [('"17,47 * * * *"', [17, 47]), ("'*/15 * * * *'", [0, 15, 30, 45]),
                       ('"7,22,37,52 * * * *"', [7, 22, 37, 52]), ('"5-59/20 * * * *"', [5, 25, 45]),
                       ('"0 */2 * * *"', None)]:
        w.write_text(f"on:\n  schedule:\n    - cron: {cron}\n")
        assert cron_minutes(w) == want, cron
    assert cron_minutes(tmp_path / "brak.yml") is None
    real = Path(__file__).parent.parent / ".github/workflows/radar.yml"
    assert cron_minutes(real) is None   # zapasowy cron co 3 h → licznik bierze minuty z config.yaml


def test_ha_json(tmp_path):
    import json as _json
    from radar.render import md_safe
    assert md_safe("![x](https://t/p.gif) <img> *b*") == "\\!\\[x\\]\\(https://t/p.gif\\) \\<img\\> \\*b\\*"
    now = datetime.now(timezone.utc)
    items = [Item(f"s{n % 3}", f"S{n % 3}", f"Cyberatak na Orlen {n}" if n < 6 else f"Wyciek {n}",
                  f"https://x.pl/{n}", (now - timedelta(minutes=n)).isoformat()) for n in range(20)]
    g = assign_groups(items, {})
    render_all(items, tmp_path, groups=g, ctx={})
    raw = (tmp_path / "ha.json").read_bytes()
    d = _json.loads(raw)
    assert d["version"] == 1 and len(d["rows"]) == 10 and len(raw) < 16_000
    orlen = [r for r in d["rows"] if r["group"] == "Orlen"]
    assert len(orlen) == 1 and orlen[0]["count"] == 6            # wątek = jeden wiersz
    assert d["count_24h"] == 20 and d["max_severity_24h"] >= 1


def test_reported(tmp_path):
    from radar.sources import load_reported
    from radar.severity import item_severity
    d = tmp_path / "reported"; d.mkdir()
    today = datetime.now(timezone.utc).date().isoformat()
    (d / "_WZOR.yaml").write_text("title: wzór\ndate: 2026-01-01\n")
    (d / f"{today}-pepper.yaml").write_text(
        f'title: "Pepper.pl: wyciek bazy"\ndate: {today}\nsource: mail\ndomain: pepper.pl\n'
        "data_leaked: [email, hash hasła]\nurl: javascript:alert(1)\n")
    (d / "zla-data.yaml").write_text("title: X\ndate: wczoraj\n")
    (d / "stary.yaml").write_text("title: Stary\ndate: 2020-01-01\n")
    (d / "sev.yaml").write_text(f"title: Ręcznie S5\ndate: {today}\nseverity: 5\n")
    src = {"id": "reported", "name": "Zgłoszone", "path": "reported"}
    items, errs = load_reported(src, {"retention_days": 30}, tmp_path)
    assert sorted(i.title for i in items) == ["Pepper.pl: wyciek bazy", "Ręcznie S5"]
    assert len(errs) == 1 and "zla-data.yaml" in errs[0]
    pep = next(i for i in items if i.title.startswith("Pepper"))
    assert pep.kind == "reported" and pep.url == "" and pep.extra["domain"] == "pepper.pl"
    assert "Dane: email, hash hasła." in pep.summary and pep.id == f"rep-{today}-pepper"
    assert item_severity(next(i for i in items if "S5" in i.title)) == 5
    # edycja pliku: ten sam id, nowy tytuł, ten sam first_seen
    st = Store(tmp_path / "s.json"); st.upsert(items); seen = st.items[pep.id].first_seen
    (d / f"{today}-pepper.yaml").write_text(f'title: "Pepper.pl: potwierdzony wyciek"\ndate: {today}\n')
    items2, _ = load_reported(src, {"retention_days": 30}, tmp_path)
    assert st.upsert(items2) == [] and st.items[pep.id].title.endswith("potwierdzony wyciek")
    assert st.items[pep.id].first_seen == seen
    # ścieżka poza repo jest odrzucana
    assert load_reported({**src, "path": "../.."}, {}, tmp_path)[1]
    # godzina w czasie polskim → UTC
    (d / "czas.yaml").write_text(f'title: Czas\ndate: {today}\ntime: "22:09"\n')
    t = next(i for i in load_reported(src, {"retention_days": 30}, tmp_path)[0] if i.title == "Czas")
    assert t.published[11:16] in ("21:09", "20:09")             # zima / lato


def test_reported_example_files_valid():
    from radar.sources import load_reported
    root = Path(__file__).parent.parent
    items, errs = load_reported({"id": "r", "name": "R", "path": "reported"}, {"retention_days": 10_000}, root)
    assert errs == [] and any("Pepper" in i.title for i in items)


def test_reported_links(tmp_path):
    from radar.render import _article
    from radar.sources import load_reported
    d = tmp_path / "reported"; d.mkdir()
    today = datetime.now(timezone.utc).date().isoformat()
    head, src = f"title: Stan\ndate: {today}\nlinks:\n", {"id": "reported", "name": "Zgłoszone"}
    (d / "ok.yaml").write_text(head + "  - {name: 'A <b>x</b> & B', url: 'https://a.example/x?a=1&b=2'}\n")
    for n, link in enumerate(("{name: X, url: 'javascript:alert(1)'}", "{name: X, url: 'http://a.example/'}", "{url: 'https://a.example/'}",
                              "{name: X, url: 'https://abc.onion/'}", "{name: X, url: 'https://a.example/?token=1'}", "tekst")):
        (d / f"zly{n}.yaml").write_text(head + f"  - {link}\n")
    items, errs = load_reported(src, {}, tmp_path)
    assert len(items) == 1 and len(errs) == 6
    page = _article(items[0], 1)
    assert '<ul class="links"><li><a href="https://a.example/x?a=1&amp;b=2" target="_blank" rel="noopener noreferrer nofollow">' in page
    assert "<b>x" not in page
    items[0].extra["links"] = [{"name": "X", "url": "javascript:alert(1)"}]        # zmieniony zapis też nie przejdzie
    assert "javascript" not in _article(items[0], 1) and 'class="links"' not in _article(items[0], 1)


def test_reported_region(tmp_path):
    from radar.region import region_of
    from radar.sources import load_reported
    d = tmp_path / "reported"; d.mkdir()
    head = f"title: Stan wyjątkowy w USA\ndate: {datetime.now(timezone.utc).date().isoformat()}\n"
    for name, line in (("a", ""), ("b", "region: polska\n"), ("c", "region: zagranica\n"), ("d", "region: usa\n")):
        (d / f"{name}.yaml").write_text(head + line)
    items, errs = load_reported({"id": "reported", "name": "Zgłoszone"}, {}, tmp_path)
    assert [region_of(i) for i in items] == ["pl", "pl", "swiat"] and len(errs) == 1


def test_pii_lint_help_article_number():
    from radar.sources import pii_findings
    base = "https://help.example.com/hc/en-us/articles/"
    ok = base + "51564498263181-Security-Bulletin"
    assert pii_findings({"url": ok, "links": [{"name": "Komunikat", "url": ok}]}) == []
    for bad in (base + "4222222222222-x",                       # zgadza się suma kontrolna karty
                base + "51564498263181-4111111111111111",       # karta dalej w adresie
                base + "51564498263181-x?token=abc",
                "https://example.com/51564498263181"):          # to nie artykuł pomocy
        assert pii_findings({"url": bad}), bad
        assert pii_findings({"links": [{"name": "x", "url": bad}]}), bad
    assert pii_findings({"summary": ok})                        # wyjątek dotyczy tylko pól z linkiem


def test_pii_lint():
    from radar.sources import pii_findings
    bad = {
        "summary": "Napisz na jan.kowalski@gmail.com",
        "source": "SMS z +48 601 234 567",
        "title": "Firma: wyciek, mój PESEL 90010112345",
        "url": "https://firma.pl/reset?token=abc123",
        "incident_dates": "",
    }
    found = " | ".join(pii_findings(bad))
    for what in ("e-mail", "telefonu", "PESEL", "token w linku"):
        assert what in found, what
    assert pii_findings({"summary": "Cześć Tomasz, piszemy, aby…"})
    assert pii_findings({"summary": "From: noreply@firma.pl"})
    assert pii_findings({"data_leaked": ["jan@x.pl"]})                    # wartość zamiast typu
    assert pii_findings({"summary": "Konto PL61 1090 1014 0000 0712 1981 2874"})
    # bez fałszywych alarmów na typowym, poprawnym zgłoszeniu
    ok = {"title": "Pepper.pl: nieuprawniony dostęp do bazy użytkowników",
          "summary": "Wykryte 16.12 podczas audytu, dostęp od nocy 3/4.12. Zgłoszone do BayLDA. 5 tys. osób, 2026 r.",
          "source": "mail do użytkowników Pepper.pl", "url": "https://www.pepper.pl/komunikat",
          "incident_dates": "2026-12-03 – 2026-12-16",
          "data_leaked": ["nazwa użytkownika", "email", "ID użytkownika", "hash hasła", "PESEL", "telefon"]}
    assert pii_findings(ok) == []


def test_validate_cli(tmp_path, monkeypatch):
    import subprocess, sys
    root = Path(__file__).parent.parent
    r = subprocess.run([sys.executable, "-m", "radar", "--validate"], cwd=root, capture_output=True, text=True)
    assert r.returncode == 0 and "Pepper" in r.stdout


def test_onion_blocked_everywhere():
    from radar.models import safe_url
    # wielkość liter, kropka na końcu, port — nadal .onion
    for u in ("http://abc.ONION/x", "https://abc.onion./x", "http://abc.onion:8080/", "http://onion/"):
        assert safe_url(u) == "", u
    assert safe_url("https://onion.pl/x") == "https://onion.pl/x"  # zwykła domena z "onion" w nazwie
    # RSS: link .onion nie trafia na stronę
    rss = (b'<?xml version="1.0"?><rss version="2.0"><channel><title>t</title>'
           b'<item><title>Wyciek danych firmy</title><link>http://leak.Onion/p</link></item></channel></rss>')
    items = parse_rss(rss, {"id": "x", "name": "X"}, ["wyciek"])
    assert items and items[0].url == ""
    # ransomware.live: wielkie litery → link do ransomware.live, a nazwa grupy bez "/" w ścieżce
    rw = parse_ransomware_live([{"victim": "V", "group": "a/../b", "url": "http://X.ONION/z"}],
                               {"id": "rw", "name": "RW"})
    assert rw[0].url == "https://www.ransomware.live/group/a%2F..%2Fb"


def test_ransomware_fields_cleaned():
    rw = parse_ransomware_live([{"victim": "<b>Firma</b>" + "x" * 500, "group": "<i>g</i>",
                                 "activity": "<script>s</script>"}], {"id": "rw", "name": "RW"})
    i = rw[0]
    assert "<" not in i.title and len(i.title) < 300
    assert i.extra["group"] == "g" and "<" not in i.extra["sector"]

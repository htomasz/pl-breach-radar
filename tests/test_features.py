"""Sektory, archiwum, tydzień, alarm źródeł, wątki PL/EN."""
import json
from datetime import datetime, timedelta, timezone

from radar.alerts import body_for, plan, safe_block
from radar.archive import Archive
from radar.group import assign_groups
from radar.models import Item
from radar.render import render_all
from radar.sector import assign_sectors, sector_names
from radar.store import Store
from radar.translate import translate_items
from radar.weekly import summarize, week_html, week_start, weeks, write_weekly_rss


def _i(title, src="s", when="2026-12-17T10:00:00+00:00", **kw):
    return Item(src, src.upper(), title, f"https://x.pl/{abs(hash((title, when)))}", when, **kw)


# ── sektory ──────────────────────────────────────────

def test_sectors_word_start_and_whole_word():
    items = [_i("Wyciek ze szpitala w Radomiu"), _i("Upgrade serwera"), _i("Blisko paraliżu"),
             _i("Problem z BLIK w banku"), _i("Kolejny atak na firmę")]
    s = assign_sectors(items)
    assert s[items[0].id] == ["zdrowie"]
    assert items[1].id not in s                  # „pge” nie łapie „upgrade”
    assert items[2].id not in s                  # „blik=” nie łapie „blisko”
    assert s[items[3].id] == ["finanse"]
    assert items[4].id not in s                  # „kolejny” to nie kolej


def test_sectors_title_beats_summary_and_config_override():
    it = _i("Cyberatak na Orlen", summary="Problemy z płatnościami kartą w banku")
    assert assign_sectors([it])[it.id] == ["energetyka"]
    quiet = _i("Atak hakerski w Czechach", summary="Atakowano szpital")
    assert assign_sectors([quiet])[quiet.id] == ["zdrowie"]
    cfg = {"zdrowie": {"extra": ["luxmed"]}, "telekom": False, "samorzad": {"name": "samorząd", "keywords": ["gmin"]}}
    names = sector_names(cfg)
    assert "telekom" not in names and names["samorzad"] == "samorząd"
    lux = _i("Wyciek w LuxMed"), _i("Atak na gminę Kórnik")
    s = assign_sectors(list(lux), cfg)
    assert s[lux[0].id] == ["zdrowie"] and s[lux[1].id] == ["administracja", "samorzad"]


def test_sectors_skip_kev():
    kev = Item("cisa-kev", "CISA KEV", "Microsoft bank vuln", "https://x.pl/k", "2026-12-17T10:00:00+00:00", kind="kev")
    assert assign_sectors([kev]) == {}


def test_render_sector_filter_markup_is_escaped(tmp_path):
    items = [_i('Szpital <img src=x onerror=alert(1)>'), _i("Szpital: drugi wpis")]
    render_all(items, tmp_path, ctx={"sectors": {"zdrowie": {"name": '<b>zdr"owie</b>'}}})
    html = (tmp_path / "index.html").read_text()
    assert 'data-sector="zdrowie"' in html and "<img src=x" not in html and "<b>zdr" not in html
    d = json.loads((tmp_path / "items.json").read_text())
    assert d["items"][0]["sectors"] == ["zdrowie"]


# ── wątki PL/EN ──────────────────────────────────────

def test_grouping_joins_english_articles_by_summary_and_orig_title():
    items = [_i("Cyberatak na Orlen"), _i("ORLEN potwierdza atak"), _i("Tauron: wyciek"), _i("Atak na Tauron"),
             _i("Polscy giganci energetyczni ofiarami cyberataków", "bc",
                summary="Two major Polish energy firms, Orlen and Tauron, have been hit."),
             _i("Rafineria odcięta od IT", "tr", extra={"orig_title": "Orlen refinery cut off", "translated": "google"}),
             _i("Giganci energetyczni zgłaszają ataki", "x", extra={"orig_title": "Polish Energy Giants Report Attacks"}),
             _i("Firmy energetyczne ostrzeżone", "y", extra={"orig_title": "Energy Firms Warned"})]
    g = assign_groups(items, {"_keywords": ["cyberatak", "atak", "wyciek"]})
    assert g[items[4].id] == "Orlen"          # pierwsza nazwa w opisie
    assert g[items[5].id] == "Orlen"          # oryginalny tytuł EN
    assert "Energy" not in g.values() and "Polish" not in g.values()   # Title Case EN nie tworzy grup


# ── archiwum ─────────────────────────────────────────

def test_archive_add_dedupe_and_store_expired(tmp_path):
    st = Store(tmp_path / "items.json")
    old = (datetime.now(timezone.utc) - timedelta(days=40)).replace(microsecond=0).isoformat()
    st.add([_i("Stary wpis", when=old), _i("Nowy wpis", when=datetime.now(timezone.utc).isoformat())])
    exp = st.expired(30)
    assert [i.title for i in exp] == ["Stary wpis"]
    a = Archive(tmp_path / "archive")
    ids = {exp[0].id}
    assert a.add(exp) == ids and a.add(exp) == ids and len(a.items()) == 1
    assert a.months() == [old[:7]]
    assert a.items()[0].title == "Stary wpis"
    assert st.remove(ids) == 1 and st.remove(ids) == 0


def test_archive_rejects_bad_month(tmp_path):
    a = Archive(tmp_path)
    try:
        a.load("../../etc/passwd")
        assert False
    except ValueError:
        pass


def test_render_archive_outputs(tmp_path):
    a = Archive(tmp_path / "arch")
    a.add([_i("Archiwalny wpis", when="2026-10-10T10:00:00+00:00")])
    out = tmp_path / "pub"
    render_all([_i("Bieżący wpis")], out, ctx={"archive": a})
    idx = json.loads((out / "archive" / "index.json").read_text())
    assert idx == {"months": [{"month": "2026-12", "count": 1}, {"month": "2026-10", "count": 1}]}
    assert json.loads((out / "archive" / "2026-10.json").read_text())[0]["title"] == "Archiwalny wpis"
    page = (out / "archive.html").read_text()
    assert "Content-Security-Policy" in page and "archive.js?v=" in page and (out / "archive.js").exists()


# ── tydzień ──────────────────────────────────────────

def test_week_start_is_monday_in_poland():
    ws = week_start(datetime(2026, 12, 13, 23, 30, tzinfo=timezone.utc))   # pn 00:30 w Polsce
    assert (ws.year, ws.month, ws.day, ws.weekday()) == (2026, 12, 14, 0)


def test_weekly_summary_rss_and_escaping(tmp_path):
    now = datetime(2026, 12, 17, 12, tzinfo=timezone.utc)
    items = [_i("Cyberatak na Orlen", when="2026-12-09T10:00:00+00:00"),
             _i("ORLEN potwierdza atak", when="2026-12-10T10:00:00+00:00"),
             _i('Szpital <script>alert(1)</script>', when="2026-12-11T10:00:00+00:00"),
             _i("Bieżący tydzień", when="2026-12-16T10:00:00+00:00")]
    ws = weeks(items, {}, n=3, now=now)
    assert ws[0]["total"] == 1 and ws[1]["total"] == 3
    assert ws[1]["threads"][0][0] == "Orlen" and ws[1]["threads"][0][1] == 2
    html = week_html(ws[1])
    assert "<script>" not in html and "&lt;script&gt;" in html
    write_weekly_rss(ws, tmp_path / "w.xml", "https://e.pl/")
    xml = (tmp_path / "w.xml").read_text()
    assert xml.count("<item>") == 1 and "2026-W50" in xml     # bieżący tydzień nie trafia do RSS
    assert "<script>" not in xml


def test_weekly_skips_kev():
    kev = Item("k", "K", "KEV", "https://x.pl/kk", "2026-12-09T10:00:00+00:00", kind="kev")
    ws = summarize([kev], week_start(datetime(2026, 12, 9, tzinfo=timezone.utc)), {})
    assert ws["total"] == 0


# ── alarm źródeł ─────────────────────────────────────

def test_alert_plan():
    status = {"a": {"ok": False, "fails": 6}, "b": {"ok": False, "fails": 2}, "c": {"ok": True, "fails": 0},
              "BAD ID`": {"ok": False, "fails": 99}}
    to_open, to_close = plan(status, {"c": 5, "gone": 7}, 6)
    assert to_open == ["a"] and to_close == ["c", "gone"]
    assert plan(status, {"a": 1}, 6) == ([], [])


def test_alert_body_neutralizes_server_text():
    b = body_for("zts", {"type": "rss<x>", "fails": 7, "last_ok": "2026-12-18T10:00:00+00:00",
                         "error": "```\n@htomasz [klik](https://evil) \x00"}, "")
    block = b.split("```text\n", 1)[1]
    assert block.count("```") == 1 and "\x00" not in block       # nie da się zamknąć bloku kodu
    assert "`rssx`" in b and safe_block("a`b") == "```text\na'b\n```"


# ── tłumaczenie ──────────────────────────────────────

def test_translation_restored_when_source_no_longer_foreign():
    it = _i("Zagubiony — 724 323 kont", "hibp", extra={"orig_title": "TooLost — 724 323 kont", "translated": "google"})
    import os
    os.environ["TRANSLATE_BACKEND"] = "none"
    try:
        translate_items([it], {"hibp": "pl"}, None)
    finally:
        del os.environ["TRANSLATE_BACKEND"]
    assert it.title == "TooLost — 724 323 kont" and "translated" not in it.extra

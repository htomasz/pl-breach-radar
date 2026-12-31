"""Żaden zebrany wpis nie przepada: archiwum z kompletem pól, odrzucone osobno, tydzień z całości."""
import json
import re
from datetime import datetime, timedelta, timezone

import radar.__main__ as M
from radar.archive import Archive, public_row
from radar.models import Item
from radar.render import render_all

NOW = datetime.now(timezone.utc).replace(microsecond=0)


def _i(title, days=0, src="s", kind="news", **extra):
    return Item(src, src.upper(), title, f"https://x.pl/{abs(hash(title))}", (NOW - timedelta(days=days)).isoformat(),
                summary="opis " * 100, kind=kind, extra=extra)


def _run(tmp_path, monkeypatch, feed, keywords=("wyciek",), sources=None, sent=None, **cfg):
    monkeypatch.setattr(M, "fetch_source", lambda src, c, s: [Item(**i.to_dict()) for i in feed if i.source == src["id"]])
    monkeypatch.setattr(M, "translate_items", lambda *a, **k: 0)
    monkeypatch.setattr(M, "notify", lambda items, s: (sent if sent is not None else []).extend(items))
    sources = sources or [{"id": "s", "name": "S", "type": "rss", "url": "https://x", "filter": True}]
    M.run_once({"sources": sources, "keywords": list(keywords), **cfg}, tmp_path / "items.json", tmp_path / "out", True)
    return {d["title"] for d in json.loads((tmp_path / "items.json").read_text())}


def test_expired_item_keeps_all_fields(tmp_path, monkeypatch):
    ai = {"v": 1, "cat": "incydent", "firm": "Orlen", "date": None, "attack": "wyciek"}
    old = _i("Wyciek w Orlenie", 40, ai=ai)
    (tmp_path / "items.json").write_text(json.dumps([old.to_dict()]))
    assert _run(tmp_path, monkeypatch, []) == set()
    [a] = Archive(tmp_path / "archive").items()
    assert a.to_dict() == old.to_dict() and len(a.summary) > 300


def test_refetched_old_item_does_not_erase_archive_and_is_not_new(tmp_path, monkeypatch):
    """Feed wciąż podaje artykuł sprzed 40 dni: ocena AI zostaje, a powiadomienia nie ma."""
    full = _i("Wyciek w Orlenie", 40, ai={"v": 1, "cat": "incydent"}, orig_title="Orlen wyciek leak")
    full.title = "Przetłumaczony tytuł"
    Archive(tmp_path / "archive").add([full])
    feed, sent = [_i("Wyciek w Orlenie", 40), _i("Wyciek dziś")], []
    (tmp_path / "items.json").write_text(json.dumps([_i("Wyciek wczoraj", 1).to_dict()]))
    for _ in range(2):
        _run(tmp_path, monkeypatch, feed, sent=sent)
    [a] = Archive(tmp_path / "archive").items()
    assert a.extra["ai"]["cat"] == "incydent" and a.title == "Przetłumaczony tytuł"
    assert [i.title for i in sent] == ["Wyciek dziś"]


def test_rejected_items_are_kept_off_page_and_come_back(tmp_path, monkeypatch):
    (tmp_path / "items.json").write_text(json.dumps([_i("Wyciek A").to_dict(), _i("Okup B", 1, ai={"v": 1}).to_dict()]))
    assert _run(tmp_path, monkeypatch, []) == {"Wyciek A"}
    assert [i.title for i in Archive(tmp_path / "rejected").items()] == ["Okup B"]
    out = "".join(p.read_text() for p in (tmp_path / "out").rglob("*.*") if p.suffix in (".html", ".json", ".xml", ".csv"))
    assert "Okup B" not in out
    # usunięcie całego źródła z configu to nie poluzowanie filtra
    other = [{"id": "o", "name": "O", "type": "rss", "url": "https://x"}]
    assert "Okup B" not in _run(tmp_path, monkeypatch, [], sources=other)
    assert _run(tmp_path, monkeypatch, [], keywords=("wyciek", "okup")) == {"Wyciek A", "Okup B"}
    assert Archive(tmp_path / "rejected").items() == []


def test_corrupted_month_is_not_overwritten(tmp_path, monkeypatch):
    old = _i("Wyciek stary", 40)
    (tmp_path / "items.json").write_text(json.dumps([old.to_dict()]))
    (tmp_path / "archive").mkdir()
    bad = tmp_path / "archive" / f"{old.published[:7]}.json"
    bad.write_text("{uszkodzony")
    assert _run(tmp_path, monkeypatch, []) == {"Wyciek stary"}     # zostaje w stanie
    assert bad.read_text() == "{uszkodzony"
    bad.write_text("[]")
    assert _run(tmp_path, monkeypatch, []) == set() and len(Archive(tmp_path / "archive").items()) == 1


def test_short_retention_source_goes_to_archive(tmp_path, monkeypatch):
    src = [{"id": "krotkie", "name": "K", "type": "rss", "url": "https://x", "max_age_days": 14}]
    (tmp_path / "items.json").write_text(json.dumps([_i("Wyciek A", 15, "krotkie").to_dict()]))
    assert _run(tmp_path, monkeypatch, [], sources=src) == set()
    assert [i.title for i in Archive(tmp_path / "archive").items()] == ["Wyciek A"]


def test_retired_cve_entries_leave_state_and_archive_but_stay_in_data(tmp_path, monkeypatch):
    fresh, old = _i("CVE-2026-1", 2, "cisa-kev", "kev"), _i("CVE-2026-2", 20, "cisa-kev", "kev")
    (tmp_path / "items.json").write_text(json.dumps([fresh.to_dict(), _i("Wyciek A", 1).to_dict()]))
    Archive(tmp_path / "archive").add([old, _i("Wyciek B", 40)])
    for _ in range(2):      # drugi przebieg niczego nie zmienia
        assert _run(tmp_path, monkeypatch, []) == {"Wyciek A"}
        assert [i.title for i in Archive(tmp_path / "archive").items()] == ["Wyciek B"]
        assert {i.title for i in Archive(tmp_path / "rejected").items()} == {"CVE-2026-1", "CVE-2026-2"}


def test_page_shows_whole_month_and_archive_has_everything(tmp_path):
    a = Archive(tmp_path / "arch")
    a.add([_i("Bardzo stary", 400)])
    state = [_i(f"Wpis {n}", n * 29 / 400) for n in range(400)] + [_i("Reklama <b>x</b>", 2, ai={"cat": "reklama"})]
    shown = state[:-1]
    render_all(shown, tmp_path / "out", ctx={"archive": a, "state": state, "hide": ["reklama"]})
    home, old = [(tmp_path / "out" / f).read_text() for f in ("index.html", "starsze.html")]
    assert home.count("<article") + old.count("<article") == 400 and 0 < home.count("<article") < 60
    days = re.findall(r'class="dname" data-day="([^"]+)"', home)
    assert len(days) >= 29 and days[3:] == re.findall(r'class="dname" data-day="([^"]+)"', old)      # nagłówki wszystkich dni
    d = tmp_path / "out" / "archive"
    idx = json.loads((d / "index.json").read_text())["months"]
    assert sum(m["count"] for m in idx) == 402 and idx == sorted(idx, key=lambda m: m["month"], reverse=True)
    rows = [r for m in idx for r in json.loads((d / f'{m["month"]}.json').read_text())]
    assert len({r["id"] for r in rows}) == 402
    assert [r["title"] for r in rows if r.get("cat") == "reklama"] == ["Reklama <b>x</b>"]
    assert "Reklama" not in (tmp_path / "out" / "weekly.html").read_text()


def test_public_row_has_no_internal_fields():
    r = public_row(_i("x", ai={"cat": "incydent", "firm": "Y"}, orig_summary="s", ai_fail=1))
    assert set(r) == {"id", "source", "source_name", "title", "url", "published", "kind", "summary"}
    assert len(r["summary"]) == 500


def _report(tmp_path, name, days, title="Firma: wyciek", more=""):
    d = tmp_path / "reported"
    d.mkdir(exist_ok=True)
    (d / name).write_text(f'title: "{title}"\ndate: {(NOW - timedelta(days=days)).date()}\n{more}', encoding="utf-8")


def test_old_report_moves_to_archive_and_follows_its_file(tmp_path, monkeypatch):
    long = "Opis zgłoszenia. " * 28
    links = 'links: [{name: "Komunikat", url: "https://x.pl/1"}]\n'
    _report(tmp_path, "stare.yaml", 40, more=f'summary: "{long}"\ndata_leaked: [email, PESEL]\n{links}')
    _report(tmp_path, "nowe.yaml", 1, "Druga: atak")
    sources = [{"id": "reported", "name": "Zgłoszone", "type": "local_reported", "path": "reported"},
               {"id": "s", "name": "S", "type": "rss", "url": "https://x", "filter": True}]
    news, sent = _i("Wyciek w Orlenie", 40), []
    news.published = f"{(NOW - timedelta(days=40)).date()}T01:00:00+00:00"
    archive = Archive(tmp_path / "archive")
    archive.add([news])
    (tmp_path / "items.json").write_text(json.dumps([_i("Wyciek wczoraj", 1).to_dict()]))

    def run():
        return _run(tmp_path, monkeypatch, [], sources=sources, sent=sent, _root=str(tmp_path))
    assert "Druga: atak" in run() and "Firma: wyciek" not in run()
    assert [i.title for i in sent] == ["Druga: atak"]                           # stare zgłoszenie to nie nowość
    before = {f.name: f.read_bytes() for f in (tmp_path / "archive").iterdir()}
    run()
    assert before == {f.name: f.read_bytes() for f in (tmp_path / "archive").iterdir()}     # bez commita co godzinę

    [month] = [f for f in (tmp_path / "out" / "archive").glob("2*.json") if "Firma: wyciek" in f.read_text(encoding="utf-8")]
    [row] = [d for d in json.loads(month.read_text(encoding="utf-8")) if d["kind"] == "reported" and d["title"].startswith("Firma")]
    assert long.strip() in row["summary"] and "Dane: email, PESEL." in row["summary"]         # cały opis, nie 500 znaków
    assert row["extra"]["links"] == [{"name": "Komunikat", "url": "https://x.pl/1"}]

    _report(tmp_path, "stare.yaml", 40, "Firma: poprawione")                    # poprawka zastępuje całość, stara treść nie zostaje
    run()
    [a] = [i for i in archive.items() if i.kind == "reported"]
    assert a.title == "Firma: poprawione" and "Opis" not in a.summary and "links" not in a.extra
    (tmp_path / "reported" / "stare.yaml").unlink()
    run()
    assert [i.title for i in archive.items()] == ["Wyciek w Orlenie"]           # usunięty plik; cudze wpisy nietknięte


def test_report_moves_on_the_day_it_expires_and_missing_folder_clears_nothing(tmp_path, monkeypatch):
    _report(tmp_path, "a.yaml", 10)
    sources = [{"id": "reported", "name": "Zgłoszone", "type": "local_reported", "path": "reported"}]
    kw = {"sources": sources, "_root": str(tmp_path)}
    assert _run(tmp_path, monkeypatch, [], **kw) == {"Firma: wyciek"}
    seen = json.loads((tmp_path / "items.json").read_text())[0]["first_seen"]
    assert _run(tmp_path, monkeypatch, [], retention_days=5, **kw) == set()
    [a] = Archive(tmp_path / "archive").items()
    assert a.title == "Firma: wyciek" and a.first_seen == seen
    (tmp_path / "reported").rename(tmp_path / "gdzie-indziej")                  # obraz Dockera nie ma tego katalogu
    _run(tmp_path, monkeypatch, [], retention_days=5, **kw)
    assert len(Archive(tmp_path / "archive").items()) == 1
    # uszkodzony plik miesiąca zostaje, jak jest
    (tmp_path / "gdzie-indziej").rename(tmp_path / "reported")
    [f] = (tmp_path / "archive").glob("*.json")
    f.write_text("{zepsute")
    _run(tmp_path, monkeypatch, [], retention_days=5, **kw)
    assert f.read_text() == "{zepsute"

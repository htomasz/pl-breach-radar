"""Strona mówi wprost, że część wpisów ocenia AI — ale tylko gdy AI faktycznie działało."""
from radar.models import Item
from radar.render import render_all


def _i(title, ai=None):
    it = Item("s", "S", title, f"https://x.pl/{abs(hash(title))}", "2026-12-17T10:00:00+00:00")
    if ai:
        it.extra["ai"] = {"v": 1, "cat": ai, "firm": None, "date": None, "attack": "inne"}
    return it


def test_ai_note_only_when_ai_was_used(tmp_path):
    render_all([_i("Cyberatak na Orlen")], tmp_path / "a", ctx={})
    assert "model AI" not in (tmp_path / "a" / "index.html").read_text()
    render_all([_i("Cyberatak na Orlen", ai="incydent")], tmp_path / "b",
               ctx={"filtered": [_i("Webinar <b>x</b>", ai="reklama")]})
    html = (tmp_path / "b" / "index.html").read_text()
    assert "model AI" in html and 'href="#p-ai"' in html and "(1)" in html


def test_articles_carry_first_seen_for_new_marker(tmp_path):
    it = Item("s", "S", "Wyciek w Tauronie", "https://x.pl/t", "2026-12-17T10:00:00+00:00",
              first_seen="2026-12-17T12:00:00+00:00")
    render_all([it], tmp_path, ctx={})
    html = (tmp_path / "index.html").read_text()
    assert 'data-fs="1797508800"' in html and 'id="seen"' in html

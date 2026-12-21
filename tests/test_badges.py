"""Pliki dla żywych badge w README (shields.io „endpoint”)."""
import json

from radar.badges import sources_badge
from radar.models import Item
from radar.render import render_all

SRC = [{"id": str(n), "name": "x", "type": "rss"} for n in range(10)]


def _status(ok: int) -> dict:
    return {str(n): {"ok": n < ok} for n in range(10)}


def test_sources_badge_colors():
    assert sources_badge(_status(10), SRC)["color"] == "brightgreen"
    assert sources_badge(_status(9), SRC) == {
        "schemaVersion": 1, "label": "źródła", "message": "9/10 działa", "color": "yellow"}
    assert sources_badge(_status(3), SRC)["color"] == "red"
    assert sources_badge({}, SRC)["message"] == "0/10 działa"     # źródło bez statusu nie udaje działającego
    assert sources_badge({}, [])["message"] == "brak danych"


def test_badges_published_without_feed_text(tmp_path):
    items = [Item("0", "x", "TYTUŁ-Z-FEEDU <script>", "https://x.pl/1", "2026-12-17T10:00:00+00:00")]
    render_all(items, tmp_path, ctx={"status": {"0": {"ok": False, "error": "BŁĄD-Z-SERWERA"}}, "sources": SRC[:1]})
    files = sorted((tmp_path / "badges").iterdir())
    assert [f.name for f in files] == ["items.json", "sources.json"]
    text = "".join(f.read_text(encoding="utf-8") for f in files)
    assert "TYTUŁ" not in text and "BŁĄD" not in text
    assert json.loads(files[0].read_text(encoding="utf-8"))["message"] == "1"

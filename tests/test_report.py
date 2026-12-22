"""Formularz „Zgłoś wyciek”: strona, linki do niej i zgodność z tym, co sprawdza automat."""
import json
import re
from html import unescape

from radar import leak, report
from radar.models import Item
from radar.render import render_all
from radar.sources import _PII


def test_page_is_static_and_linked(tmp_path):
    render_all([], tmp_path)
    page = (tmp_path / "zglos.html").read_text(encoding="utf-8")
    assert re.findall(r"<script[^>]*>", page) == [re.search(r'<script src="report\.js\?v=\w+" defer>', page).group()]
    assert "form-action 'none'" in page and (tmp_path / "report.js").exists()
    assert "nie jest anonimowe" in page
    for p in ("index.html", "firmy.html"):
        assert 'href="zglos.html"' in (tmp_path / p).read_text(encoding="utf-8"), p
    bar = re.search(r'<nav class="tnav".*?</nav>', (tmp_path / "index.html").read_text(encoding="utf-8")).group()
    assert 'href="zglos.html"' in bar and "zgłoś, co masz" in bar


def test_browser_gets_the_same_personal_data_patterns():
    attr = re.search(r'data-pii="([^"]*)"', report.body()).group(1)
    assert [p[:2] for p in json.loads(unescape(attr))] == [[n, rx.pattern] for n, rx in _PII]


def test_every_checkbox_is_recognised_as_its_own_kind():
    values = [unescape(v) for v in re.findall(r'name="data" value="([^"]*)"', report.body())]
    got = [leak.leaked(Item("r", "R", "t", "", "2026-12-22T10:00:00+00:00", kind="reported", extra={"data_leaked": [v]}))
           for v in values]
    assert got == [[k] for k in leak.KINDS]

"""Strona ma być zrozumiała bez znajomości IT: zwykłe słowa, polski czas, najpierw sprawy, potem wykresy."""
import re

from radar.group import assign_groups
from radar.leak import KINDS
from radar.models import Item
from radar.pages import data_tags
from radar.render import render_all


def _i(n, title, when, kind="news", **extra):
    return Item("s", "S", title, f"https://x.pl/{n}", when, kind=kind, extra=extra)


def _home(tmp_path, items):
    render_all(items, tmp_path, groups=assign_groups(items, {}),
               ctx={"sources": [{"id": "s", "name": "S", "type": "rss"}], "stats": {"certpl_hole": {"2026-12-16": 5}}})
    return (tmp_path / "index.html").read_text(encoding="utf-8")


def _text(html):
    """To, co widać bez rozwijania „dla zaawansowanych”, palety i pomocy."""
    body = html.split("<main>")[1].split("</main>")[0]
    body = re.sub(r'<details class="adv".*?</details>', "", body, flags=re.S)
    return " ".join(re.sub(r"<[^>]+>", " ", body).split())


def test_no_jargon_on_the_page(tmp_path):
    text = _text(_home(tmp_path, [_i(1, "Atak na Orlen", "2026-12-17T10:00:00+00:00"),
                                  _i(2, "Firma — akira", "2026-12-17T09:00:00+00:00", "ransomware", group="akira")]))
    for word in ("tail -f", "//", "leak site", "UTC", ":sector", "config.yaml", "klik =", "akira —", "komendy", "skróty"):
        assert word not in text, word
    assert "przestępc" in text


def test_plus_n_reveals_the_hidden_kinds():
    html = data_tags(["pesel", "dowod", "zdrowie", "haslo", "telefon", "obcy"], limit=3)
    head, rest = html.split('<span class="dm">')
    assert "hasło" not in head and 'aria-label="Jeszcze 2: hasło, telefon">+2</button>' in rest
    assert all(f'href="co-zrobic.html#{k}"' in rest for k in ("haslo", "telefon")) and "obcy" not in html
    assert "+" not in data_tags(["pesel", "haslo"], limit=2) and 'class="dm"' not in data_tags(list(KINDS))


def test_list_first_charts_below(tmp_path):
    html = _home(tmp_path, [_i(1, "Atak na Orlen", "2026-12-17T10:00:00+00:00")])
    order = [html.index(x) for x in ('id="fq"', 'id="feed"', 'class="dayg"', 'id="p-heat"', 'id="p-status"', 'id="about"', 'id="adv"')]
    assert order == sorted(order)


def test_days_and_hours_in_polish_time(tmp_path):
    html = _home(tmp_path, [_i(1, "Wyciek w nocy", "2026-12-16T23:30:00+00:00")])
    assert "czwartek, 17 grudnia" in html and 'data-day="2026-12-17"' in html and ">00:30</div>" in html
    assert (tmp_path / "items.json").read_text(encoding="utf-8").count("2026-12-16T23:30:00+00:00") >= 1     # dane bez zmian
    late = _i(2, "Wyciek na koniec miesiąca", "2026-11-30T23:30:00+00:00")
    render_all([late], tmp_path)
    assert (tmp_path / "archive/2026-12.json").exists() and not (tmp_path / "archive/2026-11.json").exists()


def test_day_counts_rows_not_articles(tmp_path):
    html = _home(tmp_path, [_i(n, f"Atak na Orlen, część {n}", f"2026-12-17T1{n}:00:00+00:00") for n in range(4)])
    assert '<span class="cnt">4 wpisy</span>' in html and '<span class="dcnt">1 sprawa</span>' in html

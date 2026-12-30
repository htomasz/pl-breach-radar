"""Mapa i wykres ataków: kraj ofiary, dzień najstarszego wpisu, pytanie do AI, bezpieczne wstawianie na stronę."""
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
import yaml

from radar import attack_map, country
from radar.country import country_of, parse
from radar.firms import Firms
from radar.group import assign_groups
from radar.journal import Journal
from radar.models import Item
from radar.render import render_all

NOW = datetime(2026, 12, 30, 18, 0, tzinfo=timezone.utc)
ON = {"enabled": True}


def _i(n, title, firm=None, day="2026-12-20", typ="wyciek", kind="news", root=None, **kw):
    i = Item("s", "S", title, f"https://x.example/{n}", f"{day}T10:00:00+00:00", kind=kind, summary=kw.pop("summary", ""), extra=kw)
    if kind == "news":
        i.extra["ai"] = {"v": 5, "typ": typ, "cat": "incydent", "firm": firm, "attack": "wyciek", "cases": [root or i.id]}
    return i


def _firms(**known):
    f = Firms()
    f.firms = {k: {"name": k, "country": cc} for k, cc in known.items()}
    return f


# ── kraj ───────────────────────────────────────────

@pytest.mark.parametrize("title,firm,kw,want", [
    ("Atak hakerski na Netto w Danii", "Netto", {}, "DK"),
    ("Cyberatak na hiszpańskiego operatora płatności", None, {}, "ES"),
    ("Cyberatak na polską firmę pożyczkową", None, {}, "PL"),
    ("Kolejny atak. Axpo potwierdza incydent w Polsce", "Axpo", {}, "PL"),          # tytuł wygrywa z siedzibą
    ("Możliwy wyciek danych Polaków z czeskiej platformy", "GoOut", {}, "CZ"),
    ("Flaconi.pl: wyciek danych", "Flaconi.pl", {}, "PL"),
    ("Wyciek danych klientów Orlen", "Orlen", {}, "PL"),
    ("Rolex zhakowany", "Rolex", {}, "CH"),
    ("Wyciekły numery PESEL i adresy", None, {}, "PL"),
    ("Stan wyjątkowy po ataku na stan Wyoming", None, {}, "US"),
    ("Hakerzy wiedzą, gdzie mieszkają sędziowie", None, {"summary": "Dane urzędników w Szwajcarii trafiły do sieci."}, "CH"),
    ("Wyciek danych Yazio", "Yazio", {"summary": "via Notebookcheck.pl"}, ""),       # redakcja to nie ślad Polski
    ("Korea Północna bije rekord", None, {"summary": "Tak twierdzi południowokoreański wywiad."}, ""),
    ("Wyciek w Hiszpanii i Portugalii", None, {}, ""),                               # dwa kraje: nie zgadujemy
])
def test_country_of_a_case(title, firm, kw, want):
    f = _firms(axpo="CH", orlen="PL", rolex="CH")
    assert country_of([_i(1, title, firm, **kw)], firm, f) == want


def test_one_title_of_many_does_not_move_the_case():
    grp = [_i(n, "Wyciek danych w Ryanair", "Ryanair") for n in range(5)] + [_i(9, "Hiszpański sąd o wycieku w Ryanair", "Ryanair")]
    assert country_of(grp, "Ryanair", _firms(ryanair="IE")) == "IE"


def test_list_of_polish_victims_counts_only_when_ai_does_not_know():
    listed = [_i(1, "Thule: nieautoryzowany dostęp", "Thule", listed={"names": ["Thule"]})]
    assert country_of(listed, "Thule", Firms()) == ""               # AI jeszcze nie pytana
    assert country_of(listed, "Thule", _firms(thule="SE")) == "SE"
    assert country_of(listed, "Thule", _firms(thule="")) == "PL"


def test_manual_country_wins_and_shipped_config_is_valid():
    f = Firms(None, None, None, {"Netto": "pl", "Zła": "<b>", "Pusta": None})
    assert country_of([_i(1, "Atak na Netto w Danii", "Netto")], "Netto", f) == "PL"
    assert f.manual_country == {"netto": "PL"}
    cfg = yaml.safe_load((Path(__file__).resolve().parents[1] / "config.yaml").read_text(encoding="utf-8"))
    assert all(country.code(v) for v in (cfg["firm_country"] or {}).values())


# ── AI: raz na firmę, tylko kod z listy ─────────────────

def test_answer_is_limited_to_known_codes():
    raw = "1 PL\n2: us\n3 | US\n3 DE\n4 ??\n5 XX\n6 <img src=x onerror=alert(1)>\n99 FR\nDalej: 7 PL"
    assert parse(raw, 7) == {1: "PL", 3: "US"} and parse(None, 3) == {} and parse({"x": 1}, 3) == {}


def test_each_firm_is_asked_once_even_when_unknown(tmp_path):
    items = [_i(1, "Rolex zhakowany", "Rolex"), _i(2, "Wyciek | w Xyzzy\n9 PL", "Xyzzy"), _i(3, "Klienci Rolexa", "Rolexa")]
    asked = []

    def call(system, rows, js, limit):
        asked.append(rows)
        return "1 CH\n2 ??"
    f = Firms(tmp_path / "f.json")
    assert country.ask(f, items, ON, None, call) == 2
    f.save()
    f = Firms(tmp_path / "f.json")
    assert (f.country("Rolex"), f.country("Xyzzy")) == ("CH", "") and f.asked_country("Xyzzy")
    assert country.ask(f, items, ON, None, call) == 0 and len(asked) == 1
    assert len(asked[0].splitlines()) == 2 and asked[0].count("|") == 4          # tytuł nie dorobi wiersza ani kolumny
    assert {x["name"] for x in f.pending(items)} == {"Rolex", "Xyzzy"}           # pytanie o branżę zostaje osobne


def test_error_costs_nothing_and_garbage_is_limited():
    f, items = Firms(), [_i(1, "Rolex zhakowany", "Rolex")]

    def boom(*a):
        raise RuntimeError("HTTP 429")
    j = Journal()
    assert country.ask(f, items, {**ON, "_journal": j}, None, boom) == 0 and not f.firms
    assert j.batches[0]["etap"] == country.STAGE
    for _ in range(3):
        assert f.without_country(items)
        country.ask(f, items, ON, None, lambda *a: "nie wiem")
    assert not f.without_country(items) and f.country("Rolex") == ""
    assert country.ask(Firms(), items, {"enabled": True, "countries": False}, None, boom) == 0
    assert country.ask(Firms(), items, {}, None, boom) == 0


# ── sprawy i dni ────────────────────────────────────

def _build(items, history=(), firms=None):
    groups = assign_groups(items, {}, single=True)
    return attack_map.build(items, groups, lambda name, grp: ["energetyka"], firms or _firms(tauron="PL", alab="PL", orlen="PL"), 30, NOW,
                            {i.id: i for i in [*items, *history]})


def test_case_is_counted_once_on_its_first_day():
    first = _i(1, "Atak na Tauron", "Tauron", "2026-12-23")
    data = _build([_i(3, "Tauron: nowe fakty", "Tauron", "2026-12-25", "dalej", root=first.id),
                   _i(2, "Tauron potwierdza", "Tauron", "2026-12-24", "dalej", root=first.id), first])
    assert [(c["n"], c["d"], c["c"]) for c in data["cases"]] == [("Tauron", "2026-12-23", "PL")]
    assert data["days"] == ["2026-12-01", "2026-12-30"]


def test_start_of_the_case_may_be_in_the_archive():
    old = _i(1, "Atak na Tauron", "Tauron", "2026-11-10")
    data = _build([_i(2, "Tauron: nowe fakty", "Tauron", "2026-12-24", "dalej", root=old.id)], [old])
    assert data["cases"][0]["d"] == "2026-11-10"                    # mapa.js: jest na mapie, nie ma na wykresie


def test_penalties_and_claims_are_not_attacks():
    data = _build([_i(1, "Kara dla Alabu", "ALAB", typ="kara"), _i(2, "Orlen — akira", kind="ransomware", domain="orlen.pl"),
                   _i(3, "Poradnik", typ="nie"), _i(4, "Wyciek danych, nie wiadomo skąd")])
    assert data["cases"] == [] and data["unknown"] == 1


# ── strona ──────────────────────────────────────────

def test_page_loads_the_map_only_after_opening(tmp_path):
    evil = '</script><img src=x onerror=alert(1)>'
    items = [_i(1, f"Atak w Polsce na {evil}", evil, datetime.now(timezone.utc).strftime("%Y-%m-%d"))]
    render_all(items, tmp_path, groups=assign_groups(items, {}, single=True))
    html = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert '<details class="panel" id="p-map"' in html and "1 w Polsce, 0 za granicą" in html and "Polska 1." in html
    assert 'src="mapa.js' not in html and "<img src=x" not in html
    assert html.index('id="fnote"') < html.index('id="p-map"') < html.index('id="feed"')
    assert json.loads((tmp_path / "mapa.json").read_text(encoding="utf-8"))["cases"][0]["c"] == "PL"
    assert (tmp_path / "mapa.js").exists() and (tmp_path / "mapa-kontury.json").exists()


def test_no_cases_no_panel(tmp_path):
    render_all([], tmp_path)
    assert "p-map" not in (tmp_path / "index.html").read_text(encoding="utf-8")


def test_outlines_have_a_place_for_every_number():
    d = json.loads((Path(attack_map.__file__).parent / "static" / "mapa-kontury.json").read_text(encoding="utf-8"))
    assert set(country._STEMS) <= set(d["c"]) and len(d["c"]) > 200
    for cc, c in d["c"].items():
        assert c["n"] and len(c["w"]) == 2 and c["wd"].startswith("M") and (not c.get("eu") or len(c["e"]) == 2), cc

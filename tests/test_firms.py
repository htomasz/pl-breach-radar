"""Branże firm od AI, ujednolicanie nazw, znacznik typu ataku."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

from radar import ai
from radar.firms import UNKNOWN, Firms, parse_sectors, split_firms
from radar.group import assign_groups, canon_keys, firm_key
from radar.models import Item
from radar.render import render_all
from radar.sector import assign_sectors, sector_names

NOW = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)
NAMES = sector_names()
ON = {"enabled": True}


def _i(title, firm=None, days=0, attack="wyciek", kind="news", cat="incydent", **extra):
    it = Item("s", "S", title, f"https://x.pl/{abs(hash(title))}", (NOW - timedelta(days=days)).isoformat(), kind=kind)
    it.extra.update(extra)
    if kind == "news":
        it.extra["ai"] = {"v": ai.VERSION, "cat": cat, "firm": firm, "date": None, "attack": attack}
    return it


def _call(answers):
    def call(system, rows, js, max_tokens):
        call.rows.append(rows)
        return {"wyniki": [{"id": r["id"], "branza": answers.get(r["firma"], UNKNOWN)} for r in rows]}
    call.rows = []
    return call


# ── nazwy ──────────────────────────────────────────

def test_same_firm_in_different_forms_is_one_key():
    keys = {firm_key(n) for n in ("IKEA", "Ikei", "Ikeą", "Nestlé", "Nestle", "Grupa Orlen", "ORLEN", "Orlenu")}
    assert set(canon_keys(keys).values()) == {("ikea",), ("nestle",), ("orlen",)}
    assert canon_keys({firm_key("Bank"), firm_key("Bank Pekao")})[firm_key("Bank Pekao")] != firm_key("Bank")


def test_group_label_is_nominative_and_shared():
    items = [_i("Wyciek z Ikei", "Ikei"), _i("Ikei wykradziono dane", "Ikei", 1), _i("IKEA potwierdza", "IKEA", 1),
             _i("Klienci Ikei, uwaga", None, 1),       # bez firmy od AI, nazwa w odmianie w tytule
             _i("A", "Douglasa"), _i("B", "Douglasa", 1), _i("C", "Douglas", 1)]
    g = assign_groups(items, {})
    assert [g.get(i.id) for i in items] == ["IKEA"] * 4 + ["Douglas"] * 3


def test_split_firms():
    assert split_firms("Orlen, Tauron") == ["Orlen", "Tauron"]
    assert split_firms("KFC / Pizza Hut") == ["KFC", "Pizza Hut"]
    assert split_firms("Foo, Inc.") == ["Foo"] and split_firms(None) == []


# ── AI: raz na firmę ─────────────────────────────────

def test_each_firm_is_asked_once(tmp_path):
    p = tmp_path / "firms.json"
    items = [_i("Wyciek z Ikei", "Ikei"), _i("IKEA potwierdza", "IKEA"), _i("Atak na Xyzzy", "Xyzzy"),
             _i("Resort informuje", "resort")]
    call = _call({"IKEA": "handel"})
    f = Firms(p)
    assert f.classify(items, ON, NAMES, None, call) == 2
    f.save()
    assert [r["firma"] for r in call.rows[0]] == ["IKEA", "Xyzzy"]      # „resort” to nie firma
    f = Firms(p)
    assert f.lookup("Ikei") == ["handel"] and f.lookup("Xyzzy") is None
    assert f.classify(items, ON, NAMES, None, call) == 0 and len(call.rows) == 1    # „nie wiem” też zapamiętane
    items.append(_i("Atak na Nową", "Nowa Firma"))
    assert f.classify(items, ON, NAMES, None, call) == 1
    assert [r["firma"] for r in call.rows[1]] == ["Nowa Firma"]          # tylko nowa


def test_api_error_is_not_remembered_but_garbage_is_limited():
    items = [_i("Atak na Tauron", "Tauron")]
    f = Firms()

    def boom(*a):
        raise RuntimeError("HTTP 429")
    assert f.classify(items, ON, NAMES, None, boom) == 0 and f.firms == {}
    for _ in range(ai.MAX_TRIES):
        assert f.pending(items)
        f.classify(items, ON, NAMES, None, lambda *a: "nie json")
    assert not f.pending(items) and f.lookup("Tauron") is None


def test_answer_is_limited_to_closed_list():
    ids = [*NAMES, UNKNOWN]
    raw = json.dumps({"wyniki": [{"id": 1, "branza": "<img src=x onerror=alert(1)>"}, {"id": 2, "branza": "Handel"},
                                 {"id": 2, "branza": "zdrowie"}, {"id": 9, "branza": "it"}, {"id": True, "branza": "it"},
                                 "śmieć"]})
    assert parse_sectors(raw, 3, ids) == {2: "handel"}


def test_disabled_or_without_secrets(monkeypatch):
    monkeypatch.delenv("CF_ACCOUNT_ID", raising=False)
    monkeypatch.delenv("CF_AI_TOKEN", raising=False)
    items = [_i("Atak na Tauron", "Tauron")]
    assert Firms().classify(items, ON, NAMES, None) == 0
    assert Firms().classify(items, {"enabled": True, "sectors": False}, NAMES, None, _call({})) == 0


def test_broken_file_does_not_crash(tmp_path):
    for bad in ("{", "[]", '{"firms": [], "items": {"../x": "A"}}'):
        (tmp_path / "f.json").write_text(bad)
        assert Firms(tmp_path / "f.json").firms == {}


def test_one_time_fixes_are_consumed(tmp_path):
    it, other = _i("Sieć laboratoriów z karą"), _i("Wyciek w ALAB", "ALAB")
    p = tmp_path / "firms.json"
    p.write_text(json.dumps({"firms": {}, "items": {it.id: "ALAB", "0" * 16: "Orlen"}}))
    f = Firms(p)
    assert f.apply_fixes([it, other]) == 1 and it.extra["ai"]["firm"] == "ALAB"
    f.save()
    assert "items" not in json.loads(p.read_text())
    assert len(assign_groups([it, other], {})) == 2


# ── kolejność: config > AI > słowa kluczowe ───────────────

def test_sector_precedence():
    f = Firms(None, {"Comarch": ["it", "uslugi"], "Rolex": ""})
    f.firms = {"uodo": {"name": "UODO", "sector": "administracja"}, "comarch": {"sector": "handel"},
               "tauron": {"sector": "energetyka"}, "orlen": {"sector": "energetyka"}, "xyzzy": {"sector": ""},
               "dziwna": {"sector": "usunięta"}}
    uodo = _i("UODO ukarał szpital", "UODO")
    comarch, rolex = _i("Wyciek z Comarch", "Comarch"), _i("Rolex: atak na sklep", "Rolex")
    both, unknown = _i("Orlen i Comarch", "Orlen, Comarch"), _i("Xyzzy: atak na szpital", "Xyzzy")
    quiet, gone = _i("Spółka ostrzega klientów"), _i("Dziwna i szpital", "Dziwna")
    rw = _i("Tauron Sprzedaż — lockbit", kind="ransomware", sector="Hospitality")
    items = [uodo, comarch, rolex, both, unknown, quiet, gone, rw]
    s = assign_sectors(items, None, f, {quiet.id: "Tauron (14.12)"})
    assert s[uodo.id] == ["administracja"] and s[comarch.id] == ["it", "uslugi"] and rolex.id not in s
    assert s[both.id] == ["energetyka", "it", "uslugi"]
    assert s[unknown.id] == ["zdrowie"] and s[gone.id] == ["zdrowie"]      # nieznane → słowa kluczowe
    assert s[quiet.id] == ["energetyka"] and s[rw.id] == ["energetyka"]
    hotel = _i("Hotel X — lockbit", kind="ransomware", sector="Hospitality")
    assert assign_sectors([hotel])[hotel.id] == ["uslugi"]                 # hospitality ≠ hospital


# ── strona ─────────────────────────────────────────

def test_thread_header_shows_sector_and_attack_once(tmp_path):
    f = Firms()
    f.firms = {"tauron": {"name": "Tauron", "sector": "energetyka"}}
    items = [_i("Tauron: atak", "Tauron", attack="wlamanie"), _i("Tauron potwierdza", "Tauron", attack="wlamanie"),
             _i("Tauron: wyciek danych", "Tauron", attack="wyciek"), _i("Poradnik", cat="inne", attack="wyciek"),
             _i("Zły typ", attack='"><script>')]
    render_all(items, tmp_path, groups=assign_groups(items, {}), ctx={"firms": f})
    html = (tmp_path / "index.html").read_text()
    head, inner = html.split('<span class="gh">')[1].split('<div class="inner">')
    inner = inner.split("</details>")[0]
    assert ">włamanie</button>" in head and ">energetyka</button>" in head
    assert ">energetyka<" not in inner and ">włamanie<" not in inner and ">wyciek danych</button>" in inner
    assert inner.count('data-sector="energetyka"') == 3                    # filtr działa mimo braku znacznika
    assert 'id="p-atk"' in html and '"><script>' not in html
    by = {i["title"]: i for i in json.loads((tmp_path / "items.json").read_text())["items"]}
    assert by["Tauron: atak"]["attack"] == "wlamanie" and by["Poradnik"]["attack"] is None
    assert by["Zły typ"]["attack"] is None


def test_shipped_firms_file_uses_known_sectors():
    root = Path(__file__).resolve().parent.parent
    names = sector_names(yaml.safe_load((root / "config.yaml").read_text(encoding="utf-8")).get("sectors"))
    data = json.loads((root / "data" / "firms.json").read_text(encoding="utf-8"))
    assert data["firms"] and all(v.get("sector", "") in {*names, ""} for v in data["firms"].values())

"""Ręczna ocena może ustalić rodzaje danych (pole „dane”)."""
import json

from radar import ratings
from radar.leak import leaked
from radar.models import Item

ID = "28a0e5cdad06f212"


def news():
    return Item(id=ID, source="onet", source_name="Onet", title="Hakerzy zaatakowali sieć szpitali", url="https://example.com/a",
                published="2027-01-01T10:44:18+00:00", summary="Lekarze stracili dostęp do dokumentacji medycznej.", kind="news",
                extra={"ai": {"cat": "incydent", "data": ["zdrowie"]}, "lead": {"v": 1, "data": ["zdrowie"]}})


def test_empty_list_removes_kinds_from_ai_and_article():
    row = {"typ": "atak", "sprawy": [ID], "firma": "X"}
    i = news()
    ratings.apply([i], {ID: row})
    assert leaked(i) == ["zdrowie"]                 # bez pola „dane” zostaje ocena AI
    ratings.apply([i], {ID: {**row, "dane": []}})
    assert leaked(i) == [] and i.extra["ai"]["attack"] == "wlamanie"
    assert ratings.apply([i], {ID: {**row, "dane": []}}) == []


def test_list_from_article_is_shown_though_the_title_is_silent():
    i = news()
    ratings.apply([i], {ID: {"typ": "wyciek", "sprawy": [ID], "firma": "X", "dane": ["zakupy", "adres"]}})
    assert leaked(i) == ["adres", "zakupy"]


def test_unknown_kind_is_rejected(tmp_path):
    p = tmp_path / "r.json"
    for dane, ok in (([], True), (["pesel"], True), (["cokolwiek"], False), ("pesel", False), ([["pesel"]], False)):
        p.write_text(json.dumps({ID: {"typ": "atak", "sprawy": [ID], "dane": dane}}), encoding="utf-8")
        assert bool(ratings.load(p)) is ok, dane

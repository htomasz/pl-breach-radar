"""Samodzielność radaru: rzadki zwrot, powrót do wcześniejszych wpisów, drugi model i napis „niepewne”."""
import json
from datetime import timedelta

import pytest
from test_cases import KNOWN, _i

from radar import ai, form
from radar.budget import Budget
from radar.cases import Cases
from radar.companies import Companies
from radar.journal import Journal
from radar.models import parse_iso
from radar.pages import group_line, item_line
from radar.render import UNSURE, _stage_badge, stage

HOSPITAL = _i("Wyciekły dane pacjentów Szpitala Medorka. Wykradziono zapisy rozmów", 1, typ="wyciek", firm="Szpital Medorka")
CFG = {"enabled": True, "_form": form, "model": "@cf/a/main", "second": "@cf/a/second"}


def _joined(title, days=0.0, known=(HOSPITAL,)):
    c = Cases([*KNOWN, *known]).same_traits(_i(title, days))
    return c and c.key


def test_rare_phrase_joins_only_its_own_case():
    assert _joined("Wyciek danych pacjentów: wykradli zapisy rozmów. Co zrobić") == HOSPITAL.id
    for title in ("Wyciek danych pacjentów. Wydano pilny komunikat", "Wykradziono dane osobowe pacjentów",
                  "Kolejny wyciek danych: wykradli zapisy rozmów", "Wyciek w Zapachowo: wykradli zapisy rozmów",
                  "Bank: wykradli zapisy rozmów klientów", "Nagrania i rozmowy: wyciek danych"):
        assert _joined(title) is None, title
    assert _joined("Wyciek danych: wykradli zapisy rozmów", days=-5) is None
    other = _i("Atak na Voxify: w sieci zapisy rozmów", 1, typ="atak", firm="Voxify")
    assert _joined("Wyciek danych: wykradli zapisy rozmów", known=(HOSPITAL, other)) is None


def test_hacked_platform_is_not_a_rare_phrase():
    """„Zhakowano platformę…” mówi tylko, że był atak: szkoły językowe i serwis randkowy to dwie sprawy."""
    schools = _i("Zhakowano platformę dla szkół językowych. Ryzyko wycieku danych dzieci", 1, typ="wyciek")
    for title in ("Zhakowano platformę dla dorosłych. Mogły wyciec wrażliwe dane użytkowników", "Zaatakowano platformę dla dorosłych"):
        assert _joined(title, 1.1, known=(schools,)) is None, title
    attacked = _i("Zaatakowano platformę dla szkół językowych", 1, typ="atak")
    assert _joined("Zaatakowano platformę dla dorosłych", 1.1, known=(attacked,)) is None
    assert _joined("Wyciek danych uczniów szkół językowych", 1.1, known=(schools,)) == schools.id


def _early(by="ai", **extra):
    it = _i("Wyciek danych pacjentów: wykradli zapisy rozmów", 2, typ="wyciek")
    it.extra["ai"].update(by=by, **extra)
    return it


def test_earlier_nameless_item_joins_when_the_name_comes_later():
    it = _early(people=500)
    assert ai.rejoin([it, HOSPITAL], []) == [it]
    got = it.extra["ai"]
    assert (got["typ"], got["cases"], got["prob"], got["people"]) == ("dalej", [HOSPITAL.id], True, 500)
    assert ai.rejoin([it, HOSPITAL], []) == []


def test_rejoin_leaves_manual_ratings_named_and_old_items():
    named = _i("Wyciek w Voxify: wykradli zapisy rozmów", 2, typ="wyciek", firm="Voxify")
    old = _i("Atak na Tauron", -9, typ="atak", firm="Tauron")
    long_ago = _early()
    long_ago.published = long_ago.first_seen = (parse_iso(HOSPITAL.published) - timedelta(days=9)).isoformat()
    for items in ([_early(by="reczna"), HOSPITAL], [named, HOSPITAL], [long_ago, HOSPITAL, old]):
        before = json.dumps([i.extra for i in items])
        assert ai.rejoin(items, []) == [] and json.dumps([i.extra for i in items]) == before
    assert ai.rejoin([], []) == []


def test_old_article_delivered_late_joins_the_case_it_belongs_to():
    root = _i("Wyciek danych klientów Voxify", 19, typ="wyciek", firm="Voxify")
    later = _i("Voxify: co z danymi klientów", 14, typ="dalej", firm="Voxify", root=root)
    late = _i("Wyciekły dane pół miliona klientów Voxify", 18, typ="wyciek", firm="Voxify")
    today = _i("Atak na Tauron", 0, typ="atak", firm="Tauron")
    late.first_seen = today.published
    assert ai.rejoin([late, today, later, root], []) == [late] and late.extra["ai"]["cases"] == [root.id]


@pytest.mark.parametrize("title, joins", [
    ("Voxify potwierdza wyciek danych. Hakerzy grożą publikacją kolejnych", True),
    ("Voxify: hakerzy publikują kolejny wyciek danych", False), ("Kolejny wyciek danych z Voxify", False)])
def test_threat_to_publish_more_is_the_same_case(title, joins):
    root = _i("Voxify: wyciek danych płacowych", 11, typ="wyciek", firm="Voxify")
    assert bool(ai.rejoin([_i(title, 1, typ="wyciek", firm="Voxify"), root], [])) is joins


def _run(monkeypatch, tmp_path, second, cfg=None):
    asked = []

    def cloudflare(c, session):
        def ask(system, text, js, n):
            asked.append(c["model"])
            if c["model"] == CFG["model"]:
                return "W1 | NIE\nW2 | NIE"
            if isinstance(second, Exception):
                raise second
            return second
        return ask
    monkeypatch.setattr(ai, "cloudflare", cloudflare)
    items = [_i("Gigantyczna baza Polaków krąży po forum"), _i("Pięć porad na bezpieczne święta")]
    ai.classify_items(items, {**CFG, "_budget": Budget(tmp_path / "u.json", {}), "_journal": Journal(tmp_path / "l.json"), **(cfg or {})}, None)
    return [i.extra["ai"] for i in items], asked


def test_second_model_rescues_only_what_it_sees_as_an_event(monkeypatch, tmp_path):
    (a, b), asked = _run(monkeypatch, tmp_path, "W1 | ZDARZENIE | - | - | - | -\nW2 | NIE")
    assert a["typ"] in ("wyciek", "atak") and a["unsure"] is True
    assert b["typ"] == "nie" and "unsure" not in b and asked == [CFG["model"], CFG["second"]]


@pytest.mark.parametrize("second", [RuntimeError("padło"), ai.LimitReached("limit"), "bzdury", ""])
def test_second_model_failure_keeps_the_first_answer(monkeypatch, tmp_path, second):
    got, _ = _run(monkeypatch, tmp_path, second)
    assert [a["typ"] for a in got] == ["nie", "nie"] and not any("unsure" in a for a in got)


@pytest.mark.parametrize("off", ["", CFG["model"]])
def test_second_model_can_be_off(monkeypatch, tmp_path, off):
    _, asked = _run(monkeypatch, tmp_path, "W1 | ZDARZENIE | - | - | - | -", {"second": off})
    assert asked == [CFG["model"]]


def test_unsure_badge_only_when_nobody_is_sure():
    a, b = _i("Wielka baza na forum", typ="wyciek"), _i("Wielka baza na forum, nowe fakty", typ="wyciek")
    day = a.published[:10]
    a.extra["ai"]["unsure"] = True
    assert stage([a], day)[1] == UNSURE and stage([a, b], day)[1] != UNSURE
    assert "title=" in _stage_badge(UNSURE) and "title=" not in _stage_badge("kara")


def test_page_says_when_nobody_named_the_victim():
    a, b = _i("Wyciek danych w dużej firmie", typ="wyciek"), _i("Wyciek w Medorka", typ="wyciek", firm="Medorka")
    for i in (a, b):
        i.extra["ai"]["attack"] = "wyciek"
    co = Companies().build([a, b])
    assert "nazwa firmy, jakie dane i ilu osób: nie podano" in item_line(a, co, False)
    assert "nazwa firmy" in group_line([a], co, "wyciek")
    assert "nazwa firmy" not in item_line(b, co, False) + group_line([a, b], co, "wyciek") + group_line([b], co, "wyciek")


@pytest.mark.parametrize("title,shown", [
    ("Gigantyczny wyciek danych Polaków. Wiadomo, co wpadło w ręce przestępców", True),
    ("Wyciek danych z firmy kurierskiej. Przestępcy mogli zdobyć adresy", True),
    ("Repozytorium Forgejo na Codeberg mogło zostać zagrożone", False), ("Wyciek po ataku na bank w Hiszpanii", False),
    ("Co wyciekło z belgijskiego fiskusa?", False), ("Numery ksiąg wieczystych w rejestrze cen nieruchomości", False),
])
def test_no_missing_name_note_when_the_title_points_to_the_victim(title, shown):
    it = _i(title, typ="wyciek")
    it.extra["ai"]["attack"] = "wyciek"
    assert ("nazwa firmy" in item_line(it, Companies().build([it]), False)) is shown

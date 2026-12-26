"""Wpisy bez nazwy, które opisują tę samą ofiarę: parafie, urząd jedynego miasta, szpital w mniejszym mieście."""
import pytest
from test_cases import KNOWN, _ask, _i, _report

from radar import ai, people, ratings
from radar.cases import Cases
from radar.group import assign_groups
from radar.traits import offices

CHURCH = _i("Wigilijny atak hakerski na polskie parafie. Sprawca żąda okupu", 1, typ="atak", firm="Strony parafialne")
CITY = _i("Incydent w Urzędzie Miasta Krakowa", 1, typ="atak", firm="Urząd Miasta Krakowa")
HOSPITAL = _i("Wyciekły dane pacjentów Szpitala Medorka w Siedlcach", 1, typ="wyciek", firm="Szpital Medorka")
BIG = _i("Wyciekły dane ze Szpitala Zefir w Warszawie", 1, typ="wyciek", firm="Szpital Zefir")
CASES = [*KNOWN, CHURCH, CITY, HOSPITAL, BIG]


@pytest.mark.parametrize("title,root", [
    ("Wyciek danych księży i wiernych. Hakerzy żądają okupu w bitcoinach", CHURCH),
    ("Atak hakerów na polskie parafie. Twierdzą, że przejęli dane wiernych", CHURCH),
    ("Kraków i cyberatak. Wprowadzono ograniczony dostęp do części miejskich systemów", CITY),
    ("Niepokojący komunikat z Krakowa. Urząd sprawdza, czy wyciekły dane osobowe", CITY),
    ("Wyciek danych osób dzwoniących do szpitala w Siedlcach. Placówka wydała komunikat", HOSPITAL),
    ("W Wigilię zaatakowali strony polskich parafii. Hakerzy mają konkretne żądanie", CHURCH),      # święto to nie nazwa
    ("Kolejny atak na parafie", None),
    ("Parafia w Gdyni padła ofiarą cyberataku", None),                      # inne miejsce
    ("Medora: wyciek danych księży", None),                                 # obca nazwa
    ("Wyciek danych pacjentów szpitala w Warszawie", None),                 # w dużym mieście szpitali jest wiele
    ("Wyciek danych pacjentów szpitala w Radomiu", None),
    ("Cyberatak na szpital", None),
    ("Cyberatak w Krakowie. Urząd skarbowy bez systemów", None),
    ("Cyberatak w Krakowie. Szpital odwołuje operacje", None),
    ("Cyberatak w Siedlcach. Nie działa sklep", None),
])
def test_description_of_the_victim_joins_only_its_case(title, root):
    c = Cases(CASES).same_traits(_i(title))
    assert (c and c.key) == (root and root.id)
    assert Cases(CASES).same_traits(_i(title, -5)) is None                  # po kilku dniach już nie


def test_two_matching_cases_leave_the_item_alone():
    other = _i("Cyberatak na parafie w całym kraju", 1, typ="atak", firm="Zefiria")
    it = _i("Wyciek danych księży i wiernych")
    assert Cases([*CASES, other]).same_traits(it) is None
    nameless = _i("Wyciek danych wiernych", 0.5, typ="wyciek")              # osobny wpis bez nazwy nie przeszkadza
    assert Cases([*CASES, nameless]).same_traits(it).key == CHURCH.id


def test_plain_office_counts_only_with_a_single_city():
    assert offices("Komunikat z Krakowa. Urząd sprawdza wyciek") == {"Kraków"}
    for t in ("Kraków i Gdynia. Urząd sprawdza wyciek", "Kraków: Urząd Ochrony Danych Osobowych bada wyciek",
              "Atak w Krakowie. Urząd pracy nie działa", "Atak na Finlandię. Urząd ostrzega", "Miejski klub z Krakowa zhakowany"):
        assert not offices(t), t


def test_right_answer_from_ai_is_not_rejected_and_wrong_one_is():
    it = _i("Niepokojące wieści z Krakowa po cyberataku")
    a = _ask(it, "DALEJ | {Urząd Miasta Krakowa}", CASES)
    assert a["cases"] == [CITY.id] and a["prob"] and a["firm"] is None
    for title, case in (("Wyciek danych księży i wiernych", "Urząd Miasta Krakowa"), ("Cyberatak na bank", "Strony parafialne")):
        it = _i(title)
        assert _ask(it, f"DALEJ | {{{case}}}", CASES)["cases"] == [it.id], title


def test_earlier_items_join_together_with_what_they_collected():
    first = _i("Wyciek danych księży i wiernych", 0.5, typ="wyciek")
    second = _i("Hakerzy piszą do wiernych", 0.3, typ="dalej", root=first, prob=True)
    second.extra["ai"]["by"] = first.extra["ai"]["by"] = "ai"
    assert ai.rejoin([second, first, CHURCH], []) == [first, second]
    assert all(i.extra["ai"]["cases"] == [CHURCH.id] and i.extra["ai"]["prob"] for i in (first, second))


def test_report_about_parishes_joins_news_without_a_name():
    r = _report("Strony parafialne: włamanie na 27 witryn", 1, domain="")
    news, other = _i("Atak hakerski na polskie parafie", 0.5, typ="atak"), _i("Atak na sklep", 0.5, typ="atak")
    g = assign_groups([r, news, other], {}, single=True)
    assert g[r.id] == g[news.id] == "Strony parafialne" and other.id not in g


def test_manual_rating_keeps_the_number_of_people():
    it = _i("Wyciek danych z systemu celnego", typ="wyciek")
    it.extra["ai"].update(people=860_000, unsure=True)
    rows = {it.id: {"typ": "wyciek", "sprawy": [it.id], "firma": "Koreańska służba celna"}}
    assert ratings.apply([it], rows) == [it] and ratings.apply([it], rows) == []
    assert people.of_item(it) == 860_000 and "unsure" not in it.extra["ai"]
    ratings.apply([it], {it.id: {"typ": "nie"}})
    assert "people" not in it.extra["ai"]


def test_travellers_and_residents_are_people():
    assert people.in_text("Wyciek danych 860 tys. podróżnych") == 860_000
    assert people.in_text("Dane 48 tys. mieszkańców w sieci") == 48_000
    assert people.in_text("Skradziono 860 tys. dokumentów") is None

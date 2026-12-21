"""Grupowanie: zwykłe słowa pisane raz wielką literą nie tworzą grup-śmietników."""
from radar.group import assign_groups
from radar.models import Item

KW = {"_keywords": ["wyciek", "wyciekł", "cyberatak", "atak", "incydent", "haker"]}


def _n(title, src="s", summary=""):
    return Item(src, src.upper(), title, f"https://x.pl/{abs(hash(title + src))}",
                "2026-12-17T10:00:00+00:00", summary=summary)


def test_common_word_capitalized_once_is_not_a_group():
    # „Dane” w środku zdania (brak kropki w tytule Sekuraka) nie może zabrać wpisów Comarchu
    items = [_n("Duży wyciek z faktura.pl Dane z kilkunastu lat"), _n("Wyciek z Faktura.pl. Pobrano dokumenty"),
             _n("Incydent w Comarch BI Point. Zagrożone dane klientów"),
             _n("Comarch informuje o incydencie"),
             _n("Rolex zhakowany. Wyciekły dane klientów"), _n("Wyciek danych klientów Rolex"),
             _n("Atak na Crédit Agricole. Wyciekły dane"), _n("Wyciekły dane z Crédit Agricole"),
             _n("Kolejne cyberataki. Wyciekły dane z serwisów")]
    g = assign_groups(items, KW)
    names = [g.get(i.id) for i in items]
    assert "Dane" not in names and "dane" not in names
    assert names[:2] == ["Faktura.pl"] * 2
    assert names[2:4] == ["Comarch"] * 2
    assert names[4:6] == ["Rolex"] * 2
    assert names[6:8] == ["Crédit Agricole"] * 2
    assert names[8] is None


def test_lowercase_word_does_not_join_group():
    # „fałszywe faktury” to nie Faktura.pl; JYSK zostaje JYSK-iem
    items = [_n("Wyciek z Faktura.pl"), _n("Poważny wyciek danych z Faktura.pl"),
             _n("Wyciek danych JYSK. Uwaga na fałszywe faktury"), _n("JYSK informuje o wycieku")]
    g = assign_groups(items, KW)
    assert [g.get(i.id) for i in items] == ["Faktura.pl", "Faktura.pl", "JYSK", "JYSK"]


def test_domain_main_label_and_hyphen_stopwords():
    items = [_n("Wyciekły dane z systemu dane.biznes.gov.pl"), _n("Cyberatak na biznes.gov.pl"),
             _n("Wyciek danych z Biznes.gov.pl?"),
             _n("Wyciek u ubezpieczyciela. Wykradziono PESEL-e"), _n("Wyciek: wykradziono PESEL-e klientów"),
             _n("Skala cyberataków budzi niepokój", summary="via Strefa Biznesu")]
    g = assign_groups(items, KW)
    names = [g.get(i.id) for i in items]
    assert names[:3] == ["biznes.gov.pl"] * 3
    assert names[3:] == [None, None, None]


def test_labels_nominative_acronym_and_two_words():
    items = [_n("Masz Thermomixa? Producent potwierdził wyciek"), _n("Hakerzy okradli producenta Thermomixa"),
             _n("OMEGA informuje o wycieku"), _n("OMEGA: wyciek danych klientów"),
             _n("Cyberatak na giganta. Trend Micro potwierdza wyciek"), _n("Włamanie do Trend Micro"),
             _n("Wyciek z POLREGIO. Możesz sprawdzić"), _n("Dane z POLREGIO. Możesz już sprawdzić")]
    g = assign_groups(items, KW)
    assert [g.get(i.id) for i in items] == ["Thermomix"] * 2 + ["Omega"] * 2 + ["Trend Micro"] * 2 + ["Polregio"] * 2

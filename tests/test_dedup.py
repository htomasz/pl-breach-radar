"""Ten sam artykuł z serwisu i z Google News to jeden wpis na stronie; w danych zostają oba."""
import json
from datetime import datetime, timedelta, timezone

import pytest

import radar.__main__ as M
from radar.dedup import fresh, unique
from radar.models import Item

NOW = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(hours=5)


def _i(title, outlet="CyberDefence24", google=False, minutes=0, firm=None, seen=0, summary="Opis artykułu."):
    n = abs(hash((title, outlet, google, minutes, seen)))
    it = Item("googlenews" if google else outlet.lower(), "Google News" if google else outlet, title,
              f"https://news.google.com/rss/articles/{n}" if google else f"https://x.pl/{n}",
              (NOW + timedelta(minutes=minutes)).isoformat(), summary=f"via {outlet}" if google else summary,
              first_seen=(NOW + timedelta(minutes=seen)).isoformat())
    if firm:
        it.extra["ai"] = {"v": 4, "cat": "incydent", "firm": firm, "date": None, "attack": "wyciek", "data": []}
    return it


def test_direct_version_wins_and_keeps_earliest_first_seen():
    g = _i("IKEA potwierdza wyciek danych polskich klientów", google=True, seen=0)
    d = _i("IKEA potwierdza wyciek danych polskich klientów", seen=60)
    before = d.first_seen
    out = unique([g, d])
    assert [i.id for i in out] == [d.id] and out[0].first_seen == g.first_seen
    assert d.first_seen == before            # wpis w stanie bez zmian


def test_outlet_written_with_domain_is_the_same_outlet():
    t = "IKEA potwierdza wyciek danych. Chodzi o polskich klientów"
    assert len(unique([_i(t, "Telepolis"), _i(t, "Telepolis.pl", google=True)])) == 1


@pytest.mark.parametrize("a, b, firm", [
    ("Wyciek danych klientów z sieci IKEA", "Wyciek danych klientów sieci IKEA", "IKEA"),
    ("OMEGA informuje o wyciek danych klientów", "OMEGA informuje o wycieku danych klientów", None),
    ("Duży wyciek danych finansowych z faktura.pl Dane z lat", "Ogromny wyciek danych finansowych z faktura.pl Dane z lat",
     "faktura.pl"),
    ("Hakerzy wiedzą, gdzie mieszkają sędziowie", "Hakerzy wiedzą, gdzie mieszkają sędziowie w Szwajcarii", None),
])
def test_corrected_title_published_at_the_same_time(a, b, firm):
    assert len(unique([_i(a, google=True, firm=firm), _i(b, google=True, firm=firm)])) == 1
    # poprawiony tytuł z inną godziną publikacji to może być kolejny artykuł
    assert len(unique([_i(a, firm=firm), _i(b, minutes=90, firm=firm)])) == 2


@pytest.mark.parametrize("a, b", [
    (_i("PKO informuje o możliwym wycieku danych klientów"), _i("PKP informuje o możliwym wycieku danych klientów")),
    (_i("PKO informuje o możliwym wycieku danych klientów", firm="PKO"),
     _i("PKP informuje o możliwym wycieku danych klientów", firm="PKP")),
    (_i("Cyberatak na Orlen. Wyciekły dane klientów stacji", firm="Orlen"),
     _i("Cyberatak na Orlen i Tauron. Wyciekły dane klientów stacji", firm="Orlen, Tauron")),
    (_i("Orlen potwierdza wyciek danych klientów stacji", firm="Orlen"),
     _i("Orlen nie potwierdza wycieku danych klientów stacji", firm="Orlen")),
    (_i("Wyciek danych 5 tys. klientów sklepu Pepper", firm="Pepper"),
     _i("Wyciek danych 50 tys. klientów sklepu Pepper", firm="Pepper")),
    (_i("Wyciek danych z polskiego banku i kolejna kara"), _i("Wyciek danych z polskiego szpitala i kolejna kara")),
    (_i("Wyciek danych"), _i("Wyciek danych", minutes=60)),                             # krótki, ogólny tytuł
    (_i("IKEA potwierdza wyciek danych klientów", "Telepolis"), _i("IKEA potwierdza wyciek danych klientów", "TVN24")),
    (_i("Cyberatak na szpital w Łodzi trwa"), _i("Cyberatak na szpital w Łodzi trwa", minutes=60 * 24 * 4)),
])
def test_different_stories_stay_separate(a, b):
    assert len(unique([a, b])) == 2


BRAND = "Cyberatak na znaną markę. Wyciekły dane klientów"


@pytest.mark.parametrize("title, kw, left", [
    ("Znana marka odzieżowa informuje o cyberataku. Ujawniono dane klientów", {}, 1),
    ("Znana marka odzieżowa informuje o cyberataku. Ujawniono dane klientów", {"minutes": 5}, 2),
    ("Znana marka odzieżowa informuje o cyberataku. Ujawniono dane klientów", {"outlet": "TVN24"}, 2),
    ("Znana marka odzieżowa informuje o cyberataku. Ujawniono dane klientów", {"google": False}, 2),
    ("Znana marka odzieżowa informuje o cyberataku. Ujawniono dane klientów", {"firm": "Desigual"}, 2),
    ("Kolejna znana marka informuje o cyberataku. Ujawniono dane klientów", {}, 2),
    ("Znana marka Medora informuje o cyberataku. Ujawniono dane klientów", {}, 2),
    ("Znana marka informuje o cyberataku. Ujawniono dane 5 tys. klientów", {}, 2),
    ("Cyberatak na szpital. Wyciekły dane pacjentów", {}, 2),
])
def test_google_news_gives_one_article_under_two_titles(title, kw, left):
    assert len(unique([_i(BRAND, google=True), _i(title, **{"google": True, **kw})])) == left


def test_only_google_link_may_name_another_outlet():
    # zwykły kanał z opisem „via Sekurak” nie może podszyć się pod Sekuraka i schować jego wpisu
    t = "Incydent bezpieczeństwa w Krajowej Izbie Rozliczeniowej"
    assert len(unique([_i(t, "Sekurak"), _i(t, "Obcy", summary="via Sekurak")])) == 2


def test_other_kinds_are_not_merged():
    a, b = _i("Firma Testowa Sp. z o.o. — lockbit"), _i("Firma Testowa Sp. z o.o. — lockbit", minutes=1)
    a.kind = b.kind = "ransomware"
    assert len(unique([a, b])) == 2


def test_no_second_notification_for_the_same_article():
    t = "IKEA potwierdza wyciek danych polskich klientów"
    old, new, other = _i(t, google=True), _i(t, seen=60), _i("Rolex zhakowany. Wyciekły dane klientów")
    assert fresh([new, other], [old, new, other]) == [other]
    assert fresh([old, new], [old, new]) == [new]          # oba w jednym przebiegu: jedno powiadomienie


def test_page_shows_one_but_data_keeps_both(tmp_path, monkeypatch):
    t = "IKEA potwierdza wyciek danych polskich klientów"
    feed = [_i(t, google=True), _i(t), _i("Telepolis: IKEA potwierdza wyciek danych klientów", "Telepolis")]
    sent = []
    monkeypatch.setattr(M, "fetch_source", lambda *a: [Item(**i.to_dict()) for i in feed])
    monkeypatch.setattr(M, "translate_items", lambda *a, **k: 0)
    monkeypatch.setattr(M, "notify", lambda items, s: sent.extend(items))
    (tmp_path / "items.json").write_text(json.dumps([_i("Rolex zhakowany. Wyciekły dane klientów").to_dict()]))
    M.run_once({"sources": [{"id": "s", "name": "S", "type": "rss", "url": "https://x"}], "keywords": []},
               tmp_path / "items.json", tmp_path / "out", True)
    assert len(json.loads((tmp_path / "items.json").read_text())) == 4
    page = json.loads((tmp_path / "out/items.json").read_text())
    assert page["count"] == 3 and feed[0].id not in {i["id"] for i in page["items"]}
    month = NOW.strftime("%Y-%m")
    assert {i.id for i in feed} <= {d["id"] for d in json.loads((tmp_path / f"out/archive/{month}.json").read_text())}
    assert {i.id for i in sent} == {feed[1].id, feed[2].id}


def test_single_article_seen_twice_keeps_its_row_and_feed(tmp_path, monkeypatch):
    t = "OLX informuje o wycieku danych. Obejmuje NIP-y"
    stored = [_i(t, google=True, firm="OLX"), _i(t, firm="OLX"), _i("Rolex zhakowany. Wyciekły dane klientów", firm="Rolex")]
    (tmp_path / "items.json").write_text(json.dumps([i.to_dict() for i in stored]))
    M.run_once({"sources": [], "keywords": []}, tmp_path / "items.json", tmp_path / "out", False)
    html = (tmp_path / "out/index.html").read_text()
    assert 'class="grp solo" data-name="OLX"' in html and '<span class="cnt">1 wpis</span>' in html
    assert html.count(f'data-id="{stored[1].id}"') == 1 and stored[0].id not in html
    assert (tmp_path / "out/feeds/group-olx.xml").read_text().count("<item>") == 1
    assert 'class="grp solo" data-name="Rolex"' in html           # znana firma ma nagłówek już od jednego wpisu
    assert "Tylko sprawy opisane w co najmniej dwóch artykułach\"><b>0</b>" in html

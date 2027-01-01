"""Lista incydentów czytana ze strony HTML (radar/listed.py). Nazwy i daty zmyślone."""
import hashlib
from datetime import datetime, timedelta, timezone

import pytest

import radar.__main__ as main
import radar.sources as sources
from radar import ai, listed
from radar.models import Item, normalize_url
from radar.render import _article, render_all

SRC = {"id": "lista", "name": "Lista", "type": "attacks_page", "url": "https://lista.example/ataki/"}
NOW = datetime.now(timezone.utc)


def day(ago: int) -> str:
    return (NOW - timedelta(days=ago)).astimezone(listed.WARSAW).strftime("%Y-%m-%d")


def row(name, ago=2, tag="Wyciek danych", data=("PESEL", "E-mail"), source="", extra="", label="Wyciekło:", anchor=None, when=None):
    d = when or day(ago)
    slug = anchor if anchor is not None else "x" + hashlib.sha1(name.encode()).hexdigest()[:8] + "-" + d
    li = "".join(f"<li class=hot>{x}</li>" for x in data)
    return (f'<article class="attack" id="{slug}"><time datetime="{d}">{d}</time><div><h3><a href="#{slug}">{name}</a></h3>'
            f'<p class="attack-meta"><span class="tag tag-leak">{tag}</span>{extra}<span>Handel</span></p><p>Opis autora.</p>'
            f'<div class="leaked"><span class="leaked-label">{label}</span><ul>{li}</ul></div>'
            f"<details><summary>Więcej</summary><ul><li>Rada autora</li></ul></details>"
            f'<p class="source"><a href="{source}">Źródło</a></p></div></article>')


def parse(*rows):
    return listed.parse(("<html><body>" + "".join(rows) + "</body></html>").encode(), dict(SRC))


def news(title, firm, ago=1.0, url=None, **a):
    i = Item("gazeta", "Gazeta", title, url or f"https://gazeta.example/{hashlib.sha1(title.encode()).hexdigest()[:8]}",
             (NOW - timedelta(days=ago)).isoformat())
    i.extra["ai"] = {"v": ai.VERSION, "typ": "wyciek", "cat": "incydent", "firm": firm, "date": None, "attack": "wyciek", "data": [],
                     "by": "ai", "cases": [i.id], **a}
    return i


def case_of(i):
    return i.extra["ai"]["cases"]


def test_only_facts_are_taken():
    (i,) = parse(row("Medora&nbsp;Sklep", data=("PESEL", "Nr dowodu / dokumentu", "Dane karty", "Hash hasła", "Adres IP")))
    assert i.title == "Medora Sklep: wyciek danych"
    assert i.summary == "Wyciekło: PESEL, numer dowodu lub paszportu, dane karty płatniczej, hash hasła, adres IP."
    assert i.url.startswith("https://lista.example/ataki/#x")
    listed.rate([i], [])
    a = i.extra["ai"]
    assert (a["firm"], a["typ"], a["attack"], a["data"]) == ("Medora Sklep", "wyciek", "wyciek", ["pesel", "dowod", "karta", "hash"])


def test_every_row_has_its_own_id():
    items = parse(row("Medora"), row("Lekarnia"))
    assert len({i.id for i in items}) == 2


def test_claims_old_rows_and_bad_rows_are_left_out():
    claim = row("Bramex", extra='<span class="tag tag-unverified">niepotwierdzone</span>')
    items = parse(claim, row("Stara", ago=40), row("Bez dnia", when="2026-12"), row("Zła kotwica", anchor='Zła kotwica!'),
                  row("Medora"), row("Lekarnia"), row("Zefiria"))
    assert [i.title.split(":")[0] for i in items] == ["Medora", "Lekarnia", "Zefiria"]


@pytest.mark.parametrize("html", ["", "<div class='attack'>Medora</div>", '<article class="attack" id="a"><h4>Medora</h4></article>'])
def test_changed_layout_is_an_error(html):
    with pytest.raises(ValueError, match="układ"):
        listed.parse(html.encode(), dict(SRC))


def test_hostile_text_stays_text():
    (i,) = parse(row("Medora &lt;img src=x onerror=alert(1)&gt;", source="javascript:alert(1)"))
    listed.rate([i], [])
    assert i.extra["ai"]["firm"] is None and "article" not in i.extra["listed"]
    assert "<img" not in _article(i, 1)


def test_same_attack_on_many_victims_is_one_row_and_joins_their_case():
    src = "https://x.com/ktos/status/1"
    rows = [row(n, tag="Ransomware", source=src) for n in
            ("Fundacja Zefir", "Parafia św. Jana w Testowie", "Parafia św. Anny w Próbnej", "Parafia w Wzorowie")]
    (i,) = parse(*rows)
    assert i.title == "Parafia św. Jana w Testowie i 3 innych: atak ransomware" and "Fundacja Zefir" in i.summary
    n = news("Atak na polskie parafie. Sprawca żąda okupu", None, ago=1.5)
    listed.rate([n, i], [])
    assert case_of(i) == [n.id] and i.extra["ai"]["prob"] and i.extra["ai"]["firm"] is None


def test_joins_by_source_article_even_under_another_name():
    url = "https://gazeta.example/wyciek"
    n = news("Cyberatak na firmę pożyczkową", "Prometeusz Test", url=url)
    assert n.id == hashlib.sha1(normalize_url(url).encode()).hexdigest()[:16]
    (i,) = parse(row("Szybkokasa", source=url + "?utm_source=lista"))
    listed.rate([n, i], [])
    assert case_of(i) == [n.id] and i.extra["ai"]["firm"] == "Prometeusz Test"


@pytest.mark.parametrize("name, firm", [
    ("Medora Family", "Medora"), ("Krajowa Izba Testowa (KIT, podpis.example)", "KIT"), ("KIT", "Krajowa Izba Testowa"),
    ("Medora / Lekarnia (dostawy Zefiria)", "Medora, Lekarnia"), ("Holding Portugal (Medora)", "Medora")])
def test_joins_by_name(name, firm):
    n = news("Wyciek danych klientów", firm)
    (i,) = parse(row(name))
    listed.rate([n, i], [])
    assert case_of(i) == [n.id] and i.extra["ai"]["typ"] == "dalej"


@pytest.mark.parametrize("name, firm, ago", [
    ("Medora", "Lekarnia", 1), ("Medora (dostawy Zefiria)", "Zefiria", 1), ("KFC", "KFC Japan", 1), ("Medora", "Medora", 25)])
def test_stays_alone(name, firm, ago):
    n = news("Wyciek danych klientów", firm, ago=ago)
    (i,) = parse(row(name))
    listed.rate([n, i], [])
    assert case_of(i) == [i.id]


def test_two_rows_of_one_firm_are_two_cases():
    first, second = news("Atak na Medorę", "Medora", ago=11), news("Kolejny atak na Medorę", "Medora", ago=5)
    new, old = parse(row("Medora", ago=6), row("Medora", ago=12))
    listed.rate([first, second, new, old], [])
    assert (case_of(old), case_of(new)) == ([first.id], [second.id])


def test_later_article_takes_the_row_in_and_nothing_moves_again():
    (i,) = parse(row("Medora", ago=6))
    assert listed.rate([i], []) == [i] and case_of(i) == [i.id]
    n = news("Wyciek danych z Medory", "Medora")
    assert listed.rate([i, n], []) == [i] and case_of(i) == [n.id]
    assert listed.rate([i, n], []) == []


def test_manual_rating_wins():
    (i,) = parse(row("Medora"))
    i.extra["ai"] = {"v": ai.VERSION, "typ": "nie", "cat": "inne", "by": "reczna"}
    assert listed.rate([i], []) == [] and i.extra["ai"]["typ"] == "nie"


def test_authors_correction_updates_data_but_not_the_case():
    (i,), (fixed,) = parse(row("Medora", data=("E-mail",))), parse(row("Medora", data=("E-mail", "PESEL")))
    listed.rate([i], [])
    listed.refresh({i.id: i}, [fixed])
    listed.rate([i], [])
    assert i.extra["ai"]["data"] == ["pesel", "email"] and case_of(i) == [i.id]


def found(i, days=0, hour=20):
    """Radar znalazł wpis `days` dni po dacie ze źródła, o `hour`:09 czasu polskiego."""
    at = (i.published_dt.astimezone(listed.WARSAW) + timedelta(days=days)).replace(hour=hour, minute=9)
    i.first_seen = at.astimezone(timezone.utc).isoformat()
    return at


def test_time_of_finding_when_only_the_day_is_known():
    (i,) = parse(row("Medora"))
    at = found(i)
    html = _article(i, 1)
    assert f'data-ts="{int(at.timestamp())}" title="Radar znalazł ten wpis {at:%d.%m} o 20:09.' in html and ">20:09</div>" in html
    assert f">{at:%d.%m} 20:09</div>" in _article(i, 1, show_date=True)
    assert html.count(f'data-ts="{int(at.timestamp())}"') == 2          # „ostatnia doba” liczy tak samo


def test_found_on_another_day_shows_that_day():
    (i,) = parse(row("Medora"))
    at = found(i, days=1, hour=8)
    html = _article(i, 1)
    assert f">{at:%d.%m} 08:09</div>" in html and f'data-ts="{int(i.published_dt.timestamp())}" data-fs' in html


def test_midnight_when_time_of_finding_is_unknown():
    (i,) = parse(row("Medora"))
    i.first_seen = i.published              # pierwsze pobranie listy
    assert 'title="Źródło podaje sam dzień, bez godziny">00:00</div>' in _article(i, 1)


def test_rows_follow_the_visible_hour(tmp_path):
    (i,) = parse(row("Medora"))
    found(i)
    n = news("Wyciek danych z Zefirii", "Zefiria")
    n.published = (i.published_dt + timedelta(hours=10)).isoformat()
    listed.rate([i], [])
    render_all([n, i], tmp_path, groups={i.id: "Medora", n.id: "Zefiria"})
    html = (tmp_path / "index.html").read_text()
    assert html.index('<details class="grp solo" data-name="Medora"') < html.index('<details class="grp solo" data-name="Zefiria"')
    assert ">20:09</span>" in html and ">10:00</span>" in html


def test_first_fetch_is_quiet_then_new_rows_are_news(tmp_path, monkeypatch):
    page = [row("Medora"), row("Lekarnia")]
    sent = []
    monkeypatch.setattr(sources, "_get", lambda *a, **k: "".join(page).encode())
    monkeypatch.setattr(main, "notify", lambda items, session: sent.append([i.title for i in items]))
    old = news("Wyciek danych z Zefirii", "Zefiria")
    store = main.Store(tmp_path / "data/items.json")
    store.add([old])
    store.save()
    cfg = {"sources": [dict(SRC)], "ai": {"enabled": True}, "_root": str(tmp_path)}

    def run():
        main.run_once(cfg, tmp_path / "data/items.json", tmp_path / "public", True)
        return {i.title: i for i in main.Store(tmp_path / "data/items.json").items.values()}
    got = run()
    assert sent == [[]] and got["Medora: wyciek danych"].first_seen == got["Medora: wyciek danych"].published
    page.append(row("Nowina", ago=0))
    got = run()
    assert sent[1] == ["Nowina: wyciek danych"] and got["Nowina: wyciek danych"].first_seen > got["Nowina: wyciek danych"].published
    page[:] = ["<p>nowy układ</p>"]
    assert len(run()) == 4                  # błąd źródła niczego nie kasuje

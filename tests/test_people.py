"""Część dla każdego: rodzaje danych, strony firm, poradnik, start, sitemap."""
import json
import re
from datetime import datetime, timedelta, timezone

import pytest

from radar import ai, guide, leak
from radar.companies import Companies
from radar.models import Item
from radar.page import base_url, redirect
from radar.render import render_all

NOW = datetime.now(timezone.utc).replace(microsecond=0)
EVIL = '"><script>alert(1)</script>'


def _i(title, firm=None, days=1.0, data=(), summary="", src="s", kind="news", cat="incydent", **extra):
    e = dict(extra)
    if kind == "news":
        e["ai"] = {"v": ai.VERSION, "cat": cat, "firm": firm, "date": None, "attack": "wyciek", "data": list(data)}
    return Item(src, src.upper(), title, f"https://x.pl/{src}/{abs(hash((title, days)))}",
                (NOW - timedelta(days=days)).isoformat(), summary, kind, e)


def _render(tmp_path, items, site="https://radar.example/r/", **ctx):
    render_all(items, tmp_path, site, {}, {"companies_path": tmp_path / "data" / "companies.json", **ctx})
    return lambda p: (tmp_path / p).read_text(encoding="utf-8")


# ── rodzaje danych ──

def test_model_cannot_invent_leaked_data():
    text = "wyciekły numery pesel i adresy e-mail klientów"
    assert leak.validate("pesel, email, haslo, zdrowie", text) == ["pesel", "email"]
    assert leak.validate(["PESEL", 7, None, "<b>"], text) == ["pesel"]
    assert leak.validate("adres", text) == []             # adres e-mail to nie adres zamieszkania
    assert leak.validate({"pesel": 1}, text) == leak.validate(None, text) == []


@pytest.mark.parametrize("kind,text", [
    ("pesel", "wykradziono PESEL-e"), ("dowod", "numery PESEL i dowodów osobistych"), ("zdrowie", "dane medyczne pacjentów"),
    ("karta", "numery kart płatniczych"), ("haslo", "wyciek haseł"), ("hash", "skróty haseł"),
    ("konto", "numerów rachunków bankowych"), ("adres", "adresy zamieszkania"), ("adres", "nazwiska, adresy, telefony"),
    ("telefon", "numery telefonów"), ("email", "adresy, telefony i maile"), ("nazwisko", "imiona i nazwiska"),
    ("urodzenie", "daty urodzenia"), ("zakupy", "historia zamówień")])
def test_evidence_handles_polish_forms(kind, text):
    assert leak.validate(kind, text) == [kind]


def test_ai_answer_keeps_data_only_for_incidents():
    items = [_i("Wyciek numerów PESEL z firmy"), _i("Jak zastrzec PESEL")]
    for i in items:
        i.extra.pop("ai", None)

    def call(q):
        return "\n".join(f"W{n} | {'WYCIEK' if 'Wyciek' in i.title else 'NIE'} | - | pesel, haslo" for n, i in enumerate(q.batch, 1))
    ai.classify_items(items, {"enabled": True}, None, call)
    assert [i.extra["ai"]["data"] for i in items] == [["pesel"], []]


def test_hibp_and_reported_need_no_ai_and_claims_get_no_tags():
    h = _i("Firma — 10 kont", src="hibp", summary="Domena: a.pl · Wyciek z: 2026-12-01 · Email addresses, Passwords, Genders")
    r = _i("Firma: włamanie", kind="reported", data_leaked=["hash hasła", "email", "PESEL"])
    c = _i("Firma — Grupa", kind="ransomware", summary="PESEL, hasła")
    assert leak.leaked(h) == ["haslo", "email"] and leak.leaked(r) == ["pesel", "hash", "email"] and leak.leaked(c) == []


# ── firmy ──

def test_companies_merge_forms_and_skip_non_victims():
    c = Companies().build([
        _i("a", "Tauron"), _i("b", "TAURON S.A.", 2), _i("c", "Tauronu", 3), _i("d", "UODO"), _i("e", "urząd skarbowy"),
        _i("f", "biznes.gov.pl"), _i("g", "Orlen", cat="poradnik"), _i("Pepper.pl: włamanie", kind="reported"),
        _i("h", "Zła Firma")], {"companies": {"exclude": ["Zła firma"]}})
    assert [(x.name, x.slug, len(x.items)) for x in c.list] == [
        ("biznes.gov.pl", "biznes-gov-pl", 1), ("Pepper.pl", "pepper-pl", 1), ("Tauron", "tauron", 3)]


def test_shared_article_does_not_assign_data_to_every_company():
    both = _i("Wyciek z Orlenu i Tauronu", "Orlen, Tauron", data=["pesel"])
    c = Companies().build([both, _i("Orlen: wyciekły e-maile", "Orlen", 2, data=["email"])])
    assert {x.name: list(x.data()) for x in c.list} == {"Orlen": ["email"], "Tauron": []}
    assert c.of_item(both) is None and c.of_group([both, both]) is None
    assert c.of_group(c.list[0].items).name == "Orlen"


def test_slug_is_stable_and_merged_company_redirects(tmp_path):
    p = tmp_path / "companies.json"
    c = Companies(p).build([_i("a", "Tauron Sprzedaż")]); c.save()
    assert c.list[0].slug == "tauron-sprzedaz"
    c = Companies(p).build([_i("a", "Tauron Sprzedaż"), _i("b", "Tauron")]); c.save()
    assert [x.slug for x in c.list] == ["tauron"] and c.redirects == {"tauron-sprzedaz": "tauron"}
    p.write_text(json.dumps({"tauron": "../../evil", "x": 1}))
    assert Companies(p).build([_i("b", "Tauron")]).list[0].slug == "tauron"
    p.write_text("{zepsuty")
    assert Companies(p).slugs == {}


def test_separate_cases_on_company_page(tmp_path):
    items = [_i("Nowa sprawa: e-maile", "ALAB", 2, data=["email"]), _i("Stara sprawa: PESEL", "ALAB", 200, data=["pesel"])]
    page = _render(tmp_path, items)("firma/alab.html")
    assert page.count('<section class="week">') == 2 and page.index("Nowa sprawa") < page.index("Stara sprawa")
    todo = page[page.index("Jesteś klientem"):page.index("Stara sprawa")]
    assert page.index("Nowa sprawa") < page.index("Jesteś klientem")
    assert guide.BY_KIND["email"][0] in todo and guide.BY_KIND["pesel"][0] not in todo     # porady z najnowszej sprawy


def test_criminals_claims_are_marked_and_not_indexed(tmp_path):
    read = _render(tmp_path, [_i("Firma X — Akira", kind="ransomware"), _i("Wyciek", "Tauron")])
    page = read("firma/firma-x.html")
    assert "Radar nie znalazł jej potwierdzenia" in page and 'content="noindex"' in page
    assert 'content="noindex"' not in read("firma/tauron.html")
    assert "firma/tauron.html" in read("sitemap.xml") and "firma-x" not in read("sitemap.xml")
    start = read("index.html").split('id="start"')[1].split("</section>")[0]
    assert "Tauron" in start and "Firma X" not in start
    assert [f.get("u") for f in json.loads(read("firmy.json"))] == [1, None]


# ── strony ──

def test_hostile_text_is_escaped_everywhere(tmp_path):
    items = [_i(f"Wyciek {EVIL}", f"Zła {EVIL}", data=["pesel", EVIL], src=f"s{EVIL}", summary=f"via X{EVIL}", domain=EVIL),
             _i(f"Ofiara {EVIL} — Grupa", kind="ransomware")]
    items[0].url = ""
    _render(tmp_path, items)
    pages = [p for p in tmp_path.rglob("*.html")]
    assert len(pages) >= 7
    for p in pages:
        html = p.read_text(encoding="utf-8")
        assert "<script>alert" not in html, p.name
        assert "default-src 'none'" in html, p.name
    for f in json.loads((tmp_path / "firmy.json").read_text()):
        assert re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", f["s"])


def test_every_leak_links_to_the_guide(tmp_path):
    read = _render(tmp_path, [_i("Wyciek PESEL", "Tauron", data=["pesel"]), _i("Coś innego", None)])
    html = read("index.html")
    assert 'href="co-zrobic.html#pesel"' in html and html.count('class="todo"') == 2
    assert 'href="firma/tauron.html"' in html and 'href="../co-zrobic.html#pesel"' in read("firma/tauron.html")


def test_guide_covers_every_kind_and_links_https_only():
    body = guide.body()
    assert set(guide.BY_KIND) == set(leak.KINDS)
    ids = re.findall(r' id="([^"]+)"', body)
    assert len(ids) == len(set(ids)) and set(leak.KINDS) <= set(ids)
    assert all(u.startswith(("https://", "#", "co-zrobic.html#")) for u in re.findall(r'href="([^"]+)"', body))


def test_internal_links_exist(tmp_path):
    _render(tmp_path, [_i("Wyciek PESEL", "Tauron", data=["pesel"]), _i("Firma X — Akira", kind="ransomware")])
    for p in tmp_path.rglob("*.html"):
        for u in re.findall(r'\s(?:href|src)="([^"#?]+)[^"]*"', p.read_text(encoding="utf-8")):
            if not re.match(r"[a-z]+:", u):
                # 404.html ma adresy od korzenia domeny, bo pokazuje się na każdej głębokości
                target = tmp_path / u.removeprefix("/r/") if u.startswith("/r/") else p.parent / u
                assert target.exists(), f"{p.name}: {u}"


def test_site_url_and_redirect_reject_bad_input(tmp_path):
    assert base_url("https://a.pl/x") == "https://a.pl/x/" and base_url('https://a"b') == base_url("") == ""
    with pytest.raises(ValueError):
        redirect(tmp_path / "a.html", "https://evil.example")
    _render(tmp_path, [_i("Wyciek", "Tauron")], site="")
    assert not (tmp_path / "sitemap.xml").exists()


def test_three_rules_are_on_company_and_guide(tmp_path):
    read = _render(tmp_path, [_i("Wyciek", "Tauron")])
    for p in ("firma/tauron.html", "co-zrobic.html"):
        assert all(title in read(p) for title, _ in guide.RULES), p
    assert 'href="../co-zrobic.html#krok-haslo"' in read("firma/tauron.html") and 'id="krok-haslo"' in read("co-zrobic.html")


def test_prescription_abuse_is_not_a_medical_leak():
    # prawdziwa ocena AI z 21.12.2026: wpis o wystawianiu recept na cudze dane dostał „zdrowie”
    assert leak.leaked(_i("Recepty na silne leki i cudze dane. Lekarz ukarany przez UODO", "UODO", data=["zdrowie"])) == []


def test_leaks_come_before_advice(tmp_path):
    read = _render(tmp_path, [_i(f"Wyciek PESEL {n}", "Tauron", 1 + n / 10, data=["pesel"]) for n in range(8)])
    home, firm = read("index.html"), read("firma/tauron.html")
    bar = home.split('class="tbar"')[1].split("</div>")[0]
    assert 'href="co-zrobic.html"' in bar and 'href="firmy.html"' in bar
    assert home.index('id="fq"') < home.index('class="cards"') < home.index('class="bar"')
    assert 'class="rules"' not in home and "Co z tym zrobić" not in home      # porady: tylko przycisk na pasku
    assert firm.index("Jakie dane mogły wyciec") < firm.index("Jesteś klientem") < firm.index('class="rules"')
    assert "Pokaż pozostałe wpisy (3)" in firm and "Wcześniejsze sprawy" not in firm


def test_password_hash_is_not_a_password():
    for text in ("wyciekły hasła w formie hashy", "adresy e-mail i skróty haseł", "zaszyfrowane hasła klientów", "hash hasła"):
        assert leak.validate("haslo", text) == ["hash"], text
        assert leak.validate("hash", text) == ["hash"], text
    assert leak.validate("haslo", "wyciekły hasła klientów") == ["haslo"]
    assert leak.validate("haslo", "hasła jawnym tekstem, część jako hash") == ["haslo", "hash"]
    assert leak.validate("hash", "wyciekły hasła klientów") == []
    assert leak.validate("haslo", "hasła z HashiCorp Vault") == ["haslo"]


def test_reported_facts_win_over_ai_in_the_whole_case(tmp_path):
    items = [_i("Pepper.pl: dostęp do bazy", 1, kind="reported", data_leaked=["email", "hash hasła", "ID użytkownika"]),
             _i("Pepper.pl: wyciekły hasła i telefony", "Pepper.pl", 2, data=["haslo", "telefon"]),
             _i("Pepper.pl: stary wyciek haseł", "Pepper.pl", 300, data=["haslo"])]
    items[0].published = items[1].published
    c = Companies().build(items).list[0]
    new, old = c.cases()
    assert c.data(new) == {"hash": 2, "email": 1} and c.data(old) == {"haslo": 1}      # inna sprawa bez zmian
    read = _render(tmp_path, items)
    rows = {r["title"]: r["data"] for r in json.loads(read("items.json"))["items"]}
    assert rows["Pepper.pl: wyciekły hasła i telefony"] == ["hash"]
    assert "co-zrobic.html#telefon" not in read("index.html")


def test_advice_says_who_wrote_it_and_where_to_get_help(tmp_path):
    read = _render(tmp_path, [_i("Wyciek PESEL", "Tauron", data=["pesel"]), _i("Firma X — Akira", kind="ransomware")])
    for p in ("co-zrobic.html", "firma/tauron.html", "firma/firma-x.html"):
        assert "nie porada prawna w Twojej sprawie" in read(p), p
        assert "Nie jestem prawnikiem" in read(p) and f"stan na {guide.CHECKED}" in read(p), p
    assert 'href="../co-zrobic.html#pomoc"' in read("firma/tauron.html")
    page = guide.body()
    for phone in ("422 535 460", "606 950 000", "22 333 73 25", "828 828 828", "116 123", "800 190 590"):
        assert phone in page, phone
    ids = set(re.findall(r' id="([^"]+)"', page))
    assert set(re.findall(r'href="(?:co-zrobic\.html)?#([^"]+)"', page)) <= ids
    assert len(guide.DESC) <= 158


def test_guide_says_what_pesel_protection_does_not_cover():
    body = guide.body()
    assert "może sprawdzić zastrzeżenie, zanim sprzeda OC samochodu, ale nie musi" in body
    assert 'href="#oc"' in body and 'id="oc"' in body


def test_company_tips_have_no_guide_only_links():
    # pierwsze zdanie porady trafia na strony firm, gdzie kotwice poradnika nie istnieją
    assert all("<" not in first for first, _ in guide.BY_KIND.values())


def test_guide_has_one_name_everywhere(tmp_path):
    read = _render(tmp_path, [_i("Wyciek PESEL", "Tauron", data=["pesel"])])
    assert guide.TITLE == "Co zrobić, jak żyć, gdy wyciekło?"
    assert f'<a href="co-zrobic.html">{guide.TITLE}</a>' in read("index.html") and f"<h1>{guide.TITLE}</h1>" in read("co-zrobic.html")
    for p in ("index.html", "404.html", "firma/tauron.html", "co-zrobic.html"):
        assert guide.TITLE in read(p) and "Co zrobić, gdy" not in read(p), p


def test_privacy_note_mentions_hosting_logs():
    # GitHub Pages zapisuje adresy IP, więc „niczego nie zapisuje” byłoby nieprawdą
    assert "GitHub zapisuje adresy IP" in guide.body()

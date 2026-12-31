"""Polska a zagranica, wpisy o kilku firmach, ciche źródła, tłumaczenie z różnych języków."""
import json
from datetime import datetime, timedelta, timezone

from radar.alerts import body_for, plan
from radar.firms import Firms
from radar.group import assign_groups, headline, members_of
from radar.meta import Status, quiet
from radar.models import Item
from radar.region import assign_regions, region_of
from radar.render import render_all
from radar.sector import sector_names
from radar.sources import parse_rss
from radar.translate import translate_items

NOW = datetime.now(timezone.utc).replace(microsecond=0)


def news(n, title, firm=None, hours=1, kind="news", **extra):
    ai = {"ai": {"v": 4, "cat": "incydent", "firm": firm, "attack": "wyciek", "data": []}} if kind == "news" else {}
    return Item("s", "S", title, f"https://x.example/{n}", (NOW - timedelta(hours=hours)).isoformat(), kind=kind,
                extra={**ai, **extra})


def firms(**regions):
    f = Firms()
    f.firms = {k: {"name": k, "region": v} for k, v in regions.items()}
    return f


def test_region_rules():
    f = firms(rolex="swiat", ikea="pl", nowa="")
    for title, firm, want in [
        ("Rolex zhakowany", "Rolex", "swiat"), ("Rolex zhakowany, wyciekły dane Polaków", "Rolex", "pl"),
        ("Wyciek w IKEA w Szwecji", "IKEA", "pl"), ("Wyciek danych w firmie Nowa", "Nowa", "pl"),
        ("Wyciek danych policjantów w Szwajcarii", None, "swiat"), ("Znana drogeria informuje o wycieku", None, "pl"),
        ("Stan wyjątkowy w Wyoming. Powodem seria cyberataków", None, "swiat"), ("Atak na urzędy w Luizjanie", None, "swiat"),
        ("Stan wyjątkowy w Kansas, wyciekły dane Polaków", None, "pl"),
        ("UODO ukarał lekarza za wyjazd do USA", None, "pl"), ("Rosyjscy hakerzy zaatakowali elektrownię", None, "pl"),
        ("Wyciek z firma.pl i serwisów w Niemczech", None, "pl"), ("Atak na Rolex i IKEA", "Rolex, IKEA", "pl")]:
        assert region_of(news(1, title, firm), f) == want, title
    assert region_of(news(3, "Firma w Niemczech — akira", kind="ransomware"), f) == "pl"


def test_thread_is_polish_when_any_item_is():
    items = [news(1, "Rolex zhakowany", "Rolex"), news(2, "Rolex: wśród ofiar Polacy", "Rolex"), news(3, "Redis zhakowany", "Redis")]
    r = assign_regions(items, assign_groups(items, {}), firms(rolex="swiat", redis="swiat"))
    assert [r[i.id] for i in items] == ["pl", "pl", "swiat"]


def test_ai_gives_region_once_and_config_wins():
    f = Firms(None, None, {"Rolex": "polska", "Zła": "cokolwiek"})
    items = [news(1, "a", "Rolex"), news(2, "b", "Redis"), news(3, "c", "Obca")]

    def call(system, rows, js, mt):
        ans = {"Rolex": "zagranica", "Redis": "zagranica", "Obca": "<script>"}
        return {"wyniki": [{"id": r["id"], "branza": "it", "zasieg": ans[r["firma"]]} for r in rows]}
    f.classify(items, {"enabled": True}, sector_names(), None, call)
    assert (f.region("Rolex"), f.region("Redis"), f.region("Obca"), f.region("Nieznana")) == ("pl", "swiat", None, None)
    assert not f.pending(items)


def test_nothing_disappears_from_data(tmp_path):
    items = [news(1, "Rolex zhakowany", "Rolex"), news(2, "Wyciek w Orlenie", "Orlen")]
    render_all(items, tmp_path, ctx={"firms": firms(rolex="swiat")})
    d = json.loads((tmp_path / "items.json").read_text(encoding="utf-8"))["items"]
    assert [i["region"] for i in d] == ["swiat", "pl"]
    page = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert all(f'data-id="{i.id}"' in page for i in items)
    assert "Rolex" not in page.split('id="start"')[1].split("</section>")[0]      # „najważniejsze”: tylko Polska
    assert (tmp_path / "feed.xml").read_text(encoding="utf-8").count("<item>") == 2


def test_item_about_two_firms_is_in_both_threads(tmp_path):
    both = news(1, "Cyberataki na Orlen i Tauron", "Orlen, Tauron")
    items = [both, news(2, "Atak na Orlen", "Orlen", 2), news(3, "Orlen wraca do pracy", "Orlen", 3), news(4, "Wyciek w Tauronie", "Tauron", 4)]
    g = assign_groups(items, {})
    m = members_of(items, g)
    assert {k: len(v) for k, v in m.items()} == {"Orlen": 3, "Tauron": 2}
    assert g[both.id] == "Orlen" and g.also == {both.id: ["Tauron"]}
    assert headline(m["Tauron"], "Tauron").title == "Wyciek w Tauronie"
    assert headline(m["Orlen"], "Orlen (14.11)").title == "Atak na Orlen"
    render_all(items, tmp_path, groups=g)
    page = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert page.count(f'data-id="{both.id}"') == 2 and page.count(" data-dup>") == 1
    assert '<span class="dcnt">2 sprawy' in page or page.count('class="dcnt"') > 1     # przy dniu sprawy, nie artykuły
    assert "Cyberataki na Orlen i Tauron" in (tmp_path / "feeds/group-tauron.xml").read_text(encoding="utf-8")


def test_list_of_firms_does_not_make_empty_copies():
    items = [news(1, "Deichmann, JYSK, Douglas: trzy wycieki", "Deichmann, JYSK, Douglas"),
             news(2, "Trzy wycieki, jedna lekcja", "Deichmann, JYSK, Douglas"), news(3, "Wyciek w JYSK", "JYSK")]
    assert set(members_of(items, assign_groups(items, {}))) == {"JYSK"}
    assert set(members_of(items[:2], assign_groups(items[:2], {}))) == {"Deichmann"}


def test_empty_feed_is_not_healthy(tmp_path):
    src = {"id": "x", "name": "X", "type": "rss"}
    st = Status(tmp_path / "s.json")
    for _ in range(24):
        parse_rss(b"<rss version='2.0'><channel><title>x</title></channel></rss>", src, [])
        st.ok(src, 0, 0, feed=src.pop("_feed"))
    s = st.data["x"]
    assert s["ok"] and s["empty"] == 24 and quiet(s) == "kanał jest pusty"
    assert plan(st.data, {}, 6) == (["x"], []) and "pusty" in body_for("x", s, "")
    day = (NOW - timedelta(days=60)).strftime("%a, %d %b %Y %H:%M:%S GMT")
    parse_rss(f"<rss version='2.0'><channel><item><title>a</title><link>https://a.pl</link><pubDate>{day}</pubDate></item></channel></rss>".encode(), src, ["x"])
    st.ok(src, 0, 0, feed=src.pop("_feed"))
    assert st.data["x"]["empty"] == 0 and "60 dni" in quiet(st.data["x"]) and plan(st.data, {"x": 1}, 6) == ([], ["x"])
    assert quiet({"ok": True, "fetched": 0}) == ""                   # stan sprzed zmiany


def test_translation_from_any_language_keeps_victim(monkeypatch):
    monkeypatch.setenv("TRANSLATE_BACKEND", "google")
    asked = []

    class S:
        def get(self, url, params, timeout):
            asked.append(params)

            class R:
                raise_for_status = staticmethod(lambda: None)
                json = staticmethod(lambda: [[["Atak na portal" if params["q"] != "Informacja" else "Informacja"]]])
            return R()
    monkeypatch.setattr("radar.translate.time.sleep", lambda s: None)
    a = news(1, "biznes.gov.pl: Польща розслідує", victim="biznes.gov.pl")
    b = news(2, "TAURON: Informacja", victim="TAURON")
    assert translate_items([a, b], {"s": "auto"}, S()) == 2
    assert a.title == "biznes.gov.pl: Atak na portal" and a.extra["orig_title"] == "biznes.gov.pl: Польща розслідує"
    assert b.title == "TAURON: Informacja" and "orig_title" not in b.extra
    assert [p["sl"] for p in asked] == ["auto", "auto"] and asked[0]["q"] == "Польща розслідує"
    assert translate_items([a, b], {"s": "auto"}, S()) == 0


def test_ai_does_not_hide_consumer_brands():
    f = Firms(None, None, {"Bank of Maharashtra": "zagranica"})
    f.firms = {k: {"name": k, "region": "swiat", "sector": s} for k, s in
               {"etoro": "finanse", "nestle": "produkcja", "lifestance": "zdrowie", "bank of maharashtra": "finanse"}.items()}
    assert [f.region(n) for n in ("eToro", "Nestle", "LifeStance", "Bank of Maharashtra")] == [None, None, "swiat", "swiat"]
    assert region_of(news(1, "Okup za dane kont eToro", "eToro"), f) == "pl"
    assert region_of(news(2, "Cyberatak na hiszpańskiego operatora", "eToro"), f) == "swiat"

"""Wrogie źródło: jeden zepsuty albo złośliwy wpis nie może zatrzymać radaru ani zepsuć jego plików."""
import json
from datetime import datetime, timedelta, timezone
from xml.etree import ElementTree as ET

import pytest
import requests

from radar import __main__ as M
from radar import sources as S
from radar.models import Item, clean_chars, safe_url, sane_date

NOW = datetime.now(timezone.utc).replace(microsecond=0)


def rss(title: str, date: str, link: str = "https://zle.example/1") -> bytes:
    return (f"<rss version='2.0'><channel><title>x</title><item><title>{title}</title><link>{link}</link>"
            f"<pubDate>{date}</pubDate></item></channel></rss>").encode()


def leak_site(victim: str, date: str) -> bytes:
    return json.dumps([{"victim": victim, "group": "g", "discovered": date}]).encode()


def run(tmp_path, monkeypatch, kind: str, body: bytes):
    """Cały przebieg: wrogie źródło obok zdrowego. Zwraca wpisy ze strony."""
    good = rss("Cyberatak na Zdrowa Firma", NOW.strftime("%a, %d %b %Y %H:%M:%S GMT"), "https://ok.example/1")
    monkeypatch.setattr(S, "_get", lambda s, url, *a, **k: body if "zle" in url else good)
    monkeypatch.setenv("TRANSLATE_BACKEND", "none")
    cfg = {"keywords": ["wyciek", "cyberatak"], "sources": [
        {"id": "zle", "name": "Złe", "type": kind, "url": "https://zle.example/", "filter": True},
        {"id": "ok", "name": "OK", "type": "rss", "url": "https://ok.example/", "filter": True}]}
    assert M.run_once(cfg, tmp_path / "data/items.json", tmp_path / "public", False) == 0
    ET.parse(tmp_path / "public/feed.xml")
    items = json.loads((tmp_path / "public/items.json").read_text(encoding="utf-8"))["items"]
    assert any("Zdrowa" in i["title"] for i in items)
    return items


@pytest.mark.parametrize("kind, body", [
    ("ransomware_live", leak_site("Firma", "9999-12-31 23:59:59")),
    ("ransomware_live", leak_site("Firma", "0001-01-01 00:00:00+14:00")),
    ("rss", rss("Wyciek danych", "Thu, 31 Dec 2099 23:59:59 GMT")),
])
def test_impossible_date_becomes_fetch_time(tmp_path, monkeypatch, kind, body):
    items = run(tmp_path, monkeypatch, kind, body)
    assert len(items) == 2
    assert all(abs(datetime.fromisoformat(i["published"]) - NOW) < timedelta(minutes=5) for i in items)


def test_control_chars_and_surrogates_do_not_break_files(tmp_path, monkeypatch):
    items = run(tmp_path, monkeypatch, "ransomware_live",
                leak_site("Zla \ud800\u0001\ufffe\u202eFirma", NOW.isoformat()))
    assert {i["title"] for i in items} >= {"Zla Firma — g"}


def test_broken_link_and_junk_elements_skip_only_themselves(tmp_path, monkeypatch):
    items = run(tmp_path, monkeypatch, "rss", rss("Wyciek danych", "", "http://[::1"))
    assert [i["url"] for i in items if i["source"] == "zle"] == [""]
    assert len(S.parse_ransomware_live(["x", None, 1, {"victim": "Firma"}], {"id": "r", "name": "R"})) == 1
    assert safe_url("https://x.example:99999/") == "" and safe_url("https://x.example/\u202egnp") == ""


def test_sane_date_keeps_real_dates():
    for d in (NOW.isoformat(), "2022-05-01T10:00:00+00:00", (NOW + timedelta(hours=20)).isoformat()):
        assert sane_date(d) == d


def test_clean_chars_nested_and_polish_untouched():
    assert clean_chars({"a": ["x\u0000", {"b": "y\ud800"}], "n": 1}) == {"a": ["x", {"b": "y"}], "n": 1}
    assert Item("s", "S", "Zażółć gęślą jaźń 🔴", "https://x.pl/1", NOW.isoformat()).title == "Zażółć gęślą jaźń 🔴"


def test_many_open_brackets_are_fast():
    t = datetime.now()
    S.clean_text("<" * 1_000_000)
    assert datetime.now() - t < timedelta(seconds=3)
    assert S.clean_text("<b>Wy</b>ciek <a href='x'>danych</a>") == "Wy ciek danych"


def test_time_limit_stops_slow_source_and_cleans_up():
    import signal
    import time
    before = signal.getsignal(signal.SIGALRM)
    with pytest.raises(TimeoutError, match="nie zmieściło"):
        with S.time_limit(0.1):
            time.sleep(5)
    assert signal.getsignal(signal.SIGALRM) == before and signal.getitimer(signal.ITIMER_REAL) == (0.0, 0.0)


def test_slow_source_does_not_block_others(tmp_path, monkeypatch):
    import time
    monkeypatch.setattr(S, "SOURCE_SECONDS", 0.2)
    good = rss("Cyberatak na Zdrowa Firma", "", "https://ok.example/1")
    monkeypatch.setattr(S, "_get", lambda s, url, *a, **k: time.sleep(5) if "zle" in url else good)
    cfg = {"keywords": ["cyberatak"], "sources": [
        {"id": "zle", "name": "Złe", "type": "rss", "url": "https://zle.example/", "filter": True},
        {"id": "ok", "name": "OK", "type": "rss", "url": "https://ok.example/", "filter": True}]}
    assert M.run_once(cfg, tmp_path / "data/items.json", tmp_path / "public", False) == 0
    st = json.loads((tmp_path / "data/status.json").read_text(encoding="utf-8"))
    assert not st["zle"]["ok"] and st["ok"]["ok"] and st["ok"]["fetched"] == 1


def test_flood_is_capped_to_newest(monkeypatch):
    rows = [{"victim": f"F{n}", "discovered": (NOW - timedelta(minutes=n)).isoformat()} for n in range(3000)]
    monkeypatch.setattr(S, "_get", lambda *a, **k: json.dumps(rows[::-1]).encode())
    items = S.fetch_source({"id": "r", "name": "R", "type": "ransomware_live", "url": "https://x.example"}, {}, None)
    assert len(items) == S.MAX_ITEMS and items[0].title == "F0"


class Hop:
    """Atrapa serwera: pierwszy adres przekierowuje, drugi oddaje treść."""
    def __init__(self, target):
        self.target, self.seen = target, []

    def get(self, url, headers=None, **k):
        self.seen.append((url, headers))
        r = requests.Response()
        r.status_code, r.raw = 200, __import__("io").BytesIO(b"[]")
        if len(self.seen) == 1:
            r.status_code, r.headers["location"] = 302, self.target
        return r


@pytest.mark.parametrize("target, sent", [
    ("https://api.example/v2", True), ("https://zle.example/x", False), ("http://api.example/v2", False),
    ("https://api.example:8443/v2", False)])
def test_api_key_never_follows_redirect_to_other_server(monkeypatch, target, sent):
    monkeypatch.setattr(S, "_is_public", lambda u: True)
    hop = Hop(target)
    assert S._get(hop, "https://api.example/v1", 5, {"X-API-KEY": "tajne"}) == b"[]"
    assert hop.seen[0][1] == {"X-API-KEY": "tajne"} and (hop.seen[1][1] is not None) == sent


def test_nat64_and_multicast_are_not_public(monkeypatch):
    monkeypatch.delenv("RADAR_ALLOW_PRIVATE", raising=False)
    for ip in ("64:ff9b::c0a8:10a", "224.0.0.1", "::ffff:127.0.0.1"):
        monkeypatch.setattr(S.socket, "getaddrinfo", lambda h, p, ip=ip: [(0, 0, 0, "", (ip, p))])
        assert not S._is_public("http://x.example/")


def test_ha_link_cannot_break_out_of_markdown(tmp_path):
    from radar.render import write_ha
    i = Item("s", "S", "Wyciek", "https://zle.example/a)![x](https://zle.example/t.gif", NOW.isoformat())
    write_ha([i], tmp_path / "ha.json", {}, {})
    url = json.loads((tmp_path / "ha.json").read_text(encoding="utf-8"))["rows"][0]["url"]
    assert not set("()[]") & set(url) and url.startswith("https://zle.example/a%29")


def test_error_text_hides_secrets(tmp_path, monkeypatch):
    from radar.meta import Status, safe_error
    monkeypatch.setenv("RANSOMWARE_LIVE_API_KEY", "bardzo-tajny-klucz\n")
    try:        # requests cytuje zły nagłówek razem z kluczem
        requests.Request("GET", "https://x.example", headers={"X-API-KEY": "bardzo-tajny-klucz\n"}).prepare()
        pytest.fail("requests przyjął nagłówek z końcem linii")
    except requests.exceptions.InvalidHeader as e:
        err = e
    assert "bardzo-tajny" in str(err)
    st = Status(tmp_path / "status.json")
    st.fail({"id": "r", "name": "R", "type": "rss"}, err)
    assert "bardzo-tajny" not in st.data["r"]["error"] and "***" in st.data["r"]["error"]
    assert "\n" not in safe_error("zle\n::error::podrobiony komunikat")
    src = {"url": "https://a", "url_auth": "https://b", "auth_env": "RANSOMWARE_LIVE_API_KEY"}
    assert S.source_request(src) == ("https://b", {"X-API-KEY": "bardzo-tajny-klucz"})

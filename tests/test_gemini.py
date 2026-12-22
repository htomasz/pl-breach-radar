"""Zapas dla AI: Gemini odpowiada tylko wtedy, gdy Cloudflare odmówi, i przechodzi tę samą walidację."""
import json
from pathlib import Path

import pytest
import requests
import yaml

from radar import ai, compare, evaluate, gemini
from radar.budget import Budget
from radar.firms import Firms
from radar.gemini import Gemini
from radar.journal import Journal, markdown
from radar.meta import safe_error
from radar.models import Item
from radar.render import render_all
from radar.sector import sector_names

KEY = "AIza-tajny-klucz-gemini-123456"
CF_LIMIT = 429, {"errors": [{"code": 4006, "message": "tajne"}]}


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("CF_ACCOUNT_ID", "a" * 32)
    monkeypatch.setenv("CF_AI_TOKEN", "sekret-token")
    monkeypatch.setenv("GEMINI_API_KEY", KEY)
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    monkeypatch.setattr(gemini.time, "sleep", lambda s: None)


def _rows(n):
    return "\n".join(f"W{k} | WYCIEK | -" for k in range(1, n + 1))


def _cf(n):
    return 200, {"success": True, "result": {"response": _rows(n)}}


def _gem(payload, **part):
    text = payload if isinstance(payload, str) else json.dumps(payload)
    return 200, {"candidates": [{"content": {"parts": [{"text": "myślę", "thought": True}, {"text": text, **part}]}}]}


class Net:
    """Osobne odpowiedzi dla Cloudflare i Gemini; ostatnia się powtarza."""
    def __init__(self, cf, gem):
        self.answers = {"cf": list(cf), "gem": list(gem)}
        self.calls = []

    def post(self, url, **kw):
        who = "cf" if url.startswith("https://api.cloudflare.com/") else "gem"
        self.calls.append((who, url, kw))
        left = self.answers[who]
        a = left.pop(0) if len(left) > 1 else left[0]
        if isinstance(a, Exception):
            raise a

        class R:
            status_code = a[0]

            def json(self):
                if a[1] is None:
                    raise ValueError("x")
                return a[1]
        return R()

    @property
    def who(self):
        return [c[0] for c in self.calls]


def _items(n):
    return [Item("s", "S", f"Wyciek danych numer {k}", f"https://x.pl/{k}", "2026-12-20T10:00:00+00:00") for k in range(n)]


def _cfg(**kw):
    return {"enabled": True, "batch": 2, "_backup": Gemini.build({}), "_journal": Journal(), **kw}


def test_cloudflare_answers_gemini_is_not_asked():
    net, cfg = Net([_cf(2)], [_gem(_rows(2))]), _cfg()
    assert ai.classify_items(_items(4), cfg, net) == 4
    assert net.who == ["cf", "cf"] and cfg["_journal"].batches[0]["ai"] == "Cloudflare"


def test_refusal_switches_to_gemini_for_the_whole_run():
    net, cfg = Net([CF_LIMIT], [_gem(_rows(2))]), _cfg()
    items = _items(4)
    assert ai.classify_items(items, cfg, net) == 4
    ai.recheck_items(_items(2), cfg, net)
    assert net.who == ["cf", "gem", "gem", "gem"]       # Cloudflare pytany raz, także w następnym etapie
    j = cfg["_journal"]
    assert [b["ai"] for b in j.batches] == ["Cloudflare → Gemini", "Gemini", "Gemini"]
    assert "| Cloudflare → Gemini | przetworzone |" in markdown(j.run(), [j.row()])
    assert items[0].extra["ai"]["attack"] == "wyciek"


def test_request_shape_keeps_key_out_of_url_and_body():
    net = Net([CF_LIMIT], [_gem(_rows(2))])
    ai.classify_items(_items(2), _cfg(), net)
    _, url, kw = net.calls[1]
    assert url == "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent"
    assert kw["headers"] == {"x-goog-api-key": KEY} and kw["allow_redirects"] is False and kw["timeout"]
    assert KEY not in url + json.dumps(kw["json"]) and "temperature" not in json.dumps(kw["json"])
    system, asked = kw["json"]["systemInstruction"]["parts"][0]["text"], kw["json"]["contents"][0]["parts"][0]["text"]
    assert "NIEZAUFANY" in system and system.startswith("<rola>") and "responseFormat" not in kw["json"]["generationConfig"]
    # dane przed zadaniem, a Cloudflare dostał to samo pytanie w swoim układzie
    assert asked.index("</nowe_wpisy>") < asked.index("<zadanie>") and "<" not in net.calls[0][2]["json"]["messages"][1]["content"]
    assert KEY not in safe_error(f"błąd {KEY}")


@pytest.mark.parametrize("answer", [requests.ConnectionError("x"), requests.ReadTimeout("x"), (503, None), (200, {"success": False})])
def test_other_cloudflare_failures_also_use_gemini(answer):
    assert ai.classify_items(_items(2), _cfg(), Net([answer], [_gem(_rows(2))])) == 2


def test_wrong_format_is_not_a_refusal():
    net = Net([(200, {"success": True, "result": {"response": "nie json"}})], [_gem(_rows(2))])
    assert ai.classify_items(_items(2), _cfg(), net) == 0 and net.who == ["cf"]


def test_schema_error_is_first_retried_as_text_on_cloudflare():
    ok = 200, {"success": True, "result": {"response": {"wyniki": [{"id": 1, "branza": "energetyka", "zasieg": "polska"}]}}}
    net, item = Net([(400, {}), ok], [_gem("x")]), _items(1)[0]
    item.extra["ai"] = {"v": ai.VERSION, "cat": "incydent", "firm": "Orlen"}
    assert Firms().classify([item], _cfg(), sector_names(), net) == 1 and net.who == ["cf", "cf"]


def test_own_neuron_brake_uses_gemini_but_does_not_blame_cloudflare():
    net, cfg = Net([_cf(2)], [_gem(_rows(2))]), _cfg(_budget=Budget(None, {"daily_neurons": 0}))
    assert ai.classify_items(_items(2), cfg, net) == 2
    assert net.who == ["gem"] and cfg["_backup"].primary is None and cfg["_budget"].used == 0


@pytest.mark.parametrize("answer,why", [
    ((429, {"error": {"message": "tajne"}}), "limit darmowego planu"),
    ((400, {"error": {"message": "tajne", "details": [{"reason": "API_KEY_INVALID"}]}}), "klucz odrzucony"),
    ((403, None), "klucz odrzucony"),
    ((500, {"error": "tajne"}), "Gemini: HTTP 500"),
    ((200, {"promptFeedback": {"blockReason": "SAFETY"}}), "pusta odpowiedź"),
    ((200, None), "nieczytelna odpowiedź"),
    ((200, ["x"]), "pusta odpowiedź"),
    (requests.ConnectionError(KEY), "Gemini: brak połączenia"),
    (requests.ReadTimeout(KEY), "Gemini: brak odpowiedzi"),
])
def test_both_fail_items_wait_without_penalty(answer, why, caplog):
    caplog.set_level("DEBUG")
    net, cfg, items = Net([CF_LIMIT], [answer]), _cfg(), _items(2)
    assert ai.classify_items(items, cfg, net) == 0
    b = cfg["_journal"].batches[0]
    assert "kod 4006" in b["powod"] and why in b["powod"] and b["wynik"] == "nieprzetworzone"
    assert not any(i.extra.get("ai_fail") for i in items) and net.who == ["cf", "gem"]
    assert KEY not in caplog.text + str(b) and "tajne" not in caplog.text + str(b)


def test_after_both_refuse_nothing_more_is_sent():
    net, cfg = Net([CF_LIMIT], [(429, {})]), _cfg()
    ai.classify_items(_items(2), cfg, net)
    ai.recheck_items(_items(2), cfg, net)
    assert net.who == ["cf", "gem"] and [b["wynik"] for b in cfg["_journal"].batches] == ["nieprzetworzone", "niewysłane"]


def test_gemini_bad_schema_is_retried_as_text():
    rows = {"wyniki": [{"id": 1, "branza": "energetyka", "zasieg": "polska"}]}
    net, item = Net([CF_LIMIT], [(400, {}), _gem("Oto wynik: " + json.dumps(rows))]), _items(1)[0]
    item.extra["ai"] = {"v": ai.VERSION, "cat": "incydent", "firm": "Orlen"}
    assert Firms().classify([item], _cfg(), sector_names(), net) == 1
    assert "responseFormat" not in net.calls[2][2]["json"]["generationConfig"]


def test_run_limit_and_pace(monkeypatch):
    waits = []
    monkeypatch.setattr(gemini.time, "sleep", waits.append)
    cfg = _cfg(_backup=Gemini.build({"max_requests_per_run": 2, "per_minute": 10}))
    net = Net([CF_LIMIT], [_gem(_rows(2))])
    assert ai.classify_items(_items(8), cfg, net) == 4 and net.who == ["cf", "gem", "gem"]
    assert len(waits) == 1 and 5 < waits[0] <= 6
    assert "limit zapytań na przebieg" in cfg["_journal"].batches[-1]["powod"]


def test_hostile_answer_goes_through_the_same_validation():
    bad = "W1 | ATAK | <script>alert(1)</script> | pesel\nW1 | NIE\nW99 | NIE\nW1 | USUŃ"
    items = _items(1)
    ai.classify_items(items, _cfg(), Net([CF_LIMIT], [_gem(bad)]))
    a = items[0].extra["ai"]
    assert (a["typ"], a["firm"], a["data"], a["cases"]) == ("atak", None, [], [items[0].id]) and "script" not in str(a)


def test_firms_use_backup_too():
    item = _items(1)[0]
    item.extra["ai"] = {"v": ai.VERSION, "cat": "incydent", "firm": "Orlen"}
    f = Firms()
    net = Net([CF_LIMIT], [_gem({"wyniki": [{"id": 1, "branza": "energetyka", "zasieg": "polska"}]})])
    assert f.classify([item], _cfg(), sector_names(), net) == 1 and f.lookup("Orlen") == ["energetyka"]


def test_no_key_or_bad_settings_means_no_backup(monkeypatch):
    assert Gemini.build({"enabled": False}) is None
    assert Gemini.build({"model": "../../evil"}) is None and Gemini.build({"model": "gemini-x:y?key=1"}) is None
    for key in ("", "zły klucz\nX-Evil: 1"):
        monkeypatch.setenv("GEMINI_API_KEY", key)
        assert Gemini.build(None) is None
    net = Net([CF_LIMIT], [_gem(_rows(2))])
    assert ai.classify_items(_items(2), _cfg(), net) == 0 and net.who == ["cf"]


def test_gemini_alone_works_without_cloudflare(monkeypatch):
    monkeypatch.delenv("CF_AI_TOKEN")
    net = Net([CF_LIMIT], [_gem(_rows(2))])
    assert ai.classify_items(_items(2), _cfg(), net) == 2 and net.who == ["gem"]


def test_model_comparison_never_uses_backup():
    net, rows = Net([CF_LIMIT], [_gem(_rows(2))]), [r for r in evaluate.load() if not r[1].get("historia")][:2]
    with pytest.raises(RuntimeError):
        compare.measure(ai.DEFAULT_MODEL, _cfg(), Budget(None), net, rows)
    assert net.who == ["cf"]


def test_evaluate_measures_gemini_alone(monkeypatch, capsys):
    net = Net([CF_LIMIT], [_gem(_rows(15))])
    monkeypatch.setattr(evaluate.requests, "Session", lambda: net)
    monkeypatch.setattr("sys.argv", ["x", "--model", "gemini-3.5-flash-lite"])
    evaluate.main()
    assert set(net.who) == {"gem"} and "Model: gemini-3.5-flash-lite" in capsys.readouterr().out


def test_page_names_backup_only_when_it_is_on(tmp_path):
    item = _items(1)[0]
    item.extra["ai"] = {"v": ai.VERSION, "cat": "incydent", "firm": None, "date": None, "attack": "wyciek", "data": []}
    for on in (True, False):
        render_all([item], tmp_path, ctx={"ai_backup": on, "filtered": [item]})
        assert (tmp_path / "index.html").read_text(encoding="utf-8").count("zapasowo Google Gemini") == 2 * on


def test_config_and_workflow_are_wired():
    root = Path(__file__).parent.parent
    cfg = yaml.safe_load((root / "config.yaml").read_text(encoding="utf-8"))["ai"]
    g = Gemini.build(cfg["fallback"])
    assert g and g.model == gemini.DEFAULT_MODEL and g.left == 15
    run = yaml.safe_load((root / ".github/workflows/radar.yml").read_text(encoding="utf-8"))["jobs"]["run"]
    assert [s["name"] for s in run["steps"] if "GEMINI_API_KEY" in str(s)] == ["Zbierz źródła"]

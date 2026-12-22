"""Dzienny bezpiecznik neuronów i samoczynne porównanie modeli AI."""
import hashlib
import json

import pytest
import requests

from radar import ai, compare, evaluate
from radar.budget import PRICES, UNKNOWN_PRICE, Budget, neurons
from radar.firms import Firms
from radar.journal import Journal
from radar.models import Item
from radar.sector import sector_names

LLAMA, OSS, GEMMA = ai.DEFAULT_MODEL, "@cf/openai/gpt-oss-120b", "@cf/google/gemma-4-26b-a4b-it"


@pytest.fixture(autouse=True)
def _secrets(monkeypatch):
    monkeypatch.setenv("CF_ACCOUNT_ID", "0" * 32)
    monkeypatch.setenv("CF_AI_TOKEN", "sekret-token")


class Api:
    """Udaje Cloudflare. status_for(model, body) → kod HTTP, shape → kształt odpowiedzi."""
    def __init__(self, status_for=lambda m, b: 200, shape="response", usage=(1000, 500)):
        self.status_for, self.shape, self.usage, self.sent = status_for, shape, usage, []

    def post(self, url, headers, json, timeout, allow_redirects):  # noqa: A002
        import json as js
        model = url.split("/ai/run/")[1]
        self.sent.append((model, json))
        status = self.status_for(model, json)
        asked = json["messages"][1]["content"]
        if asked.startswith("["):       # branże firm: nadal JSON
            text = js.dumps({"wyniki": [{"id": r["id"], "branza": "energetyka"} for r in js.loads(asked)]})
        else:
            text = "\n".join(f"W{n} | WYCIEK | -" for n in range(1, asked.count("\nT: ") + 1))
        result = {"response": {"response": text}, "choices": {"choices": [{"message": {"content": text}}]},
                  "output": {"output": [{"type": "reasoning", "content": [{"text": "myślę {"}]},
                                        {"type": "message", "content": [{"text": text}]}]}}[self.shape]
        names = ("input_tokens", "output_tokens") if self.shape == "output" else ("prompt_tokens", "completion_tokens")
        if self.usage:
            result["usage"] = dict(zip(names, self.usage))

        class R:
            status_code = status

            def json(self):
                return {"success": True, "result": result}
        return R()


def _items(n):
    return [Item("s", "S", f"Wyciek danych numer {k}", f"https://x.pl/{k}", "2026-12-20T10:00:00+00:00") for k in range(n)]


# ── bezpiecznik ──────────────────────────────────────

def test_prices_and_unknown_model_is_expensive():
    assert neurons(LLAMA, 1_000_000, 0) == PRICES[LLAMA][0]
    assert neurons("@cf/x/nowy", 0, 1_000_000) == UNKNOWN_PRICE[1] > max(b for _, b in PRICES.values())


def test_budget_reserves_room_for_new_items_and_resets_daily(tmp_path, monkeypatch):
    p = tmp_path / "ai-usage.json"
    b = Budget(p, {"daily_neurons": 1000, "reserve_new": 300})
    b.add(600)
    assert b.allows(300) and not b.allows(300, backlog=True) and not b.allows(500)
    b.save()
    assert Budget(p, {"daily_neurons": 1000}).used == 600
    monkeypatch.setattr(Budget, "today", staticmethod(lambda: "2099-01-01"))
    assert Budget(p, {"daily_neurons": 1000}).used == 0
    p.write_text("[]")
    assert Budget(p).used == 0


@pytest.mark.parametrize("shape", ["response", "choices", "output"])
def test_real_tokens_are_counted_for_every_answer_shape(shape):
    b = Budget(None, {})
    api = Api(shape=shape)
    assert ai.classify_items(_items(3), {"enabled": True, "_budget": b}, api) == 3
    assert b.used == pytest.approx(neurons(LLAMA, 1000, 500), abs=0.1)


def test_no_request_after_the_limit_and_no_penalty_for_items():
    b = Budget(None, {"daily_neurons": 10})
    api, items = Api(), _items(3)
    assert ai.classify_items(items, {"enabled": True, "_budget": b}, api) == 0
    assert not api.sent and all("ai_fail" not in i.extra for i in items)
    f = Firms()
    items[0].extra["ai"] = {"v": ai.VERSION, "cat": "incydent", "firm": "Orlen"}
    assert f.classify(items, {"enabled": True, "_budget": b}, sector_names(), api) == 0 and not api.sent


def test_missing_usage_is_estimated_and_timeout_is_counted():
    b = Budget(None, {})
    ai.classify_items(_items(3), {"enabled": True, "_budget": b}, Api(usage=None))
    assert b.used > 10

    class Slow:
        def post(self, *a, **k):
            raise requests.ReadTimeout("za długo")
    before = b.used
    ai.classify_items(_items(3), {"enabled": True, "_budget": b}, Slow())
    assert b.used > before                          # model mógł już policzyć odpowiedź
    before = b.used
    ai.classify_items(_items(3), {"enabled": True, "_budget": b}, Api(lambda m, r: 429))
    assert b.used == before                         # odrzucone zapytanie nic nie kosztuje


def test_reasoning_model_gets_its_options_and_room_to_think():
    api = Api(shape="choices")
    assert ai.classify_items(_items(2), {"enabled": True, "model": OSS}, api) == 2
    (_, req), = api.sent
    assert req["reasoning_effort"] == "low" and req["max_tokens"] > 3000 and "response_format" not in req


# ── porównanie ───────────────────────────────────────

CFG = {"enabled": True, "compare": [LLAMA, OSS, GEMMA], "batch": 15}


def test_compare_one_model_per_run_once_and_only_without_backlog(tmp_path):
    p, api, b = tmp_path / "ai-models.json", Api(), Budget(None, {"daily_neurons": 9000})
    assert compare.run(CFG, b, p, api, backlog=5) is None and not api.sent
    assert [compare.run(CFG, b, p, api, 0) for _ in range(4)] == [LLAMA, OSS, GEMMA, None]
    data = json.loads(p.read_text())["modele"]
    n = len(evaluate.asked(evaluate.load()))
    assert set(data) == {LLAMA, OSS, GEMMA} and data[OSS]["wpisy"] == n and data[OSS]["bez_odpowiedzi"] == 0
    assert set(data[OSS]["wynik"]) == {"typ", "nowe widoczne", "firma", "nieukryte", "powtórki zwinięte", "dane"} and data[OSS]["pomylki"]
    assert data[OSS]["tokeny"][0] == 1000 * -(-n // 15) and not data[OSS]["tokeny_szacowane"]
    assert b.used > 0 and "sekret-token" not in p.read_text()


def test_compare_waits_for_budget_and_gives_up_after_three_errors(tmp_path):
    p, api = tmp_path / "m.json", Api(lambda m, b: 503)
    assert compare.run(CFG, Budget(None, {"daily_neurons": 1600}), p, api, 0) is None and not api.sent
    b, one = Budget(None, {"daily_neurons": 9000}), {**CFG, "compare": [LLAMA]}
    for _ in range(5):
        assert compare.run(one, b, p, api, 0) is None
    assert len(api.sent) == compare.MAX_TRIES
    assert json.loads(p.read_text())["modele"][LLAMA]["proby"] == 3


@pytest.mark.parametrize("before", [0, 2])       # odmowa od razu albo w połowie wzorca
def test_limit_costs_no_try_and_stays_out_of_the_journal(tmp_path, before):
    p, b, j = tmp_path / "m.json", Budget(None, {"daily_neurons": 9000}), Journal()
    one = {**CFG, "compare": [LLAMA], "_journal": j}
    for _ in range(compare.MAX_TRIES + 1):
        api = Api(lambda m, body: 200 if len(api.sent) <= before else 429)
        assert compare.run(one, b, p, api, 0) is None
        assert len(api.sent) == before + 1 and not p.exists()       # po odmowie koniec, bez dalszych pytań
    assert compare.run(one, b, p, Api(), 0) == LLAMA                # limit wrócił
    assert not j.batches and j.row()["cloudflare"] is None


def test_old_used_up_tries_start_again(tmp_path):
    p, b = tmp_path / "m.json", Budget(None, {"daily_neurons": 9000})
    key = f"{ai.VERSION}-{hashlib.sha256(evaluate.GOLD.read_bytes()).hexdigest()[:12]}"     # klucz sprzed ROUND
    p.write_text(json.dumps({"wersja": key, "modele": {LLAMA: {"proby": 3, "blad": "przerwane po 0 z 90 wpisów"}}}))
    assert compare.run(CFG, b, p, Api(), 0) == LLAMA


def test_compare_is_off_without_secrets_list_or_with_bad_name(tmp_path, monkeypatch):
    api, b = Api(), Budget(None, {})
    assert compare.run({**CFG, "compare": []}, b, tmp_path / "m", api, 0) is None
    assert compare.run({**CFG, "compare": ["../../evil", 5]}, b, tmp_path / "m", api, 0) is None
    monkeypatch.delenv("CF_AI_TOKEN")
    assert compare.run(CFG, b, tmp_path / "m", api, 0) is None and not api.sent


def test_changing_model_does_not_reopen_rated_items():
    it = _items(1)[0]
    it.extra["ai"] = {"v": ai.VERSION, "cat": "incydent", "firm": None}
    api = Api()
    assert ai.recheck_items([it], {"enabled": True, "model": GEMMA}, api) == [] and not api.sent


# ── przerwa w działaniu AI ───────────────────────────

def _answer(status, body):
    class R:
        status_code = status

        def json(self):
            if isinstance(body, Exception):
                raise body
            return body

    class Session:
        def post(self, *a, **k):
            return R()
    return Session()


@pytest.mark.parametrize("body,code", [
    ({"errors": [{"code": 4006, "message": "tajne <script>"}]}, 4006),
    ({"errors": [{"code": "4006\n::error::x"}]}, None), ({"errors": [{"code": True}]}, None),
    ({"errors": []}, None), ({"errors": None}, None), ([], None), (None, None), (ValueError("x"), None),
])
def test_error_log_has_the_number_but_never_the_text(body, code, caplog):
    items = _items(2)
    assert ai.classify_items(items, {"enabled": True}, _answer(429, body)) == 0
    assert "HTTP 429" in caplog.text and ("kod 4006, Cloudflare: dzienny przydział wyczerpany" in caplog.text) == (code == 4006)
    assert "tajne" not in caplog.text and "::error" not in caplog.text


def test_items_from_the_outage_are_rated_when_ai_is_back():
    items = _items(20)
    for _ in range(5):          # więcej przebiegów niż MAX_TRIES: odrzucone zapytanie nie jest karą dla wpisu
        assert ai.classify_items(items, {"enabled": True}, _answer(429, {"errors": [{"code": 4006}]})) == 0
    assert all(ai.needs(i) and not i.extra.get("ai_fail") for i in items)
    assert ai.classify_items(items, {"enabled": True}, Api()) == 20


def test_page_says_that_ai_has_a_break(tmp_path):
    from radar.render import render_all
    rated, new = _items(2)
    rated.extra["ai"] = {"v": ai.VERSION, "cat": "incydent", "firm": None, "attack": "wyciek"}
    for wait in (0, 3):
        render_all([rated, new], tmp_path, ctx={"ai_waiting": wait})
        assert ("przerwę (3 wpisy czekają)" in (tmp_path / "index.html").read_text(encoding="utf-8")) == (wait == 3)

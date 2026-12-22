"""Dziennik wysyłki do AI: co wyszło do Cloudflare i czy zostało przetworzone."""
import json
from datetime import datetime, timedelta, timezone

import pytest
import requests

from radar import ai, article
from radar.budget import Budget
from radar.firms import Firms
from radar.journal import NO_KEYS, NOT_SENT, Journal, markdown
from radar.models import Item
from radar.sector import sector_names


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("CF_ACCOUNT_ID", "a" * 32)
    monkeypatch.setenv("CF_AI_TOKEN", "sekret-token")
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)


class Api:
    """Udaje Cloudflare: kolejne odpowiedzi to (kod HTTP, treść) albo wyjątek; ostatnia się powtarza."""
    def __init__(self, *answers):
        self.answers, self.n = answers, 0

    def post(self, *a, **k):
        answer = self.answers[min(self.n, len(self.answers) - 1)]
        self.n += 1
        if isinstance(answer, Exception):
            raise answer

        class R:
            status_code = answer[0]

            def json(self):
                return answer[1]
        return R()


def _ok(*ids):
    rows = [{"id": n, "cat": "incydent", "firm": "", "date": "", "attack": "wyciek", "data": ""} for n in ids]
    return 200, {"success": True, "result": {"response": {"wyniki": rows}, "usage": {"prompt_tokens": 1000, "completion_tokens": 100}}}


LIMIT = 429, {"errors": [{"code": 4006, "message": "tajne"}]}


def _items(n):
    return [Item("s", "S", f"Wyciek danych numer {k}", f"https://x.pl/{k}", "2026-12-20T10:00:00+00:00") for k in range(n)]


def _run(api, n=2, **cfg):
    j = Journal()
    ai.classify_items(_items(n), {"enabled": True, "_journal": j, **cfg}, api)
    return j


def test_processed_partial_and_rejected():
    j = _run(Api(_ok(1, 2), _ok(1), LIMIT), n=8, batch=2)
    assert [(b["wynik"], b["pozycje"], b["przetworzone"], b["zapytania"]) for b in j.batches] == [
        ("przetworzone", 2, 2, 1), ("częściowo", 2, 1, 1), ("nieprzetworzone", 2, 0, 1)]
    assert j.batches[0]["powod"] == "" and j.batches[0]["neurony"] > 0
    assert j.batches[1]["powod"] == ai.NO_ANSWER and j.batches[1]["lista"] == ["✓ Wyciek danych numer 2", "✗ Wyciek danych numer 3"]
    assert "HTTP 429, kod 4006" in j.batches[2]["powod"] and j.batches[2]["neurony"] == 0
    r = j.run(waiting=5)        # ostatnie 2 wpisy w ogóle nie wyszły, więc nie są „wysłane”
    assert (r["wyslane"], r["przetworzone"], r["nieprzetworzone"], r["czeka"]) == (6, 3, 3, 5)


@pytest.mark.parametrize("answer,why", [
    (requests.ReadTimeout("https://api/aaaa"), "nie odpowiedział na czas"),
    (requests.ConnectionError("https://api/aaaa"), "brak połączenia"),
    ((200, {"success": False}), "błąd bez kodu"),
    (KeyError("sekret-token"), "błąd KeyError"),
])
def test_reason_is_our_text_only(answer, why):
    b = _run(Api(answer)).batches[0]
    assert b["wynik"] == "nieprzetworzone" and why in b["powod"]
    assert "aaaa" not in str(b) and "sekret" not in str(b)


def test_wrong_format_counts_both_attempts():
    b = _run(Api((200, {"success": True, "result": {"response": "nie json"}}))).batches[0]
    assert (b["wynik"], b["zapytania"], b["powod"]) == ("nieprzetworzone", 2, ai.NO_ANSWER)


def test_not_sent_is_not_called_sent(monkeypatch):
    api = Api(_ok(1, 2))
    j = _run(api, _budget=Budget(None, {"daily_neurons": 1}))
    assert not api.n and j.batches[0]["wynik"] == NOT_SENT and "bezpiecznik" in j.batches[0]["powod"]
    assert j.run()["wyslane"] == j.run()["nieprzetworzone"] == 0
    monkeypatch.delenv("CF_AI_TOKEN")
    j = _run(api)
    f = Firms()
    items = _items(1)
    items[0].extra["ai"] = {"v": ai.VERSION, "cat": "incydent", "firm": "Orlen"}
    f.classify(items, {"enabled": True, "_journal": j}, sector_names(), api)
    assert not api.n and [(b["wynik"], b["powod"]) for b in j.batches] == [(NOT_SENT, NO_KEYS)] * 2


def test_firms_articles_and_backlog_have_own_stage():
    j = Journal()
    cfg = {"enabled": True, "_journal": j}
    item = Item("s", "S", "Atak na Orlen", "https://niebezpiecznik.pl/1", "2026-12-20T10:00:00+00:00",
                extra={"ai": {"v": ai.VERSION, "cat": "incydent", "firm": "Orlen"}})
    rows = [{"id": 1, "branza": "energetyka", "zasieg": "polska"}]
    Firms().classify([item], cfg, sector_names(), Api((200, {"success": True, "result": {"response": {"wyniki": rows}}})))
    Firms().classify([item], cfg, sector_names(), Api(LIMIT))

    class Reader:
        def text(self, url):
            return "Wyciekły numery PESEL klientów."
    conf = {"enabled": True, "domains": ["niebezpiecznik.pl"]}
    article.read_articles([item], conf, cfg, Api(LIMIT), reader=Reader())
    data = {"wyniki": [{"id": 1, "data": "pesel"}]}
    article.read_articles([item], conf, cfg, Api((200, {"success": True, "result": {"response": data}})), reader=Reader())
    ai.recheck_items(_items(1), cfg, Api(_ok(1)))
    assert [(b["etap"], b["przetworzone"], b["zapytania"]) for b in j.batches] == [
        ("branże firm", 1, 1), ("branże firm", 0, 1), ("dane z artykułów", 0, 1), ("dane z artykułów", 1, 1),
        ("zaległe wpisy", 1, 1)]


def test_file_keeps_recent_runs_and_survives_damage(tmp_path, monkeypatch, caplog):
    caplog.set_level("INFO")
    path, summary = tmp_path / "ai-log.json", tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    now = datetime.now(timezone.utc)

    def old(**ago):
        return {"przebieg": (now - timedelta(**ago)).isoformat(), "wyslane": 7, "przetworzone": 7, "nieprzetworzone": 0,
                "czeka": 0, "paczki": []}
    path.write_text(json.dumps({"przebiegi": [old(hours=1), old(days=2), old(days=4), "x", {"przebieg": 5}, {}]}))
    j = Journal(path)
    ai.classify_items(_items(2), {"enabled": True, "_journal": j}, Api(LIMIT))
    j.save(waiting=2)
    runs = json.loads(path.read_text(encoding="utf-8"))["przebiegi"]
    assert [r["wyslane"] for r in runs] == [2, 7, 7]
    text = summary.read_text(encoding="utf-8")
    assert "Wysłane: 2, przetworzone: 0, nieprzetworzone: 2" in text and text.count("| 7 | 7 |") == 1   # tylko 24 h
    assert "AI: wysłano 2, przetworzono 0, nieprzetworzone 2, czeka 2 (HTTP 429, kod 4006" in caplog.text
    assert "a" * 32 not in text + str(runs) and "sekret-token" not in text + str(runs) and "tajne" not in text + str(runs)
    for broken in ("[]", "{", '{"przebiegi": 1}'):
        path.write_text(broken)
        Journal(path).save()
        assert len(json.loads(path.read_text(encoding="utf-8"))["przebiegi"]) == 1


def test_hostile_title_stays_inside_code_block():
    j = Journal()
    j.request()
    j.record("nowe wpisy", ["x\n```\n<img src=x> [a](https://zly.pl) @ktos\u202e " + "y" * 500], [True])
    text = markdown([j.run()])
    fences = [n for n, line in enumerate(text.splitlines()) if line.startswith("```")]
    inside = [n for n, line in enumerate(text.splitlines()) if "zly.pl" in line]
    assert len(fences) == 2 and len(inside) == 1 and fences[0] < inside[0] < fences[1]
    assert "\u202e" not in text and "y" * 101 not in text


def test_nothing_to_send_is_said_plainly():
    assert "Nic do wysłania" in markdown([Journal().run()])

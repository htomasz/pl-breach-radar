"""Powiadomienia: co wychodzi na zewnątrz i czy sekrety nie trafiają do logów."""
import logging

import pytest
import requests

from radar.models import Item
from radar.notify import MAX_PER_RUN, notify

VARS = ("NTFY_URL", "NTFY_TOKEN", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "WEBHOOK_URL")


class Session:
    def __init__(self, error=None):
        self.calls, self.error = [], error

    def post(self, url, **kw):
        self.calls.append((url, kw))
        if self.error:
            raise self.error
        r = requests.Response()
        r.status_code = 200
        return r


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for v in VARS:
        monkeypatch.delenv(v, raising=False)


def _items(n=1):
    return [Item("s", "Sekurak", f"Wyciek {k}", f"https://x.pl/{k}", "2026-12-17T10:00:00+00:00") for k in range(n)]


def test_nothing_is_sent_without_configuration():
    s = Session()
    notify(_items(), s)
    assert s.calls == []


def test_all_channels(monkeypatch):
    monkeypatch.setenv("NTFY_URL", "https://ntfy.example/temat")
    monkeypatch.setenv("NTFY_TOKEN", "tk")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:abc")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "42")
    monkeypatch.setenv("WEBHOOK_URL", "https://ha.example/hook")
    s = Session()
    notify(_items(), s)
    (ntfy, a), (tg, b), (hook, c) = s.calls
    assert ntfy == "https://ntfy.example/temat" and a["headers"]["Authorization"] == "Bearer tk"
    assert a["headers"]["Click"] == "https://x.pl/0" and "[Sekurak] Wyciek 0".encode() in a["data"]
    assert tg == "https://api.telegram.org/bot123:abc/sendMessage" and b["json"]["chat_id"] == "42"
    assert "parse_mode" not in b["json"]           # tytuł z feedu idzie jako czysty tekst, bez HTML/Markdown
    assert hook == "https://ha.example/hook" and c["json"]["items"][0]["title"] == "Wyciek 0"
    assert all(kw["timeout"] for _, kw in s.calls)


def test_limit_per_run(monkeypatch):
    monkeypatch.setenv("NTFY_URL", "https://ntfy.example/temat")
    s = Session()
    notify(_items(MAX_PER_RUN + 15), s)
    assert len(s.calls) == MAX_PER_RUN


def test_failure_does_not_stop_run_or_leak_token(monkeypatch, caplog):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:TAJNY")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "42")
    s = Session(requests.ConnectionError("https://api.telegram.org/bot123:TAJNY/sendMessage: refused"))
    with caplog.at_level(logging.DEBUG):
        notify(_items(2), s)
    assert len(s.calls) == 2
    assert "ConnectionError" in caplog.text and "TAJNY" not in caplog.text

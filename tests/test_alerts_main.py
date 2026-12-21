"""radar.alerts od początku do końca, z atrapą API GitHuba."""
import json
import urllib.error

import pytest

from radar import alerts


@pytest.fixture
def gh(monkeypatch, tmp_path):
    """Uruchamia main() i zwraca listę zapisów (POST/PATCH) do API."""
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    monkeypatch.setenv("GITHUB_REPOSITORY", "o/r")
    monkeypatch.setenv("GITHUB_RUN_ID", "77")

    def run(status, issues):
        calls = []

        def api(method, path, token, body=None):
            if method == "GET":
                if isinstance(issues, Exception):
                    raise issues
                return issues
            calls.append((method, path, body))
            return {"number": 5}
        monkeypatch.setattr(alerts, "_api", api)
        f = tmp_path / "status.json"
        f.write_text(status if isinstance(status, str) else json.dumps(status), encoding="utf-8")
        monkeypatch.setattr("sys.argv", ["radar.alerts", "--status", str(f), "--fails", "6"])
        assert alerts.main() == 0
        return calls
    return run


def _issue(sid, n, login="github-actions[bot]", **kw):
    return {"title": alerts.PREFIX + sid, "number": n, "user": {"login": login}, **kw}


def test_opens_and_closes(gh):
    calls = gh({"zts": {"ok": False, "fails": 6, "type": "rss", "error": "503"}, "sekurak": {"ok": True, "fails": 0}},
               [_issue("sekurak", 9)])
    assert [(m, p) for m, p, _ in calls] == [
        ("POST", "/repos/o/r/issues"), ("POST", "/repos/o/r/issues/9/comments"), ("PATCH", "/repos/o/r/issues/9")]
    assert calls[0][2]["title"] == alerts.PREFIX + "zts" and "/actions/runs/77" in calls[0][2]["body"]
    assert calls[2][2]["state"] == "closed"


def test_known_problem_is_not_reported_twice(gh):
    assert gh({"zts": {"ok": False, "fails": 60}}, [_issue("zts", 3)]) == []


def test_foreign_issues_and_prs_are_left_alone(gh):
    # ktoś obcy zakłada issue z naszym prefiksem: nie zamykamy go i nie komentujemy
    assert gh({}, [_issue("zts", 3, login="ktos"), _issue("zts", 4, pull_request={})]) == []


def test_bad_status_file_and_api_error_do_not_break_workflow(gh, capsys):
    assert gh("{zepsuty", []) == []
    assert gh({"zts": {"ok": False, "fails": 6}}, urllib.error.URLError("brak sieci")) == []
    assert capsys.readouterr().out.count("::warning::") == 2


def test_no_token_no_requests(gh, monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN")
    assert gh({"zts": {"ok": False, "fails": 6}}, []) == []

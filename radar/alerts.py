"""Alarm o padniętym źródle: issue na GitHubie, gdy źródło nie działa N przebiegów z rzędu,
i automatyczne zamknięcie, gdy znowu działa.

Uruchamiane w osobnym jobie workflow (tylko `issues: write`, bez danych z internetu poza
data/status.json z repo). Tylko biblioteka standardowa — job nie instaluje żadnych paczek.

  python -m radar.alerts --status data/status.json --fails 6

Bezpieczeństwo: tekst błędu pochodzi z cudzych serwerów (np. komunikat HTTP), więc w treści
issue ląduje tylko w bloku kodu (bez backticków, przycięty) — żadnych @wzmianek ani linków
w Markdownie. Tytuł składamy wyłącznie z id źródła z config.yaml.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

PREFIX = "[radar] Źródło nie działa: "
_ID = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,62}$")


def _api(method: str, path: str, token: str, body: dict | None = None):
    req = urllib.request.Request(
        "https://api.github.com" + path, method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                 "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "pl-breach-radar-alerts"})
    # adres zaczyna się stałym https://api.github.com, więc file:/ itp. nie wchodzi w grę
    with urllib.request.urlopen(req, timeout=30) as r:  # noqa: S310  # nosec B310
        data = r.read()
    return json.loads(data) if data else None


def safe_block(text: str, limit: int = 400) -> str:
    text = re.sub(r"[`\x00-\x08\x0b-\x1f\x7f]", "'", str(text or ""))[:limit]
    return "```text\n" + text + "\n```"


EMPTY_RUNS = 24     # ok. dobę pusty kanał: serwis zwykle zmienił adres RSS


def _empty(s: dict) -> bool:
    return int(s.get("empty") or 0) >= EMPTY_RUNS


def plan(status: dict, open_issues: dict[str, int], fails: int) -> tuple[list[str], list[str]]:
    """(do_otwarcia, do_zamknięcia) — czysta logika, testowalna bez sieci."""
    down = {sid for sid, s in status.items()
            if _ID.match(sid) and (_empty(s) if s.get("ok") else int(s.get("fails") or 0) >= fails)}
    to_open = sorted(down - set(open_issues))
    to_close = sorted(sid for sid in open_issues if sid not in down)
    return to_open, to_close


def body_for(sid: str, s: dict, run_url: str) -> str:
    if s.get("ok"):
        return (f"Źródło **{sid}** odpowiada, ale jego kanał jest pusty od **{int(s.get('empty') or 0)}** przebiegów "
                f"z rzędu (liczone przed filtrem).\n\n" + (f"- przebieg: {run_url}\n\n" if run_url else "")
                + "Co zrobić: sprawdź w przeglądarce adres z `config.yaml`; serwis mógł zmienić adres RSS. "
                  "To issue zamknie się samo, gdy w kanale znowu coś będzie.\n")
    return (f"Źródło **{sid}** nie odpowiada od **{int(s.get('fails') or 0)}** przebiegów z rzędu.\n\n"
            f"- typ: `{re.sub(r'[^a-z_]', '', str(s.get('type', '')))}`\n"
            f"- ostatnio OK: `{re.sub(r'[^0-9T:+-]', '', str(s.get('last_ok') or 'nigdy'))}`\n"
            + (f"- przebieg: {run_url}\n" if run_url else "")
            + "\nOstatni błąd (tekst z serwera źródła):\n\n" + safe_block(s.get("error"))
            + "\n\nCo zrobić: sprawdź adres w `config.yaml`; jeśli źródło zniknęło, ustaw `enabled: false`. "
              "To issue zamknie się samo, gdy źródło znowu zadziała.\n")


def main() -> int:
    p = argparse.ArgumentParser(prog="radar.alerts")
    p.add_argument("--status", default="data/status.json")
    p.add_argument("--fails", type=int, default=6)
    a = p.parse_args()
    token, repo = os.getenv("GITHUB_TOKEN", ""), os.getenv("GITHUB_REPOSITORY", "")
    if not token or not re.match(r"^[\w.-]+/[\w.-]+$", repo):
        print("brak GITHUB_TOKEN / GITHUB_REPOSITORY — pomijam")
        return 0
    try:
        status = json.loads(Path(a.status).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        print(f"::warning::nie mogę odczytać {a.status}: {e}")
        return 0
    run_url = ""
    if os.getenv("GITHUB_RUN_ID", "").isdigit():
        run_url = f"https://github.com/{repo}/actions/runs/{os.environ['GITHUB_RUN_ID']}"
    try:
        issues = _api("GET", f"/repos/{repo}/issues?state=open&per_page=100", token) or []
        mine = {i["title"][len(PREFIX):].strip(): i["number"] for i in issues
                if "pull_request" not in i and i.get("title", "").startswith(PREFIX)
                and i.get("user", {}).get("login") == "github-actions[bot]"}
        to_open, to_close = plan(status, mine, a.fails)
        for sid in to_open:
            n = _api("POST", f"/repos/{repo}/issues", token,
                     {"title": PREFIX + sid, "body": body_for(sid, status[sid], run_url)})["number"]
            print(f"otwarte #{n}: {sid}")
        for sid in to_close:
            n = mine[sid]
            _api("POST", f"/repos/{repo}/issues/{n}/comments", token,
                 {"body": "Źródło znowu działa (albo zostało wyłączone) — zamykam automatycznie."})
            _api("PATCH", f"/repos/{repo}/issues/{n}", token, {"state": "closed", "state_reason": "completed"})
            print(f"zamknięte #{n}: {sid}")
    except (urllib.error.URLError, KeyError, ValueError) as e:
        print(f"::warning::alerty: {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

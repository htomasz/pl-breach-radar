"""Zgłoszenie z GitHuba (issue) → plik w reported/. Uruchamia je .github/workflows/zgloszenie.yml po etykiecie „przyjęte”.

  python -m radar.intake --out nowe

Treść issue pisze obca osoba, dlatego:
- z issue bierzemy tylko znane pola, każde w jednej linii „pole: wartość JSON” (bez parsera YAML), i układamy plik od nowa,
- nazwę pliku składa ten moduł: data, uproszczona nazwa firmy i numer issue,
- liczy się tylko treść, którą opiekun widział: po poprawce autora zgłoszenie jest odrzucane,
- komunikaty o błędach nie powtarzają treści zgłoszenia, bo trafiają do publicznego komentarza.
Ten kod nie ma prawa zapisu do repo; gotowy plik zapisuje osobny job.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
import urllib.error
from datetime import date, datetime
from pathlib import Path

from .alerts import _api
from .companies import slug
from .models import clean_chars, safe_url
from .sources import load_reported, pii_findings
from .weekly import PL

TEXT = {"title": 200, "time": 5, "source": 80, "url": 500, "summary": 500}     # pole → najwyżej tyle znaków
FIELDS = ("title", "date", "time", "source", "url", "summary", "data_leaked")
MAX_BODY = 8000
_BLOCK = re.compile(r"\s*### [^\n]{1,80}\n+```yaml\n(.*?)\n```\s*", re.S)      # tak GitHub zapisuje pole z formularza issue
_LINE = re.compile(r"([a-z_]+): (.+)")
_EDITED = """query($owner: String!, $name: String!, $number: Int!) {
  repository(owner: $owner, name: $name) { issue(number: $number) { body lastEditedAt editor { login } } } }"""


class Rejected(ValueError):
    """Powód odrzucenia: stały tekst po polsku, bez treści zgłoszenia."""


def parse(body: str) -> dict:
    body = (body or "").replace("\r\n", "\n")
    m = _BLOCK.fullmatch(body) if len(body) <= MAX_BODY else None
    if not m:
        raise Rejected("treść nie ma układu z formularza na stronie")
    out: dict = {}
    for n, line in enumerate(m.group(1).split("\n"), 1):
        if not line.strip():
            continue
        f = _LINE.fullmatch(line.rstrip())
        if not f or f.group(1) not in FIELDS or f.group(1) in out:
            raise Rejected(f"linia {n} nie jest polem z formularza")
        key, raw = f.groups()
        try:
            out[key] = raw if key == "date" else json.loads(raw)
        except (ValueError, RecursionError):
            raise Rejected(f"pole {key} ma zły zapis (tekst musi być w cudzysłowie)") from None
    return out


def check(d: dict, today: date) -> dict:
    """Te same pola, sprawdzone i oczyszczone."""
    out: dict = {}
    for key, limit in TEXT.items():
        v = d.get(key, "")
        if not isinstance(v, str) or len(v) > limit:
            raise Rejected(f"pole {key} musi być tekstem do {limit} znaków")
        out[key] = " ".join(clean_chars(v).split())
    if not re.search(r"\w", out["title"]):
        raise Rejected("brak nazwy firmy w polu title")
    try:
        day = date.fromisoformat(d.get("date", "")) if re.fullmatch(r"\d{4}-\d\d-\d\d", d.get("date", ""), re.A) else None
    except ValueError:
        day = None
    if day is None or not 0 <= (today - day).days <= 29:
        raise Rejected("data musi mieć format RRRR-MM-DD i być z ostatnich 30 dni")
    out["date"] = day.isoformat()
    if out["url"] and not (out["url"].startswith("https://") and safe_url(out["url"])):
        raise Rejected("link musi być zwykłym adresem https://")
    data = d.get("data_leaked", [])
    if not isinstance(data, list) or len(data) > 15 or not all(isinstance(x, str) and len(x) <= 40 for x in data):
        raise Rejected("pole data_leaked musi być krótką listą rodzajów danych")
    out["data_leaked"] = [" ".join(clean_chars(x).split()) for x in data]
    if pii_findings(out):
        raise Rejected("treść wygląda na zawierającą dane osobowe. Usuń całe to zgłoszenie (Delete issue), "
                       "bo po samej poprawce stara treść zostaje w historii")
    return out


def dump(d: dict) -> str:
    """Napis JSON jest też poprawnym napisem YAML, więc żadna wartość nie doda własnego pola."""
    return "".join(f"{k}: {d[k] if k == 'date' else json.dumps(d[k], ensure_ascii=False)}\n"
                   for k in FIELDS if d[k] or k == "data_leaked")


def filename(d: dict, number: int) -> str:
    firm = slug(d["title"].split(": ")[0])[:40].strip("-") or "firma"
    return f"{d['date']}-{firm}-{int(number)}.yaml"


def unchanged(payload_body: str, issue: dict, owner: str) -> bool:
    """Czy treść jest tą, którą zatwierdził opiekun: nikt jej nie poprawiał albo ostatnia poprawka jest opiekuna."""
    if (issue.get("body") or "").replace("\r\n", "\n") != (payload_body or "").replace("\r\n", "\n"):
        return False
    editor = (issue.get("editor") or {}).get("login")
    return issue.get("lastEditedAt") is None or (bool(editor) and editor.lower() == owner.lower())


def build(event: dict, issue: dict, today: date) -> tuple[str, str]:
    """(nazwa pliku, treść) albo Rejected."""
    body = event["issue"]["body"]
    if not unchanged(body, issue, event["repository"]["owner"]["login"]):
        raise Rejected("autor zmienił treść po wysłaniu. Przeczytaj ją jeszcze raz, zapisz własną drobną poprawkę "
                       "(np. usuń kropkę) i dodaj etykietę ponownie")
    d = check(parse(body), today)
    name, text = filename(d, event["issue"]["number"]), dump(d)
    with tempfile.TemporaryDirectory() as tmp:         # ostatnie sprawdzenie: tak samo przeczyta to radar
        folder = Path(tmp) / "reported"
        folder.mkdir()
        (folder / name).write_text(text, encoding="utf-8")
        items, errors = load_reported({"id": "reported", "name": "Zgłoszone", "path": "reported"},
                                      {"retention_days": 60}, Path(tmp))
    if errors or len(items) != 1:
        raise Rejected("plik nie przechodzi kontroli radaru")
    return name, text


def main() -> int:
    p = argparse.ArgumentParser(prog="radar.intake")
    p.add_argument("--out", required=True)
    a = p.parse_args()
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    problem = ""
    try:
        r = _api("POST", "/graphql", os.environ["GITHUB_TOKEN"], {"query": _EDITED, "variables": {
            "owner": event["repository"]["owner"]["login"], "name": event["repository"]["name"],
            "number": event["issue"]["number"]}})
        name, text = build(event, r["data"]["repository"]["issue"], datetime.now(PL).date())
        out = Path(a.out)
        out.mkdir(parents=True, exist_ok=True)
        (out / name).write_text(text, encoding="utf-8")
        print(f"gotowe: {name}")
    except Rejected as e:
        problem = str(e)
    except (urllib.error.URLError, KeyError, TypeError) as e:
        print(f"::error::{type(e).__name__}")
        problem = "GitHub nie odpowiedział. Zdejmij etykietę i dodaj ją jeszcze raz"
    if problem:
        print(f"odrzucone: {problem}")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:       # problem to zawsze nasz stały tekst
        f.write(f"problem={problem}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

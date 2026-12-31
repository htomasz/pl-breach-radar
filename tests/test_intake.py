"""Issue od obcej osoby → plik w reported/: co przechodzi, co nie i kto ma jakie uprawnienia."""
import json
from datetime import date
from pathlib import Path

import pytest
import yaml

from radar import intake

ROOT = Path(__file__).parent.parent
TODAY = date(2026, 12, 22)
GOOD = {"title": '"Pepper.pl: wyciek danych klientów"', "date": "2026-12-21", "source": '"e-mail od firmy"', "url": '""',
        "summary": '"Hasła bezpieczne."', "data_leaked": '["PESEL", "e-mail"]'}


def _body(**kw):
    return "### Zgłoszenie\n\n```yaml\n" + "\n".join(f"{k}: {v}" for k, v in {**GOOD, **kw}.items()) + "\n```"


@pytest.fixture(autouse=True)
def _always_fresh(monkeypatch):
    real = intake.load_reported         # daty w testach są stałe, więc bez limitu wieku
    monkeypatch.setattr(intake, "load_reported", lambda s, c, r: real(s, {"retention_days": 100_000}, r))


def _build(body, issue=None, number=12):
    event = {"issue": {"number": number, "body": body}, "repository": {"name": "r", "owner": {"login": "htomasz"}}}
    return intake.build(event, issue or {"body": body, "lastEditedAt": None, "editor": None}, TODAY)


def test_accepted_issue_becomes_a_clean_file():
    name, text = _build(_body().replace("\n", "\r\n"))
    assert name == "2026-12-21-pepper-pl-12.yaml"
    assert yaml.safe_load(text) == {"title": "Pepper.pl: wyciek danych klientów", "date": date(2026, 12, 21),
                                    "source": "e-mail od firmy", "summary": "Hasła bezpieczne.", "data_leaked": ["PESEL", "e-mail"]}


@pytest.mark.parametrize("body", [
    "", "zwykły tekst", _body() + "\ncoś jeszcze", _body(severity="5"), _body(title="bez cudzysłowu"), _body(title="&a [*a]"),
    _body(title='""'), _body(title='["lista"]'), _body(title="[" * 3000), _body(summary=json.dumps("x" * 501)),
    _body(date="2026-12-23"), _body(date="2026-10-01"), _body(date="2026-13-40"), _body(date='"../../x"'),
    _body(url='"javascript:alert(1)"'), _body(url='"http://firma.pl"'), _body(url='"https://abc.onion/"'), _body(time='"99:99"'),
    _body(data_leaked='"PESEL"'), _body(data_leaked='["jan@example.pl"]'), _body(data_leaked="[[]]"),
    _body(summary='"pisz na jan@example.pl"'), _body(summary='"\\u0070esel 44051401359"'),
    _body() + "\n\n" + _body(), _body().replace("date:", "title: \"x\"\ndate:"), _body(title='"a"\ntitle: "b"')])
def test_anything_else_is_rejected_without_repeating_it(body):
    with pytest.raises(intake.Rejected) as e:
        _build(body)
    msg = str(e.value)
    assert "\n" not in msg and "example" not in msg and "4405" not in msg and "onion" not in msg


def test_hostile_text_stays_a_value():
    title = 'Zła"\nseverity: 5\n${{ secrets.X }} $(id) ../../x \u202e\ud800 @htomasz: wyciek'
    name, text = _build(_body(title=json.dumps(title)))
    d = yaml.safe_load(text)
    assert "severity" not in d and text.count("\n") == 5 and "\u202e" not in text
    assert name.startswith("2026-12-21-zla-severity-12.") and "/" not in name and ".." not in name and "$" not in name


def test_only_the_text_the_owner_saw_is_accepted():
    body, edited = _body(), "2026-12-22T10:00:00Z"
    assert _build(body, {"body": body, "lastEditedAt": edited, "editor": {"login": "htomasz"}})
    for issue in ({"body": body, "lastEditedAt": edited, "editor": {"login": "autor"}}, {"body": body, "lastEditedAt": edited, "editor": None},
                  {"body": body + " ", "lastEditedAt": None}):
        with pytest.raises(intake.Rejected, match="autor zmienił"):
            _build(body, issue)


def test_main_writes_file_or_reason(tmp_path, monkeypatch):
    body = _body(date=intake.datetime.now(intake.PL).date().isoformat(), time='"00:00"')
    (tmp_path / "e.json").write_text(json.dumps(
        {"issue": {"number": 3, "body": body}, "repository": {"name": "r", "owner": {"login": "o"}}}), encoding="utf-8")
    for k, v in {"GITHUB_EVENT_PATH": tmp_path / "e.json", "GITHUB_OUTPUT": tmp_path / "out", "GITHUB_TOKEN": "t"}.items():
        monkeypatch.setenv(k, str(v))
    monkeypatch.setattr("sys.argv", ["x", "--out", str(tmp_path / "nowe")])
    for now, problem in ((None, ""), ("2026-12-22T10:00:00Z", "autor zmienił")):
        monkeypatch.setattr(intake, "_api", lambda *a, now=now: {"data": {"repository": {"issue": {
            "body": body, "lastEditedAt": now, "editor": {"login": "autor"}}}}})
        assert intake.main() == 0
        assert (tmp_path / "out").read_text(encoding="utf-8").splitlines()[-1].startswith(f"problem={problem}")
    assert len(list((tmp_path / "nowe").iterdir())) == 1
    monkeypatch.setattr(intake, "_api", lambda *a: {"data": None})
    intake.main()
    assert "GitHub nie odpowiedział" in (tmp_path / "out").read_text(encoding="utf-8")


def test_workflow_permissions_and_no_foreign_text_in_shell():
    text = (ROOT / ".github/workflows/zgloszenie.yml").read_text(encoding="utf-8")
    w = yaml.safe_load(text)
    jobs = w["jobs"]
    assert w["permissions"] == {} and "secrets." not in text
    assert "github.event.sender.id == github.event.repository.owner.id" in jobs["check"]["if"]
    assert {n: j["permissions"] for n, j in jobs.items()} == {
        "check": {"contents": "read", "issues": "read"}, "save": {"contents": "write"},
        "publish": {"actions": "write"}, "reply": {"issues": "write"}}
    assert "python" not in str(jobs["save"])
    assert not any("${{" in s.get("run", "") for j in jobs.values() for s in j["steps"])
    assert jobs["publish"]["needs"] == "save" and "github.event" not in str(jobs["publish"])
    assert "workflow_dispatch" in (ROOT / ".github/workflows/radar.yml").read_text(encoding="utf-8")
    assert "issue.body" not in text and "issue.title" not in text


def test_example_from_instructions_is_accepted():
    text = (ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
    example = text.split("```yaml\n")[1].split("\n```")[0]
    day = date.fromisoformat(example.split("date: ")[1][:10])
    d = intake.check(intake.parse(f"### Zgłoszenie\n\n```yaml\n{example}\n```"), day)
    assert d["title"].startswith("Nazwa firmy: ") and d["data_leaked"] == ["e-mail", "hash hasła"]


def test_form_opens_the_template_that_exists():
    from radar import report
    tpl = yaml.safe_load((ROOT / ".github/ISSUE_TEMPLATE" / report.NEW_ISSUE.split("template=")[1]).read_text(encoding="utf-8"))
    field = tpl["body"][-1]
    assert field["id"] == "wpis" and field["attributes"]["render"] == "yaml" and field["attributes"]["label"] == "Zgłoszenie"

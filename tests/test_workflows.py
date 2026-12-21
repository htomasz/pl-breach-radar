"""Podział uprawnień w radar.yml: kto czyta internet i ma sekrety, ten nie zapisuje do repo."""
from pathlib import Path

import yaml

JOBS = yaml.safe_load((Path(__file__).parent.parent / ".github/workflows/radar.yml").read_text(encoding="utf-8"))["jobs"]


def test_only_save_job_can_write_to_repo_and_it_has_no_secrets():
    writers = [n for n, j in JOBS.items() if (j.get("permissions") or {}).get("contents") == "write"]
    assert writers == ["save"]
    assert "secrets." not in str(JOBS["save"]) and "python" not in str(JOBS["save"])


def test_only_run_job_sees_secrets():
    assert [n for n, j in JOBS.items() if "secrets." in str(j)] == ["run"]
    assert set(JOBS["run"]["permissions"].values()) == {"read"}

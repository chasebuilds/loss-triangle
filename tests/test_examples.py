"""The committed examples are exactly what the generator writes, byte for byte."""

import csv
import json
from pathlib import Path

import pytest

from loss_triangle.cli import main
from loss_triangle.demo import PLANTED

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / "examples" / "demo"
COMMITTED = sorted(p.relative_to(EX).as_posix() for p in EX.rglob("*") if p.is_file())
CLAIMS = str(EX / "claims.csv")
PREMIUM = ["--premium", str(EX / "earned_premium.csv")]


def test_expected_files_are_committed():
    assert COMMITTED == ["claims.csv", "earned_premium.csv", "out/issues.csv",
                         "out/report.html", "out/report.json", "out/report.txt",
                         "out/summary.csv", "policy.toml", "true_ultimate.csv"]


@pytest.fixture(scope="module")
def fresh(tmp_path_factory):
    d = tmp_path_factory.mktemp("fresh") / "demo"
    assert main(["demo", str(d)]) == 0
    return d


@pytest.mark.parametrize("name", COMMITTED)
def test_committed_file_matches_regenerated_bytes(fresh, name):
    assert (EX / name).read_bytes() == (fresh / name).read_bytes()


@pytest.mark.parametrize("name", COMMITTED)
def test_committed_files_are_lf_and_end_with_newline(name):
    data = (EX / name).read_bytes()
    assert b"\r" not in data and data.endswith(b"\n")


def test_docs_report_is_the_demo_report():
    assert (ROOT / "docs" / "example-report.html").read_bytes() == (
        EX / "out" / "report.html").read_bytes()


def test_report_json_matches_planted():
    data = json.loads((EX / "out" / "report.json").read_text(encoding="utf-8"))
    assert data["totals"]["issues"] == sum(PLANTED.values())
    assert {r: v["count"] for r, v in data["rules"].items()} == PLANTED
    assert data["tool"] == "loss-triangle" and "synthetic" in data["note"]


def test_issues_csv_lists_every_finding():
    with (EX / "out" / "issues.csv").open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == sum(PLANTED.values())
    assert {r["rule"] for r in rows} == {f"LT{n:03d}" for n in range(1, 13)}


def test_policy_example_is_the_built_in_policy():
    from loss_triangle.policy import POLICY_TOML

    assert (EX / "policy.toml").read_text(encoding="utf-8") == POLICY_TOML


def test_check_on_committed_inputs(capsys):
    assert main(["check", CLAIMS, "--policy", str(EX / "policy.toml")]) == 1
    assert capsys.readouterr().out == (EX / "out" / "issues.csv").read_text(encoding="utf-8")


@pytest.mark.parametrize("fmt,name", [("text", "report.txt"), ("json", "report.json"),
                                      ("csv", "summary.csv"), ("html", "report.html")])
def test_report_on_committed_inputs_matches(capsys, fmt, name):
    assert main(["report", CLAIMS, *PREMIUM, "--format", fmt]) == 0
    assert capsys.readouterr().out == (EX / "out" / name).read_text(encoding="utf-8")

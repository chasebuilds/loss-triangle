"""The command line."""

import csv
import io
import json

import pytest
from test_analysis import BOOK

from loss_triangle import __version__
from loss_triangle.cli import main
from loss_triangle.model import CLAIM_COLUMNS
from loss_triangle.policy import POLICY_TOML

AS_OF = ["--as-of", "2020-12-31"]


@pytest.fixture
def claims(tmp_path):
    f = tmp_path / "claims.csv"
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=CLAIM_COLUMNS, lineterminator="\n")
    w.writeheader()
    w.writerows(BOOK)
    w.writerow({**BOOK[0], "line_of_business": "marine"})
    f.write_text(buf.getvalue(), encoding="utf-8")
    return f


@pytest.fixture
def premium(tmp_path):
    f = tmp_path / "prem.csv"
    rows = "".join(f"{lob},{y},10000\n" for lob in ("auto_liability", "property")
                   for y in range(2016, 2021))
    f.write_text("line_of_business,origin,earned_premium\n" + rows, encoding="utf-8")
    return f


def test_version(capsys):
    with pytest.raises(SystemExit):
        main(["--version"])
    assert __version__ in capsys.readouterr().out


def test_rules(capsys):
    assert main(["rules"]) == 0
    out = capsys.readouterr().out
    assert out.count("\n") == 12 and "LT012" in out


def test_policy_prints_the_built_in(capsys, tmp_path):
    assert main(["policy"]) == 0
    assert capsys.readouterr().out == POLICY_TOML
    assert main(["policy", "-o", str(tmp_path / "p.toml")]) == 0
    assert (tmp_path / "p.toml").read_text(encoding="utf-8") == POLICY_TOML


def test_check_exits_1_on_errors(claims, capsys):
    assert main(["check", str(claims), *AS_OF]) == 1
    rows = list(csv.DictReader(io.StringIO(capsys.readouterr().out)))
    assert [r["rule"] for r in rows] == ["LT003"]


def test_check_rule_filter(claims, capsys):
    assert main(["check", str(claims), "--rule", "lt001", *AS_OF]) == 0
    assert capsys.readouterr().out.count("\n") == 1


def test_check_unknown_rule(claims, capsys):
    assert main(["check", str(claims), "--rule", "LT099"]) == 2
    assert "unknown rule" in capsys.readouterr().err


JSON_START = "{" + chr(10) + ' "tool"'


@pytest.mark.parametrize("fmt,probe", [("text", "loss-triangle"), ("json", JSON_START),
                                       ("csv", "segment,origin"), ("html", "<!doctype html>")])
def test_report_formats(claims, premium, capsys, fmt, probe):
    assert main(["report", str(claims), "--premium", str(premium), "--format", fmt, *AS_OF]) == 0
    assert capsys.readouterr().out.startswith(probe)


def test_report_to_file(claims, tmp_path):
    out = tmp_path / "r.json"
    assert main(["report", str(claims), "--format", "json", "-o", str(out), *AS_OF]) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["totals"]["issues"] == 1


def test_as_of_flags_future(claims, capsys):
    assert main(["check", str(claims), "--as-of", "2019-12-31"]) == 1
    assert "LT006" in capsys.readouterr().out


def test_bad_as_of(claims, capsys):
    assert main(["report", str(claims), "--as-of", "2019-02-30"]) == 2
    assert "--as-of" in capsys.readouterr().err


def test_bad_policy(claims, tmp_path, capsys):
    p = tmp_path / "p.toml"
    p.write_text(POLICY_TOML.replace('average = "volume"', 'average = "x"'), encoding="utf-8")
    assert main(["report", str(claims), "--policy", str(p)]) == 2
    assert "factors.average" in capsys.readouterr().err


def test_missing_file(tmp_path, capsys):
    assert main(["report", str(tmp_path / "none.csv")]) == 2
    assert "cannot read" in capsys.readouterr().err


def test_nothing_survives(tmp_path, capsys):
    f = tmp_path / "c.csv"
    f.write_text(",".join(CLAIM_COLUMNS) + "\nX,marine,2020-01-01,2020-01-01,2020-01-01,0,0,"
                 "open\n", encoding="utf-8")
    assert main(["report", str(f)]) == 2
    assert "no transaction survived" in capsys.readouterr().err


@pytest.mark.parametrize("kind", ["paid", "incurred", "reported", "closed"])
def test_triangle_command(claims, capsys, kind):
    assert main(["triangle", str(claims), "--kind", kind, *AS_OF]) == 0
    rows = list(csv.reader(io.StringIO(capsys.readouterr().out)))
    assert rows[0] == ["origin", "12", "24", "36", "48", "60"] and len(rows) == 6


def test_triangle_incremental_and_line(claims, capsys):
    assert main(["triangle", str(claims), "--line", "property", "--incremental", *AS_OF]) == 0
    rows = list(csv.reader(io.StringIO(capsys.readouterr().out)))
    assert rows[1][1] == "2400.00" and rows[-1][1:] == ["2400.00"]


def test_triangle_unknown_line(claims, capsys):
    assert main(["triangle", str(claims), "--line", "marine", *AS_OF]) == 2
    assert "unknown line" in capsys.readouterr().err


def test_demo_inputs_only(tmp_path, capsys):
    assert main(["demo", str(tmp_path / "d"), "--inputs-only"]) == 0
    assert sorted(p.name for p in (tmp_path / "d").iterdir()) == [
        "claims.csv", "earned_premium.csv", "policy.toml", "true_ultimate.csv"]


def test_module_entry_point():
    import subprocess
    import sys

    r = subprocess.run([sys.executable, "-m", "loss_triangle", "rules"], capture_output=True,
                       text=True, check=False)
    assert r.returncode == 0 and "LT001" in r.stdout

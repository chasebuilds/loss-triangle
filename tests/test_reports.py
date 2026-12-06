"""Text, JSON and CSV outputs."""

import csv
import io
import json

import pytest
from helpers import row, run
from test_analysis import BOOK, PREMIUM

from loss_triangle.diagnostics import AvE
from loss_triangle.reports import (
    NOTE,
    SUMMARY_COLUMNS,
    issues_csv,
    material,
    rule_counts,
    seg_summary,
    story_lines,
    summary_csv,
    to_json,
    to_text,
    totals,
)
from loss_triangle.rules import RULES

AN = run(BOOK + [row("X1", lob="marine")], premium=PREMIUM)


def test_note_wording():
    assert "All data synthetic" in NOTE and "not an actuarial opinion" in NOTE
    assert "not a reserve recommendation" in NOTE and "Modeled on" in NOTE


def test_totals():
    t = totals(AN)
    assert t["rows"] == len(BOOK) + 1 and t["counted"] == len(BOOK)
    assert t["issues"] == 1 and t["errors"] == 1 and t["warnings"] == 0
    assert t["first_origin"] == "2016" and t["last_origin"] == "2020" and t["premium"]


def test_rule_counts_cover_every_rule():
    c = rule_counts(AN)
    assert list(c) == list(RULES) and c["LT003"] == 1 and sum(c.values()) == 1


def test_seg_summary_keys():
    sm = seg_summary(AN.segments["all"])
    for k in ("paid", "incurred", "case", "cl_paid_unpaid", "cl_incurred_ibnr", "mack_paid_se",
              "bf_incurred_ultimate", "cc_incurred_ultimate", "boot_mean",
              "boot_percentiles", "ibnr_percentiles", "premium"):
        assert k in sm, k
    assert sm["case"] == pytest.approx(sm["incurred"] - sm["paid"])
    assert sm["ibnr_percentiles"][95] == pytest.approx(sm["boot_percentiles"][95] - sm["case"])


@pytest.fixture(scope="module")
def data():
    return json.loads(to_json(AN))


def test_json_top_level(data):
    assert data["tool"] == "loss-triangle" and data["note"] == NOTE
    assert set(data) == {"tool", "version", "note", "policy", "totals", "story", "rules",
                         "segments", "issues"}
    assert data["rules"]["LT003"]["count"] == 1 and len(data["issues"]) == 1


@pytest.mark.parametrize("key", ["label", "origins", "ages", "summary", "triangles", "factors",
                                 "projections", "premium", "apriori_loss_ratio", "cape_cod_elr",
                                 "mack", "bootstrap", "diagnostics"])
def test_json_segment_keys(data, key):
    assert key in data["segments"]["all"]


def test_json_projection_methods(data):
    proj = data["segments"]["auto_liability"]["projections"]
    assert set(proj["incurred"]) == {"Chain-ladder", "Bornhuetter-Ferguson", "Cape Cod"}


def test_json_triangles_match(data):
    s = AN.segments["property"]
    assert data["segments"]["property"]["triangles"]["paid"] == s.tri["paid"].rows


def test_json_is_deterministic():
    assert to_json(AN) == to_json(AN)


def test_issues_csv():
    rows = list(csv.DictReader(io.StringIO(issues_csv(AN))))
    assert len(rows) == 1 and rows[0]["rule"] == "LT003" and rows[0]["claim_id"] == "X1"


def test_summary_csv_shape():
    rows = list(csv.DictReader(io.StringIO(summary_csv(AN))))
    assert list(rows[0]) == list(SUMMARY_COLUMNS)
    assert len(rows) == 3 * 6 and {r["segment"] for r in rows} == {"auto_liability",
                                                                  "property", "all"}
    tot = [r for r in rows if r["origin"] == "total" and r["segment"] == "all"][0]
    assert float(tot["paid"]) == pytest.approx(AN.segments["all"].tri["paid"].latest()[0] +
                                               sum(AN.segments["all"].tri["paid"].latest()[1:]))


def test_summary_csv_blank_without_premium():
    a = run(BOOK)
    rows = list(csv.DictReader(io.StringIO(summary_csv(a))))
    assert all(r["bf_incurred_ultimate"] == "" for r in rows)


def test_text_report_sections():
    t = to_text(AN)
    for s in ("loss-triangle", NOTE, "Summary (Mack on the paid triangle)",
              "ODP bootstrap of unpaid claims", "== Auto liability ==", "Calendar-year test",
              "Data-quality rules", "LT003"):
        assert s in t, s
    assert t.endswith("\n") and "\r" not in t


def test_material_rule():
    assert material(AvE("a", 12, 24, 1000.0, 100.0, 120.0), 10)
    assert not material(AvE("a", 12, 24, 1000.0, 100.0, 105.0), 10)
    assert not material(AvE("a", 12, 24, 100000.0, 1.0, 3.0), 10)


def test_story_lines_are_strings():
    assert all(isinstance(x, str) and x.endswith(".") for x in story_lines(AN))

"""README claims are backed by real output: demo numbers, links, counts, rule table."""

import re
import subprocess
import sys
from pathlib import Path

import pytest
from test_demo import AN, COUNTS, DATA, FILES, truth

from loss_triangle.analysis import ALL
from loss_triangle.demo import PLANTED, SPIKE, SPIKE_YEAR
from loss_triangle.diagnostics import group_means
from loss_triangle.reference import TOTAL_RESERVE, TOTAL_SE, checks
from loss_triangle.reports import reporting_story, seg_summary, totals
from loss_triangle.rules import RULES

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text(encoding="utf-8")
FLAT = " ".join(README.split())
STATED_TESTS = 1000
T = totals(AN)
A = seg_summary(AN.segments[ALL])
GL = AN.segments["general_liability"]


def n0(v):
    return f"{v:,.0f}"


def test_first_line():
    assert README.splitlines()[0] == "# loss-triangle"


def test_badge_line_is_second_block():
    badge = README.split("\n\n")[1]
    assert badge.startswith("[![ci](https://github.com/chasebuilds/loss-triangle/actions/"
                            "workflows/ci.yml/badge.svg)](https://github.com/chasebuilds/"
                            "loss-triangle/actions)")
    assert "python-3.11%2B-blue" in badge and "license-MIT-green" in badge


def test_top_section_order():
    order = ["**Who it's for:**", "**All data in this repository is synthetic.**",
             "**Not an actuarial opinion, and not a reserve recommendation.**",
             "![Overview of the loss-triangle report, light theme](docs/overview-light.png)",
             "![Bootstrap distribution and Mack standard errors, dark theme]"
             "(docs/variability-dark.png)",
             "[Live example report](https://chasebuilds.github.io/loss-triangle/"
             "example-report.html)", "## What it answers"]
    at_ = [README.index(s) for s in order]
    assert at_ == sorted(at_)


@pytest.mark.parametrize("name", ["overview-light.png", "variability-dark.png"])
def test_screenshots_exist_and_are_png(name):
    data = (ROOT / "docs" / name).read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) > 20_000


def test_feed_claims():
    assert f"{T['rows']:,} transaction rows leave {T['counted']:,} counted on " \
        f"{T['claims']:,} claims; {T['issues']} findings ({T['errors']} error, " \
        f"{T['warnings']} warning)" in FLAT


def test_every_rule_fires_exactly_planted():
    assert dict(COUNTS) == PLANTED


def test_unpaid_claims():
    assert f"{n0(A['paid'])} is paid and {n0(A['case'])} sits in case reserves" in FLAT
    assert f"Paid chain-ladder puts unpaid at {n0(A['cl_paid_unpaid'])}" in FLAT
    assert f"incurred chain-ladder puts IBNR at {n0(A['cl_incurred_ibnr'])}" in FLAT
    assert f"paid triangle is {n0(A['mack_paid_se'])} (CV {100 * A['mack_paid_cv']:.1f}%)" \
        in FLAT


def test_bootstrap_claims():
    p, i = A["boot_percentiles"], A["ibnr_percentiles"]
    assert f"unpaid of {n0(p[50])} at the median, {n0(p[75])} at P75, {n0(p[95])} at P95 and " \
        f"{n0(p[99])} at P99" in FLAT
    assert f"IBNR of {n0(i[50])} at the median and {n0(i[95])} at P95" in FLAT
    assert f"({AN.policy.boot_n:,} iterations, seeded)" in FLAT


def test_spike_claims():
    assert f"Every payment in calendar {SPIKE_YEAR} is {round(100 * (SPIKE - 1))}% larger" \
        in FLAT
    means = dict((g, m) for g, m, _ in group_means(AN.segments[ALL].residuals, "calendar"))
    assert f"average {means[str(SPIKE_YEAR)]:+.2f} in calendar {SPIKE_YEAR}" in FLAT
    d = {x.label: x for x in AN.segments[ALL].caltest["paid"].diagonals}[str(SPIKE_YEAR + 1)]
    assert f"out of {SPIKE_YEAR} run {d.large} large to {d.small} small" in FLAT
    ct = AN.segments[ALL].caltest["paid"]
    assert not ct.rejects
    assert f"(Z = {ct.z}, interval {ct.low:.1f} to {ct.high:.1f})" in FLAT


def test_reporting_story_verbatim():
    (line,) = reporting_story(AN)
    assert line in FLAT


def test_method_claims():
    cl, bf, cc = (GL.cl["incurred"].ultimate[-1], GL.bf["incurred"].ultimate[-1],
                  GL.cc["incurred"].ultimate[-1])
    t = truth("general_liability", "2025")
    assert f"incurred chain-ladder gives {n0(cl)}, Bornhuetter-Ferguson {n0(bf)} and Cape Cod " \
        f"{n0(cc)}" in FLAT
    assert f"says {n0(t)}: chain-ladder is {round(100 * (1 - cl / t))}% short" in FLAT
    assert abs(bf - t) < abs(cl - t)


def test_paid_incurred_disagreement_claim():
    sm = seg_summary(GL)
    tot = sum(truth("general_liability", o) for o in AN.origin_labels)
    assert f"paid chain-ladder's unpaid ({n0(sm['cl_paid_unpaid'])}) is less than the case " \
        f"reserves already posted ({n0(sm['case'])})" in FLAT
    assert sm["ibnr_percentiles"][50] < 0
    assert f"the answer key ({n0(tot)}) sits above both" in FLAT
    assert tot > sm["cl_paid_ultimate"] and tot > sm["cl_incurred_ultimate"]


def test_lines_add_up_claim():
    parts = sum(AN.segments[k].cl["paid"].total_unpaid for k in AN.lines)
    assert f"gives unpaid of {n0(A['cl_paid_unpaid'])}; the three lines projected " \
        f"separately give {n0(parts)}" in FLAT


def test_tail_claim():
    assert f"from 24 months gives a tail of {A['tail_paid']:.4f}" in FLAT


def test_validation_claims():
    res = checks()
    assert f"{sum(c.ok for c in res)} of {len(res)} figures match" in FLAT
    assert all(c.ok for c in res)
    assert f"total reserve of {TOTAL_RESERVE:,}" in FLAT and f"error of {TOTAL_SE:,}" in FLAT


def test_demo_scope_line():
    assert f"accident years {T['first_origin']} to {T['last_origin']}, valued " \
        f"{T['valuation']}" in FLAT and T["lines"] == 3


def test_answer_key_is_committed():
    assert "true_ultimate.csv" in README and (ROOT / "examples" / "demo" /
                                              "true_ultimate.csv").exists()
    assert FILES["true_ultimate.csv"].count("\n") == 31 and DATA.has_premium


def test_test_count_is_stated_and_true():
    assert f"{STATED_TESTS:,}+ tests (the suite collects at least {STATED_TESTS:,})" in FLAT
    r = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-p",
                        "no:cacheprovider", str(ROOT / "tests")], capture_output=True, text=True,
                       cwd=ROOT, check=False)
    m = re.search(r"(\d+) tests? collected", r.stdout)
    assert m and int(m.group(1)) >= STATED_TESTS


@pytest.mark.parametrize("rid", list(RULES))
def test_rule_table_matches_rules(rid):
    m = re.search(rf"\| {rid} \| (\w+) \| (.+?) \|", README)
    assert m and m.group(1) == RULES[rid].severity and m.group(2) == RULES[rid].title


def test_rule_range_stated():
    assert "`LT001` to `LT012`" in FLAT


@pytest.mark.parametrize("cmd", ["demo", "validate", "check", "report", "triangle", "policy",
                                 "rules"])
def test_quickstart_commands_exist(cmd):
    assert f"loss-triangle {cmd}" in README


def test_readme_input_columns_match_the_loader():
    from loss_triangle.model import CLAIM_COLUMNS, PREMIUM_COLUMNS, STATUSES

    section = README.split("## Input")[1].split("## Definitions")[0]
    for col in (*CLAIM_COLUMNS, *PREMIUM_COLUMNS, *STATUSES):
        assert col in section, col


def test_readme_names_every_average_and_tail():
    from loss_triangle.policy import AVERAGES, TAILS

    for a in AVERAGES:
        assert f"`{a}`" in README
    for t in TAILS:
        assert t in README


@pytest.mark.parametrize("term", ["origin period", "age", "incurred", "link ratio",
                                  "volume-weighted", "medial", "excluded diagonal",
                                  "tail factor", "CDF", "chain-ladder", "Bornhuetter-Ferguson",
                                  "Cape Cod", "unpaid, IBNR", "Mack standard error",
                                  "ODP bootstrap", "percentile", "residual",
                                  "calendar-year test", "actual vs expected"])
def test_definitions_table_has_term(term):
    assert f"| {term} |" in README


@pytest.mark.parametrize("key", ["tail_fit_from", "ave_tolerance_pct", "latest_n"])
def test_definitions_name_real_policy_keys(key):
    from loss_triangle.policy import POLICY_TOML

    assert key in README and f"{key} =" in POLICY_TOML


def test_definitions_name_the_percentile_method():
    assert "R type 7" in README and "PERCENTILE.INC" in README


@pytest.mark.parametrize("cite", ["G. C. Taylor and F. R. Ashe (1983)", "Journal of Econometrics",
                                  "T. Mack (1993)", "ASTIN Bulletin 23(2), 213-225",
                                  "T. Mack (1994)", "England and R. J. Verrall (2002)"])
def test_sources_cited(cite):
    assert cite in FLAT


def test_scope_wording():
    for s in ("modeled on standard reserving methods", "not an actuarial opinion",
              "not a reserve recommendation", "All data in this repository is synthetic",
              "illustrative examples"):
        assert s.lower() in FLAT.lower(), s


def test_related_repos_line():
    for repo in ("wrvu-prod", "lab-tat", "case-mix"):
        assert f"https://github.com/chasebuilds/{repo}" in README


def test_mack_reserve_claim_and_gap_is_the_tail():
    from loss_triangle.methods import chain_ladder

    assert f"puts the paid reserve at {n0(A['mack_paid_reserve'])}" in FLAT
    s = AN.segments[ALL]
    no_tail = chain_ladder(s.tri["paid"].rows, s.exhibit["paid"].selected, 1.0)
    assert AN.policy.average == "volume" and not AN.policy.excluded_diagonals
    assert no_tail.total_unpaid == pytest.approx(A["mack_paid_reserve"], abs=0.01)

"""The seeded generator: planted faults fire exactly, and the planted stories are there."""

import csv
import io
from collections import Counter

import pytest

from loss_triangle.analysis import ALL, analyze
from loss_triangle.dates import month_index
from loss_triangle.demo import (
    AS_OF,
    LINES,
    PLANTED,
    SEED,
    SLOW_FROM,
    SLOW_LINE,
    SPIKE_YEAR,
    _claims,
    _row,
    demo_inputs,
)
from loss_triangle.diagnostics import group_means
from loss_triangle.loader import load_text, parse_claims
from loss_triangle.policy import default_policy

POLICY = default_policy()
FILES = demo_inputs()
DATA = load_text(FILES["claims.csv"], FILES["earned_premium.csv"], POLICY)
AN = analyze(DATA, POLICY)
COUNTS = Counter(i.rule for i in DATA.issues)
TRUTH = {(r["line_of_business"], r["origin"]): float(r["true_ultimate"])
         for r in csv.DictReader(io.StringIO(FILES["true_ultimate.csv"]))}


def truth(seg, origin):
    if seg == ALL:
        return sum(v for (_, o), v in TRUTH.items() if o == origin)
    return TRUTH[(seg, origin)]


@pytest.mark.parametrize("rule", sorted(PLANTED))
def test_each_rule_fires_exactly_as_planted(rule):
    assert COUNTS[rule] == PLANTED[rule]


def test_nothing_else_fires():
    assert set(COUNTS) == set(PLANTED) and sum(COUNTS.values()) == sum(PLANTED.values()) == 30


def test_clean_claims_alone_have_no_findings():
    import random

    claims = _claims(random.Random(SEED))
    rows = [_row(c, d, p, r, s) for c in claims for d, p, r, s in c.rows if d <= AS_OF]
    assert parse_claims(rows, POLICY)[1] == []


def test_same_seed_same_bytes():
    assert demo_inputs() == FILES


def test_other_seed_differs():
    assert demo_inputs(SEED + 1)["claims.csv"] != FILES["claims.csv"]


def test_no_transaction_after_valuation_except_planted_future_rows():
    late = [r for r in csv.DictReader(io.StringIO(FILES["claims.csv"]))
            if r["transaction_date"] > AS_OF.isoformat()]
    assert len(late) == PLANTED["LT006"]


def test_shape_three_lines_ten_years():
    assert AN.lines == [line.key for line in LINES]
    assert AN.origin_labels == [str(y) for y in range(2016, 2026)]
    assert DATA.valuation == AS_OF and len(TRUTH) == 30


def test_premium_for_every_line_and_year():
    rows = list(csv.DictReader(io.StringIO(FILES["earned_premium.csv"])))
    assert len(rows) == 30 and all(float(r["earned_premium"]) > 0 for r in rows)


@pytest.mark.parametrize("lob", [line.key for line in LINES])
def test_truth_covers_what_was_paid(lob):
    # The true ultimate includes payments after the valuation date, so it is never below
    # paid to date for an origin.
    paid = AN.segments[lob].tri["paid"].latest()
    for i, o in enumerate(AN.origin_labels):
        assert truth(lob, o) >= paid[i] - 25_000  # fault claims add a little


def test_spike_shows_in_calendar_payments():
    by_year = Counter()
    for t in DATA.txns:
        by_year[t.when.year] += t.paid
    neighbors = (by_year[SPIKE_YEAR - 1] + by_year[SPIKE_YEAR + 1]) / 2
    assert by_year[SPIKE_YEAR] > 1.08 * neighbors


def test_spike_is_the_highest_calendar_residual_mean():
    means = group_means(AN.segments[ALL].residuals, "calendar")
    assert max(means, key=lambda g: g[1])[0] == str(SPIKE_YEAR)


def test_ratios_out_of_the_spike_run_small():
    d = {x.label: x for x in AN.segments[ALL].caltest["paid"].diagonals}[str(SPIKE_YEAR + 1)]
    assert d.large == 0 and d.small >= 6


def test_reporting_slowdown_on_the_slow_line_only():
    for line in LINES:
        share = AN.segments[line.key].first_share
        early = [v for v in share[: SLOW_FROM - 2016] if v is not None]
        late = [v for v in share[SLOW_FROM - 2016:] if v is not None]
        avg = sum(early) / len(early)
        if line.key == SLOW_LINE:
            assert all(v < avg - 0.15 for v in late)
        else:
            assert all(v > avg - 0.08 for v in late)


def test_reported_counts_lag_on_the_slow_line():
    rep = AN.segments[SLOW_LINE].tri["reported"].rows
    first = [r[0] / r[-1] for r in rep[:-2]]
    assert first[SLOW_FROM - 2016] < min(first[: SLOW_FROM - 2016]) - 0.1


def test_chain_ladder_understates_the_slow_line_latest_year():
    s = AN.segments[SLOW_LINE]
    t = truth(SLOW_LINE, "2025")
    assert s.cl["incurred"].ultimate[-1] < 0.8 * t
    assert abs(s.bf["incurred"].ultimate[-1] - t) < abs(s.cl["incurred"].ultimate[-1] - t)


@pytest.mark.parametrize("lob", [line.key for line in LINES if line.key != SLOW_LINE])
def test_methods_land_near_truth_on_steady_lines(lob):
    s = AN.segments[lob]
    tot = sum(truth(lob, o) for o in AN.origin_labels)
    assert s.cl["incurred"].total_ultimate == pytest.approx(tot, rel=0.03)


def test_claim_ids_look_synthetic():
    import re

    ids = {t.claim_id for t in DATA.txns}
    assert len(ids) > 8000 and all(re.fullmatch(r"(AL|GL|PR)\d{7}", c) for c in ids)


def test_dates_inside_the_demo_window():
    assert min(month_index(t.accident) for t in DATA.txns) >= 2016 * 12
    assert max(t.when for t in DATA.txns) <= AS_OF


def test_demo_policy_is_the_built_in():
    from loss_triangle.policy import POLICY_TOML

    assert FILES["policy.toml"] == POLICY_TOML

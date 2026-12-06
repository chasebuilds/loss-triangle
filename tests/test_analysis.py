"""The analysis wires every method on every segment and respects the policy."""

from datetime import date

import pytest
from helpers import POLICY, book, dataset, row, run, with_policy

from loss_triangle.analysis import ALL, analyze
from loss_triangle.loader import Dataset

BOOK = book() + book(lob="property", base=400)
PREMIUM = {(lob, y * 12): 10000.0 for lob in ("auto_liability", "property")
           for y in range(2016, 2021)}


@pytest.fixture(scope="module")
def an():
    return run(BOOK, premium=PREMIUM)


def test_segments_are_lines_then_all(an):
    assert list(an.segments) == ["auto_liability", "property", ALL]
    assert an.lines == ["auto_liability", "property"]
    assert an.origin_labels == ["2016", "2017", "2018", "2019", "2020"]


def test_all_segment_is_the_sum_of_lines(an):
    for kind in ("paid", "incurred", "reported", "closed"):
        tot = an.segments[ALL].tri[kind].rows
        parts = [an.segments[k].tri[kind].rows for k in an.lines]
        for i, r in enumerate(tot):
            assert r == pytest.approx([sum(p[i][k] for p in parts) for k in range(len(r))])


def test_known_development(an):
    s = an.segments["auto_liability"]
    assert 1.4 < s.exhibit["paid"].selected[0] < 1.5
    assert s.cl["paid"].ultimate == pytest.approx(
        [x * c for x, c in zip(s.tri["paid"].latest(), s.cl["paid"].cdf, strict=True)])


def test_bf_and_cape_cod_run_with_premium(an):
    s = an.segments["auto_liability"]
    assert set(s.bf) == {"paid", "incurred"} and set(s.cc) == {"paid", "incurred"}
    assert s.apriori == [0.72] * 5 and s.premium == [10000.0] * 5


def test_all_segment_apriori_is_premium_weighted(an):
    assert an.segments[ALL].apriori == pytest.approx([(0.72 + 0.58) / 2] * 5)
    assert an.segments[ALL].premium == [20000.0] * 5


def test_no_premium_no_bf():
    a = run(BOOK)
    assert a.segments["auto_liability"].bf == {} and a.segments[ALL].cc == {}


def test_partial_premium_skips_that_segment():
    prem = {k: v for k, v in PREMIUM.items() if k[0] == "auto_liability"}
    a = run(BOOK, premium=prem)
    assert a.segments["auto_liability"].bf and not a.segments["property"].bf
    assert not a.segments[ALL].bf


def test_missing_apriori_runs_cape_cod_only():
    pol = with_policy(apriori={})
    a = run(BOOK, pol, PREMIUM)
    s = a.segments["auto_liability"]
    assert s.bf == {} and s.cc and s.apriori is None


def test_case_reserve_is_incurred_less_paid(an):
    for s in an.segments.values():
        assert s.case == pytest.approx([i - p for i, p in zip(
            s.tri["incurred"].latest(), s.tri["paid"].latest(), strict=True)])


def test_user_pick_overrides(an):
    a = run(BOOK, with_policy(selected={(12, 24): 3.0}))
    e = a.segments["auto_liability"].exhibit["paid"]
    assert e.selected[0] == 3.0 and e.source[0] == "user"


def test_excluded_diagonal_marks_ratios():
    a = run(BOOK, with_policy(excluded_diagonals=("2018",)))
    e = a.segments["auto_liability"].exhibit["paid"]
    flagged = [(i, k) for i, r in enumerate(e.excluded) for k, x in enumerate(r) if x]
    assert flagged == [(0, 1), (1, 0)]


def test_tail_value_policy():
    a = run(BOOK, with_policy(tail="value", tail_value=1.05))
    s = a.segments["auto_liability"]
    assert s.exhibit["paid"].tail.factor == 1.05
    assert s.cl["paid"].cdf[0] == pytest.approx(1.05)


@pytest.mark.parametrize("avg", ["volume", "simple", "volume_latest", "simple_latest",
                                 "medial_latest"])
def test_every_average_runs(avg):
    a = run(BOOK, with_policy(average=avg))
    assert 1.4 < a.segments[ALL].exhibit["paid"].selected[0] < 1.5


def test_bootstrap_seeds_differ_by_segment(an):
    seeds = [s.boot.seed for s in an.segments.values() if s.boot]
    assert len(set(seeds)) == len(seeds)


def test_empty_dataset_raises():
    with pytest.raises(ValueError):
        analyze(Dataset([], [], 0, None), POLICY)


def test_line_without_claims_is_left_out():
    a = run(book())
    assert a.lines == ["auto_liability"]


def test_quarterly_development_runs():
    a = run(BOOK, with_policy(dev_grain=3))
    t = a.segments[ALL].tri["paid"]
    assert t.ages[:3] == [3, 6, 9] and len(t.rows[0]) == 17


def test_as_of_sets_the_valuation():
    pol = with_policy(as_of=date(2020, 12, 31))
    a = analyze(dataset(BOOK, pol), pol)
    assert a.valuation == date(2020, 12, 31)


def test_issues_are_carried(an):
    a = run(BOOK + [row(lob="marine")])
    assert [i.rule for i in a.issues] == ["LT003"] and an.issues == []

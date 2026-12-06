"""Development triangles built from transactions: shape, amounts, counts and calendars."""

from datetime import date

import pytest
from helpers import POLICY, row

from loss_triangle.loader import parse_claims
from loss_triangle.triangle import ages_reached, build, cumulative, incremental, origin_span

V = date(2022, 12, 31)


def tri(rows, valuation=V, og=12, dg=12):
    txns, issues = parse_claims(rows, POLICY)
    assert issues == []
    origins = origin_span(txns, valuation, og)
    return build(txns, valuation, origins, og, dg)


ROWS = [
    row("A", acc="2020-05-01", rep="2020-05-10", when="2020-05-10", res="1000.00"),
    row("A", acc="2020-05-01", rep="2020-05-10", when="2021-02-01", paid="600.00",
        res="-400.00"),
    row("A", acc="2020-05-01", rep="2020-05-10", when="2022-03-01", paid="700.00",
        res="-600.00", status="closed"),
    row("B", acc="2020-11-01", rep="2021-01-15", when="2021-01-15", res="300.00"),
    row("C", acc="2021-06-01", rep="2021-06-02", when="2021-06-02", paid="50.00",
        res="0.00", status="closed"),
    row("D", acc="2022-01-01", rep="2022-01-05", when="2022-01-05", res="80.00"),
]


def test_shape_is_a_triangle():
    t = tri(ROWS)["paid"]
    assert t.origin_labels == ["2020", "2021", "2022"]
    assert [len(r) for r in t.rows] == [3, 2, 1] and t.ages == [12, 24, 36]


def test_paid_cumulative():
    assert tri(ROWS)["paid"].rows == [[0.0, 600.0, 1300.0], [50.0, 50.0], [0.0]]


def test_incurred_cumulative():
    assert tri(ROWS)["incurred"].rows == [[1000.0, 1500.0, 1600.0], [50.0, 50.0], [80.0]]


def test_reported_counts_follow_report_date():
    assert tri(ROWS)["reported"].rows == [[1.0, 2.0, 2.0], [1.0, 1.0], [1.0]]


def test_closed_counts_as_of_each_age():
    assert tri(ROWS)["closed"].rows == [[0.0, 0.0, 1.0], [1.0, 1.0], [0.0]]


def test_reopened_claim_leaves_closed_count():
    rows = [row("R", when="2020-03-10", res="100.00"),
            row("R", when="2020-06-01", paid="100.00", res="-100.00", status="closed"),
            row("R", when="2021-03-01", res="50.00", status="reopened")]
    assert tri(rows, date(2021, 12, 31))["closed"].rows == [[1.0, 0.0], [0.0]]


def test_case_equals_incurred_less_paid():
    t = tri(ROWS)
    case = [i - p for i, p in zip(t["incurred"].latest(), t["paid"].latest(), strict=True)]
    assert case == [300.0, 0.0, 80.0]


def test_incremental_and_cumulative_are_inverse():
    rows = [[1.0, 3.0, 6.0], [2.0, 2.5], [4.0]]
    assert cumulative(incremental(rows)) == rows
    assert incremental(rows) == [[1.0, 2.0, 3.0], [2.0, 0.5], [4.0]]


def test_calendar_labels():
    t = tri(ROWS)["paid"]
    assert t.calendar(0, 0) == "2020" and t.calendar(0, 2) == "2022"
    assert t.calendar(2, 0) == "2022" and t.calendars() == ["2020", "2021", "2022"]


def test_without_latest_drops_one_cell_per_row():
    assert tri(ROWS)["paid"].without_latest() == [[0.0, 600.0], [50.0], []]


@pytest.mark.parametrize("origin,val,grain,n", [(2020 * 12, date(2022, 12, 31), 12, 3),
                                                (2020 * 12, date(2022, 6, 30), 12, 3),
                                                (2022 * 12, date(2022, 12, 31), 12, 1),
                                                (2022 * 12, date(2022, 12, 31), 3, 4),
                                                (2022 * 12 + 9, date(2022, 12, 31), 3, 1)])
def test_ages_reached(origin, val, grain, n):
    assert ages_reached(origin, val, grain) == n


def test_quarterly_development_on_annual_origins():
    t = tri(ROWS, og=12, dg=3)["paid"]
    assert t.ages[:4] == [3, 6, 9, 12] and len(t.rows[0]) == 12 and len(t.rows[2]) == 4
    assert t.rows[0][-1] == 1300.0 and t.calendar(0, 0) == "2020Q1"


def test_quarterly_origins():
    t = tri(ROWS, og=3, dg=3)["paid"]
    assert t.origin_labels[0] == "2020Q2" and t.origin_labels[-1] == "2022Q4"
    assert len(t.origin_labels) == 11 and len(t.rows[-1]) == 1


def test_mid_period_valuation_partial_diagonal():
    t = tri(ROWS, date(2022, 1, 31))["paid"]
    assert [len(r) for r in t.rows] == [3, 2, 1] and t.rows[0][-1] == 600.0


def test_empty_origin_rows_are_zero():
    rows = [row("A", acc="2018-01-01", rep="2018-01-02", when="2018-01-02", paid="5.00",
                status="closed"),
            row("B", acc="2020-01-01", rep="2020-01-02", when="2020-01-02", paid="7.00",
                status="closed")]
    t = tri(rows, date(2020, 12, 31))["paid"]
    assert t.rows[1] == [0.0, 0.0] and t.origin_labels == ["2018", "2019", "2020"]


def test_origin_span_empty():
    assert origin_span([], V, 12) == []

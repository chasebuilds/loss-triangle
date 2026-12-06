"""Strict date parsing and period arithmetic."""

from datetime import date

import pytest

from loss_triangle.dates import (
    ParseError,
    month_end,
    month_index,
    parse_date,
    parse_period,
    period_label,
    period_start,
)


@pytest.mark.parametrize("text,expected", [("2024-02-29", date(2024, 2, 29)),
                                           (" 2025-12-31 ", date(2025, 12, 31)),
                                           ("2016-01-01", date(2016, 1, 1))])
def test_parse_date_valid(text, expected):
    assert parse_date(text) == expected


@pytest.mark.parametrize("text", ["2023-02-29", "2021-02-30", "2024-13-01", "2024-00-10",
                                  "24-01-01", "2024/01/01", "2024-1-1", "", "abcd-ef-gh",
                                  "2024-01-01T00:00"])
def test_parse_date_rejects(text):
    with pytest.raises(ParseError):
        parse_date(text)


def test_month_index_and_end_round_trip():
    for d in (date(2016, 1, 15), date(2024, 2, 1), date(2025, 12, 31)):
        assert month_end(month_index(d)).month == d.month
        assert month_end(month_index(d)).year == d.year


@pytest.mark.parametrize("y,m,last", [(2024, 2, 29), (2023, 2, 28), (2025, 4, 30),
                                      (2025, 12, 31)])
def test_month_end_days(y, m, last):
    assert month_end(y * 12 + m - 1) == date(y, m, last)


@pytest.mark.parametrize("m,grain,label", [(2023 * 12 + 0, 12, "2023"),
                                           (2023 * 12 + 11, 12, "2023"),
                                           (2023 * 12 + 4, 3, "2023Q2"),
                                           (2023 * 12 + 11, 3, "2023Q4"),
                                           (2023 * 12 + 2, 3, "2023Q1")])
def test_period_label(m, grain, label):
    assert period_label(m, grain) == label


@pytest.mark.parametrize("label,grain", [("2020", 12), ("2021Q1", 3), ("2021Q4", 3),
                                         ("1999", 12)])
def test_parse_period_round_trip(label, grain):
    assert period_label(parse_period(label, grain), grain) == label


@pytest.mark.parametrize("label,grain", [("2020Q1", 12), ("2020", 3), ("2020Q5", 3),
                                         ("20", 12), ("abcd", 12), ("2020-Q1", 3)])
def test_parse_period_rejects(label, grain):
    with pytest.raises(ParseError):
        parse_period(label, grain)


def test_period_start_floors():
    assert period_start(2023 * 12 + 7, 12) == 2023 * 12
    assert period_start(2023 * 12 + 7, 3) == 2023 * 12 + 6

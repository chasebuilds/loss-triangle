"""Strict date parsing and period arithmetic on month indexes (year * 12 + month - 1)."""

from __future__ import annotations

import calendar
from datetime import date


class ParseError(ValueError):
    """A value that cannot be read."""


def parse_date(text: str) -> date:
    s = text.strip()
    if len(s) != 10 or s[4] != "-" or s[7] != "-":
        raise ParseError(f"not a YYYY-MM-DD date: {text!r}")
    try:
        return date(int(s[:4]), int(s[5:7]), int(s[8:]))
    except ValueError as e:
        raise ParseError(f"impossible date: {text!r}") from e


def month_index(d: date) -> int:
    return d.year * 12 + d.month - 1


def month_end(index: int) -> date:
    y, m = divmod(index, 12)
    return date(y, m + 1, calendar.monthrange(y, m + 1)[1])


def period_start(index: int, grain: int) -> int:
    """First month index of the period of `grain` months (12 or 3) that holds `index`."""
    return index - index % grain


def period_label(index: int, grain: int) -> str:
    y, m = divmod(period_start(index, grain), 12)
    return str(y) if grain == 12 else f"{y}Q{m // 3 + 1}"


def parse_period(label: str, grain: int) -> int:
    """Month index of the start of a period label such as 2023 or 2023Q2."""
    s = label.strip()
    try:
        if grain == 12:
            if len(s) != 4:
                raise ValueError
            return int(s) * 12
        if len(s) != 6 or s[4] != "Q" or s[5] not in "1234":
            raise ValueError
        return int(s[:4]) * 12 + (int(s[5]) - 1) * 3
    except ValueError as e:
        raise ParseError(f"not a {'year' if grain == 12 else 'quarter'} label: {label!r}") from e

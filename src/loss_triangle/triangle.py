"""Development triangles: paid and incurred amounts, reported and closed claim counts.

A triangle is stored as ragged cumulative rows: row i holds one value per development age the
origin period has reached at the valuation date. Ages are in months.
"""

from __future__ import annotations

import bisect
from dataclasses import dataclass
from datetime import date

from loss_triangle.dates import month_end, month_index, period_label, period_start
from loss_triangle.model import Txn

KINDS = ("paid", "incurred", "reported", "closed")


@dataclass
class Triangle:
    kind: str
    origins: list[int]
    origin_grain: int
    dev_grain: int
    rows: list[list[float]]

    @property
    def origin_labels(self) -> list[str]:
        return [period_label(o, self.origin_grain) for o in self.origins]

    @property
    def ages(self) -> list[int]:
        return [self.dev_grain * (k + 1) for k in range(max(len(r) for r in self.rows))]

    def incremental(self) -> list[list[float]]:
        return incremental(self.rows)

    def latest(self) -> list[float]:
        return [r[-1] if r else 0.0 for r in self.rows]

    def calendar(self, i: int, k: int) -> str:
        """Calendar period (in development grain) of cell (i, k)."""
        return period_label(self.origins[i] + (k + 1) * self.dev_grain - 1, self.dev_grain)

    def calendars(self) -> list[str]:
        """Calendar periods in order, oldest first."""
        seen = {self.calendar(i, k) for i, r in enumerate(self.rows) for k in range(len(r))}
        return sorted(seen)

    def without_latest(self) -> list[list[float]]:
        """The triangle one calendar period earlier: each row loses its latest cell."""
        return [r[:-1] for r in self.rows]


def incremental(rows: list[list[float]]) -> list[list[float]]:
    return [[v - (r[k - 1] if k else 0.0) for k, v in enumerate(r)] for r in rows]


def cumulative(rows: list[list[float]]) -> list[list[float]]:
    out = []
    for r in rows:
        acc, row = 0.0, []
        for v in r:
            acc += v
            row.append(acc)
        out.append(row)
    return out


def origin_span(txns: list[Txn], valuation: date, grain: int) -> list[int]:
    if not txns:
        return []
    first = min(period_start(month_index(t.accident), grain) for t in txns)
    last = period_start(month_index(valuation), grain)
    return list(range(first, last + 1, grain))


def ages_reached(origin: int, valuation: date, dev_grain: int) -> int:
    return (month_index(valuation) - origin) // dev_grain + 1


def build(txns: list[Txn], valuation: date, origins: list[int], origin_grain: int,
          dev_grain: int) -> dict[str, Triangle]:
    """Every triangle for one segment. `origins` fixes the shape so segments line up."""
    pos = {o: i for i, o in enumerate(origins)}
    width = [ages_reached(o, valuation, dev_grain) for o in origins]
    paid = [[0.0] * w for w in width]
    inc = [[0.0] * w for w in width]
    rep = [[0.0] * w for w in width]
    by_claim: dict[str, list[Txn]] = {}
    for t in txns:
        i = pos.get(period_start(month_index(t.accident), origin_grain))
        if i is None or t.when > valuation:
            continue
        k = (month_index(t.when) - origins[i]) // dev_grain
        if 0 <= k < width[i]:
            paid[i][k] += t.paid / 100
            inc[i][k] += (t.paid + t.reserve) / 100
        by_claim.setdefault(t.claim_id, []).append(t)
    closed = [[0.0] * w for w in width]
    for items in by_claim.values():
        first = items[0]
        i = pos[period_start(month_index(first.accident), origin_grain)]
        k = (month_index(first.report) - origins[i]) // dev_grain
        if 0 <= k < width[i] and first.report <= valuation:
            rep[i][k] += 1
        items.sort(key=lambda t: (t.when, t.line))
        dates = [t.when for t in items]
        for k in range(width[i]):
            end = min(month_end(origins[i] + (k + 1) * dev_grain - 1), valuation)
            j = bisect.bisect_right(dates, end)
            if j and items[j - 1].status == "closed":
                closed[i][k] += 1
    out = {"paid": cumulative(paid), "incurred": cumulative(inc), "reported": cumulative(rep),
           "closed": closed}
    return {kind: Triangle(kind, list(origins), origin_grain, dev_grain,
                           [[round(v, 2) for v in r] for r in out[kind]]) for kind in KINDS}

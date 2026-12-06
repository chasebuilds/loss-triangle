"""Diagnostics: Mack's calendar-year test, residual summaries, actual vs expected on the latest
diagonal, paid against incurred, and reporting speed from the count triangles."""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

from loss_triangle.methods import Mask, Rows, average, link_ratios


def _binom_two_sided(k: int, n: int) -> float:
    """Exact two-sided p for k of n under p = 1/2 (min(k, n - k) or fewer on either side)."""
    if n == 0:
        return 1.0
    lo = min(k, n - k)
    tail: float = sum(math.comb(n, j) for j in range(lo + 1)) / 2**n
    return min(1.0, 2 * tail)


@dataclass
class Diagonal:
    label: str
    small: int
    large: int
    z: int
    expected: float
    variance: float
    p: float

    @property
    def n(self) -> int:
        return self.small + self.large


@dataclass
class CalendarTest:
    diagonals: list[Diagonal]
    z: int
    expected: float
    variance: float

    @property
    def low(self) -> float:
        return self.expected - 1.96 * math.sqrt(self.variance)

    @property
    def high(self) -> float:
        return self.expected + 1.96 * math.sqrt(self.variance)

    @property
    def rejects(self) -> bool:
        return not self.low <= self.z <= self.high

    def most_skewed(self) -> Diagonal | None:
        cands = [d for d in self.diagonals if d.n >= 3]
        return min(cands, key=lambda d: (d.p, -abs(d.large - d.small)), default=None)


def calendar_test(rows: Rows, calendar: Callable[[int, int], str]) -> CalendarTest:
    """Mack (1994) test for calendar-year effects. In each development column, link ratios
    above the column median are large (L) and below are small (S); a ratio equal to the
    median is dropped. Each diagonal gives Z = min(S, L); under no calendar effect the sum of
    Z has a known mean and variance, and Z outside mean +/- 1.96 sd rejects at 5%."""
    ratios = link_ratios(rows)
    width = max((len(r) for r in rows), default=0)
    counts: dict[str, list[int]] = {}
    for k in range(width - 1):
        col: list[tuple[int, float]] = []
        for i, r in enumerate(ratios):
            v = r[k] if len(r) > k else None
            if v is not None:
                col.append((i, v))
        for i, _ in col:
            counts.setdefault(calendar(i, k + 1), [0, 0])
        if not col:
            continue
        vals = sorted(v for _, v in col)
        h = len(vals) // 2
        med = vals[h] if len(vals) % 2 else (vals[h - 1] + vals[h]) / 2
        for i, v in col:
            tally = counts[calendar(i, k + 1)]
            if v < med:
                tally[0] += 1
            elif v > med:
                tally[1] += 1
    diags = []
    for label in sorted(counts):
        s, lg = counts[label]
        n = s + lg
        if n == 0:
            diags.append(Diagonal(label, 0, 0, 0, 0.0, 0.0, 1.0))
            continue
        m = (n - 1) // 2
        c = math.comb(n - 1, m)
        e = n / 2 - c * n / 2**n
        var = n * (n - 1) / 4 - c * n * (n - 1) / 2**n + e - e * e
        diags.append(Diagonal(label, s, lg, min(s, lg), e, var, _binom_two_sided(lg, n)))
    return CalendarTest(diags, sum(d.z for d in diags), sum(d.expected for d in diags),
                        sum(d.variance for d in diags))


@dataclass
class Residual:
    origin: str
    age: int
    calendar: str
    value: float


def residual_points(residuals: list[list[float | None]], phi: float, origins: list[str],
                    ages: list[int], calendar: Callable[[int, int], str]) -> list[Residual]:
    """Standardized Pearson residuals: scaled residual / sqrt(phi)."""
    sd = math.sqrt(phi) if phi > 0 else 1.0
    return [Residual(origins[i], ages[k], calendar(i, k), e / sd)
            for i, r in enumerate(residuals) for k, e in enumerate(r) if e is not None]


def group_means(points: list[Residual], key: str) -> list[tuple[str, float, int]]:
    groups: dict[str, list[float]] = {}
    for p in points:
        groups.setdefault(str(getattr(p, key)), []).append(p.value)
    order = sorted(groups, key=lambda g: int(g) if g.isdigit() else g) if key == "age" \
        else sorted(groups)
    return [(g, sum(groups[g]) / len(groups[g]), len(groups[g])) for g in order]


@dataclass
class AvE:
    origin: str
    age_from: int
    age_to: int
    prior: float
    expected: float
    actual: float

    @property
    def diff(self) -> float:
        return self.actual - self.expected

    @property
    def pct(self) -> float | None:
        return 100 * self.diff / abs(self.expected) if self.expected else None


def actual_vs_expected(rows: Rows, origins: list[str], ages: list[int], method: str, n: int,
                       excluded: Mask) -> list[AvE]:
    """Development in the latest calendar period against what the factors selected one period
    earlier expected. Expected and actual are incremental amounts (or counts)."""
    prior = [r[:-1] for r in rows]
    f = average(prior, method, n, excluded)
    out = []
    for i, r in enumerate(rows):
        k = len(r) - 1
        if k < 1 or k - 1 >= len(f) or f[k - 1] is None:
            continue
        fk = f[k - 1]
        assert fk is not None
        out.append(AvE(origins[i], ages[k - 1], ages[k], r[k - 1], r[k - 1] * (fk - 1),
                       r[k] - r[k - 1]))
    return out


def first_age_share(reported: Rows) -> list[float | None]:
    """Claims reported by the first age as a share of those reported by the second."""
    return [r[0] / r[1] if len(r) > 1 and r[1] else None for r in reported]

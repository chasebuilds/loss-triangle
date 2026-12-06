"""Deterministic reserving methods: age-to-age factors and averages, selection, tail,
chain-ladder, Bornhuetter-Ferguson and Cape Cod.

Each function works on ragged cumulative rows (row i has one value per age it has reached), so
it applies to any origin and development grain.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field

from loss_triangle.stats import linfit

Rows = list[list[float]]
Mask = Callable[[int, int], bool]
AVERAGE_LABELS = {"volume": "Volume-weighted, all", "simple": "Simple, all",
                  "volume_latest": "Volume-weighted, latest {n}",
                  "simple_latest": "Simple, latest {n}",
                  "medial_latest": "Medial, latest {n} ex high/low"}
TAIL_DECIMALS = 6


def link_ratios(rows: Rows) -> list[list[float | None]]:
    """ratio[i][k] = C[i][k+1] / C[i][k]; None where C[i][k] is zero."""
    return [[(r[k + 1] / r[k]) if r[k] else None for k in range(len(r) - 1)] for r in rows]


def _never(i: int, k: int) -> bool:
    return False


def _pairs(rows: Rows, k: int, excluded: Mask) -> list[tuple[float, float]]:
    """(C[i][k], C[i][k+1]) for origins that reached age k+1, oldest first."""
    return [(r[k], r[k + 1]) for i, r in enumerate(rows)
            if len(r) > k + 1 and r[k] and not excluded(i, k)]


def average(rows: Rows, method: str, n: int = 5, excluded: Mask = _never) -> list[float | None]:
    """One average factor per age-to-age step; None where no ratio is usable.
    `excluded(i, k)` leaves out the ratio from age k to k + 1 of origin i."""
    width = max((len(r) for r in rows), default=0)
    out: list[float | None] = []
    for k in range(width - 1):
        pairs = _pairs(rows, k, excluded)
        if method.endswith("_latest"):
            pairs = pairs[-n:]
        if not pairs:
            out.append(None)
            continue
        ratios = [b / a for a, b in pairs]
        if method.startswith("volume"):
            den = sum(a for a, _ in pairs)
            out.append(sum(b for _, b in pairs) / den if den else None)
        elif method == "medial_latest" and len(ratios) >= 3:
            s = sorted(ratios)[1:-1]
            out.append(sum(s) / len(s))
        else:
            out.append(sum(ratios) / len(ratios))
    return out


def all_averages(rows: Rows, n: int, excluded: Mask = _never) -> dict[str, list[float | None]]:
    return {m: average(rows, m, n, excluded) for m in AVERAGE_LABELS}


def select(avg: list[float | None], ages: list[int],
           overrides: dict[tuple[int, int], float]) -> tuple[list[float], list[str]]:
    """Selected factor per step and where each came from ("average", "user" or "none")."""
    sel, src = [], []
    for k, f in enumerate(avg):
        step = (ages[k], ages[k + 1])
        if step in overrides:
            sel.append(overrides[step])
            src.append("user")
        elif f is None:
            sel.append(1.0)
            src.append("none")
        else:
            sel.append(f)
            src.append("average")
    return sel, src


@dataclass
class Tail:
    method: str
    factor: float = 1.0
    a: float | None = None
    b: float | None = None
    r2: float | None = None
    points: list[tuple[int, float]] = field(default_factory=list)
    fitted: list[tuple[int, float]] = field(default_factory=list)
    beyond: list[tuple[int, float]] = field(default_factory=list)
    note: str = ""


def exponential_tail(selected: list[float], ages: list[int], fit_from: int) -> Tail:
    """Fit ln(f - 1) = a + b * step over the selected factors from age `fit_from` on, then
    multiply the fitted factors beyond the last age until they round to 1. The product is
    rounded to TAIL_DECIMALS."""
    pts = [(k, f) for k, f in enumerate(selected) if ages[k] >= fit_from and f > 1]
    t = Tail("exponential", points=[(ages[k], f) for k, f in pts])
    if len(pts) < 3:
        t.note = "fewer than 3 factors above 1 to fit; tail set to 1"
        return t
    a, b, r2 = linfit([float(k) for k, _ in pts], [math.log(f - 1) for _, f in pts])
    t.a, t.b, t.r2 = a, b, r2
    t.fitted = [(ages[k], 1 + math.exp(a + b * k)) for k, _ in pts]
    if b >= 0:
        t.note = "fitted factors do not decay (slope not negative); tail set to 1"
        return t
    factor, step = 1.0, len(selected)
    grain = ages[1] - ages[0] if len(ages) > 1 else ages[0]
    while True:
        f = 1 + math.exp(a + b * step)
        if f - 1 < 1e-6 or step > len(selected) + 2000:
            break
        factor *= f
        if len(t.beyond) < 12:
            t.beyond.append((ages[0] + grain * step, f))
        step += 1
    # Rounded to a stated precision so the factor does not hinge on last-bit differences
    # between platforms' log and exp.
    t.factor = round(factor, TAIL_DECIMALS)
    return t


def tail_for(method: str, value: float, selected: list[float], ages: list[int],
             fit_from: int) -> Tail:
    if method == "value":
        return Tail("value", value, note="user value")
    if method == "exponential":
        return exponential_tail(selected, ages, fit_from)
    return Tail("none", note="no tail")


def cdfs(selected: list[float], tail: float) -> list[float]:
    """Cumulative development factor to ultimate at each age."""
    out = [tail]
    for f in reversed(selected):
        out.append(out[-1] * f)
    return out[::-1]


@dataclass
class Projection:
    method: str
    latest: list[float]
    cdf: list[float]
    ultimate: list[float]

    @property
    def unpaid(self) -> list[float]:
        return [u - x for u, x in zip(self.ultimate, self.latest, strict=True)]

    @property
    def total_ultimate(self) -> float:
        return sum(self.ultimate)

    @property
    def total_unpaid(self) -> float:
        return sum(self.unpaid)


def chain_ladder(rows: Rows, selected: list[float], tail: float) -> Projection:
    cdf = cdfs(selected, tail)
    latest = [r[-1] if r else 0.0 for r in rows]
    at = [cdf[len(r) - 1] if r else cdf[0] for r in rows]
    return Projection("chain-ladder", latest, at, [x * c for x, c in zip(latest, at, strict=True)])


def bornhuetter_ferguson(rows: Rows, cdf_at: list[float], premium: list[float],
                         elr: list[float] | float, name: str = "bornhuetter-ferguson"
                         ) -> Projection:
    elrs = elr if isinstance(elr, list) else [elr] * len(rows)
    latest = [r[-1] if r else 0.0 for r in rows]
    ult = [x + p * e * (1 - 1 / c) for x, p, e, c in zip(latest, premium, elrs, cdf_at,
                                                         strict=True)]
    return Projection(name, latest, list(cdf_at), ult)


def cape_cod_elr(rows: Rows, cdf_at: list[float], premium: list[float]) -> float:
    """Sum of latest losses over the sum of used-up premium (premium / CDF)."""
    used = sum(p / c for p, c in zip(premium, cdf_at, strict=True))
    return sum(r[-1] if r else 0.0 for r in rows) / used if used else 0.0


def cape_cod(rows: Rows, cdf_at: list[float], premium: list[float]) -> tuple[Projection, float]:
    elr = cape_cod_elr(rows, cdf_at, premium)
    return bornhuetter_ferguson(rows, cdf_at, premium, elr, "cape-cod"), elr

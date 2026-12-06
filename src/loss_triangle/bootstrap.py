"""Over-dispersed Poisson bootstrap of chain-ladder reserves, modeled on England and Verrall.

Steps: fit volume-weighted chain-ladder, back out fitted incrementals from the latest diagonal,
take Pearson residuals with a degrees-of-freedom adjustment, resample them into pseudo
triangles, refit, project, and add process variance with gamma draws of mean m and variance
phi * m. Every draw comes from one seeded random.Random, so a run repeats exactly.

Python's gamma sampler goes through the platform's log and exp, which may differ in the last
bit between C libraries. Each process draw is therefore rounded to whole cents before it is
added up, so the sums, percentiles and committed outputs do not hinge on last-bit differences.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from loss_triangle.methods import Rows, average
from loss_triangle.stats import mean, percentile, stdev
from loss_triangle.triangle import cumulative, incremental

PERCENTILES = (50, 75, 90, 95, 99)


@dataclass
class Fit:
    """The ODP fit behind the bootstrap, also used for residual diagnostics."""

    factors: list[float]
    fitted: Rows
    residuals: list[list[float | None]]
    phi: float
    dof: int
    cells: int
    params: int


@dataclass
class Bootstrap:
    fit: Fit
    totals: list[float]
    draws: list[list[float]]
    n: int
    seed: int

    @property
    def origin_mean(self) -> list[float]:
        return [mean(x) for x in self.draws]

    @property
    def origin_sd(self) -> list[float]:
        return [stdev(x) for x in self.draws]

    @property
    def mean(self) -> float:
        return mean(self.totals)

    @property
    def sd(self) -> float:
        return stdev(self.totals)

    def percentiles(self) -> dict[int, float]:
        s = sorted(self.totals)
        return {q: percentile(s, q) for q in PERCENTILES}


def _factors(rows: Rows) -> list[float]:
    return [f if f is not None else 1.0 for f in average(rows, "volume")]


def odp_fit(rows: Rows) -> Fit | None:
    """Fitted incrementals and scaled Pearson residuals; None when there are no degrees of
    freedom left."""
    width = max(len(r) for r in rows)
    f = _factors(rows)
    fitted_cum = []
    for r in rows:
        row = [0.0] * len(r)
        if r:
            row[-1] = r[-1]
            for k in range(len(r) - 2, -1, -1):
                row[k] = row[k + 1] / f[k] if f[k] else 0.0
        fitted_cum.append(row)
    m = incremental(fitted_cum)
    actual = incremental(rows)
    raw: list[list[float | None]] = []
    cells = 0
    ss = 0.0
    for i, r in enumerate(m):
        out: list[float | None] = []
        for k, mu in enumerate(r):
            if mu > 0:
                e = (actual[i][k] - mu) / math.sqrt(mu)
                out.append(e)
                cells += 1
                ss += e * e
            else:
                out.append(None)
        raw.append(out)
    used = [r for r in rows if r and r[-1]]
    params = len(used) + width - 1
    dof = cells - params
    if dof <= 0:
        return None
    phi = ss / dof
    adj = math.sqrt(cells / dof)
    scaled = [[None if e is None else e * adj for e in r] for r in raw]
    return Fit(f, m, scaled, phi, dof, cells, params)


def _gamma(rng: random.Random, mu: float, phi: float) -> float:
    """One process draw with mean mu and variance phi * mu, rounded to whole cents."""
    if mu <= 0 or phi <= 0:
        return round(mu, 2)
    return round(rng.gammavariate(mu / phi, phi), 2)


def odp_bootstrap(rows: Rows, n: int, seed: int, tail: float = 1.0) -> Bootstrap | None:
    fit = odp_fit(rows)
    if fit is None:
        return None
    width = max(len(r) for r in rows)
    lengths = [len(r) for r in rows]
    col_count = [sum(1 for w in lengths if w > k) for k in range(width)]
    # Cells whose residual is zero by construction (a row or column with one cell) stay out of
    # the resampling pool.
    pool = [e for i, r in enumerate(fit.residuals) for k, e in enumerate(r)
            if e is not None and lengths[i] > 1 and col_count[k] > 1]
    if not pool:
        return None
    rng = random.Random(seed)
    totals: list[float] = []
    per_origin: list[list[float]] = [[] for _ in rows]
    for _ in range(n):
        pseudo = [[mu + rng.choice(pool) * math.sqrt(mu) if mu > 0 else mu for mu in r]
                  for r in fit.fitted]
        cum = cumulative(pseudo)
        f = _factors(cum)
        total = 0.0
        for i, r in enumerate(cum):
            if not r or not rows[i][-1]:
                per_origin[i].append(0.0)
                continue
            level, reserve = r[-1], 0.0
            for k in range(len(r) - 1, width - 1):
                mu = level * (f[k] - 1)
                reserve += _gamma(rng, mu, fit.phi)
                level += mu
            if tail != 1.0:
                reserve += _gamma(rng, level * (tail - 1), fit.phi)
            per_origin[i].append(reserve)
            total += reserve
        totals.append(total)
    return Bootstrap(fit, totals, per_origin, n, seed)


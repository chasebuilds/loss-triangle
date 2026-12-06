"""Mack (1993) standard errors for volume-weighted chain-ladder reserves.

Distribution-free: the variance comes from the spread of the link ratios around the
volume-weighted factors. When the last step has a single ratio, its sigma squared is
extrapolated with Mack's rule min(s[k-1]^4 / s[k-2]^2, s[k-2]^2, s[k-1]^2). No tail and no
excluded diagonals: this is the model as Mack published it.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from loss_triangle.methods import Rows, average


@dataclass
class Mack:
    factors: list[float]
    sigma2: list[float]
    latest: list[float]
    ultimate: list[float]
    se: list[float]
    process_se: list[float]
    parameter_se: list[float]
    total_se: float

    @property
    def reserve(self) -> list[float]:
        return [u - x for u, x in zip(self.ultimate, self.latest, strict=True)]

    @property
    def total_reserve(self) -> float:
        return sum(self.reserve)

    @property
    def cv(self) -> list[float | None]:
        return [s / r if r > 0 else None for s, r in zip(self.se, self.reserve, strict=True)]

    @property
    def total_cv(self) -> float | None:
        return self.total_se / self.total_reserve if self.total_reserve > 0 else None


def mack(rows: Rows) -> Mack:
    width = max(len(r) for r in rows)
    f = [x if x is not None else 1.0 for x in average(rows, "volume")]
    sigma2: list[float] = []
    for k in range(width - 1):
        pairs = [(r[k], r[k + 1]) for r in rows if len(r) > k + 1 and r[k]]
        if len(pairs) >= 2:
            sigma2.append(sum(a * (b / a - f[k]) ** 2 for a, b in pairs) / (len(pairs) - 1))
        elif k >= 2 and sigma2[k - 2] > 0:
            s1, s2 = sigma2[k - 1], sigma2[k - 2]
            sigma2.append(min(s1 * s1 / s2, s2, s1))
        else:
            sigma2.append(0.0)
    s_k = [sum(r[k] for r in rows if len(r) > k + 1) for k in range(width - 1)]
    full = []
    for r in rows:
        row = list(r)
        while len(row) < width:
            row.append(row[-1] * f[len(row) - 1])
        full.append(row)
    ult = [r[-1] for r in full]
    proc, par = [], []
    for i, r in enumerate(rows):
        a = b = 0.0
        for k in range(len(r) - 1, width - 1):
            if full[i][k] > 0 and s_k[k] > 0:
                w = sigma2[k] / f[k] ** 2
                a += w / full[i][k]
                b += w / s_k[k]
        proc.append(ult[i] ** 2 * a)
        par.append(ult[i] ** 2 * b)
    total = sum(proc) + sum(par)
    for i in range(len(rows)):
        for j in range(i + 1, len(rows)):
            start = max(len(rows[i]), len(rows[j])) - 1
            total += 2 * ult[i] * ult[j] * sum(
                sigma2[k] / f[k] ** 2 / s_k[k] for k in range(start, width - 1) if s_k[k] > 0)
    return Mack(f, sigma2, [r[-1] for r in rows], ult,
                [math.sqrt(a + b) for a, b in zip(proc, par, strict=True)],
                [math.sqrt(a) for a in proc], [math.sqrt(b) for b in par], math.sqrt(total))

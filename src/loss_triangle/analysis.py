"""Run every method on every segment (each line of business, then all lines together)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from loss_triangle.bootstrap import Bootstrap, Fit, odp_bootstrap, odp_fit
from loss_triangle.dates import period_label
from loss_triangle.diagnostics import (
    AvE,
    CalendarTest,
    Residual,
    actual_vs_expected,
    calendar_test,
    first_age_share,
    residual_points,
)
from loss_triangle.loader import Dataset
from loss_triangle.mack import Mack, mack
from loss_triangle.methods import (
    Mask,
    Projection,
    Tail,
    all_averages,
    bornhuetter_ferguson,
    cape_cod,
    chain_ladder,
    link_ratios,
    select,
    tail_for,
)
from loss_triangle.model import Issue, Txn
from loss_triangle.policy import Policy
from loss_triangle.triangle import Triangle, build, origin_span

BASES = ("paid", "incurred")
ALL = "all"


@dataclass
class Exhibit:
    """The age-to-age factor exhibit for one triangle."""

    ratios: list[list[float | None]]
    excluded: list[list[bool]]
    averages: dict[str, list[float | None]]
    selected: list[float]
    source: list[str]
    tail: Tail
    cdf: list[float]


@dataclass
class Sensitivity:
    diagonal: str
    p: float
    unpaid: float
    unpaid_excluded: float


@dataclass
class Segment:
    name: str
    tri: dict[str, Triangle]
    exhibit: dict[str, Exhibit]
    cl: dict[str, Projection]
    bf: dict[str, Projection]
    cc: dict[str, Projection]
    cc_elr: dict[str, float]
    premium: list[float] | None
    apriori: list[float] | None
    mack: dict[str, Mack]
    boot: Bootstrap | None
    fit: Fit | None
    residuals: list[Residual]
    caltest: dict[str, CalendarTest]
    ave: dict[str, list[AvE]]
    first_share: list[float | None]
    sensitivity: Sensitivity | None

    @property
    def case(self) -> list[float]:
        return [i - p for i, p in zip(self.tri["incurred"].latest(), self.tri["paid"].latest(),
                                      strict=True)]


@dataclass
class Analysis:
    policy: Policy
    data: Dataset
    valuation: date
    origins: list[int]
    segments: dict[str, Segment]
    issues: list[Issue] = field(default_factory=list)

    @property
    def origin_labels(self) -> list[str]:
        return [period_label(o, self.policy.origin_grain) for o in self.origins]

    @property
    def lines(self) -> list[str]:
        return [k for k in self.segments if k != ALL]


def _mask(tri: Triangle, excluded: set[str]) -> Mask:
    return lambda i, k: tri.calendar(i, k + 1) in excluded


def exhibit(tri: Triangle, policy: Policy, excluded: set[str]) -> Exhibit:
    mask = _mask(tri, excluded)
    avgs = all_averages(tri.rows, policy.latest_n, mask)
    ages = tri.ages
    sel, src = select(avgs[policy.average], ages, policy.selected)
    tail = tail_for(policy.tail, policy.tail_value, sel, ages, policy.tail_fit_from)
    cdf = [tail.factor]
    for f in reversed(sel):
        cdf.append(cdf[-1] * f)
    flags = [[mask(i, k) for k in range(len(r) - 1)] for i, r in enumerate(tri.rows)]
    return Exhibit(link_ratios(tri.rows), flags, avgs, sel, src, tail, cdf[::-1])


def _premium(an_premium: dict[tuple[str, int], float], lines: list[str],
             origins: list[int]) -> list[float] | None:
    out = []
    for o in origins:
        vals = [an_premium.get((lob, o)) for lob in lines]
        if any(v is None for v in vals):
            return None
        out.append(sum(v for v in vals if v is not None))
    return out


def _apriori(policy: Policy, premium: dict[tuple[str, int], float], lines: list[str],
             origins: list[int]) -> list[float] | None:
    if any(lob not in policy.apriori for lob in lines):
        return None
    if len(lines) == 1:
        return [policy.apriori[lines[0]]] * len(origins)
    out = []
    for o in origins:
        w = sum(premium[(lob, o)] for lob in lines)
        out.append(sum(premium[(lob, o)] * policy.apriori[lob] for lob in lines) / w)
    return out


def segment(name: str, txns: list[Txn], data: Dataset, policy: Policy, origins: list[int],
            lines: list[str], seed_offset: int) -> Segment:
    assert data.valuation is not None
    tri = build(txns, data.valuation, origins, policy.origin_grain, policy.dev_grain)
    excluded = set(policy.excluded_diagonals)
    ex = {b: exhibit(tri[b], policy, excluded) for b in BASES}
    cl = {b: chain_ladder(tri[b].rows, ex[b].selected, ex[b].tail.factor) for b in BASES}
    prem = _premium(data.premium, lines, origins) if data.has_premium else None
    apr = _apriori(policy, data.premium, lines, origins) if prem else None
    bf: dict[str, Projection] = {}
    cc: dict[str, Projection] = {}
    cc_elr: dict[str, float] = {}
    if prem:
        for b in BASES:
            if apr:
                bf[b] = bornhuetter_ferguson(tri[b].rows, cl[b].cdf, prem, apr)
            cc[b], cc_elr[b] = cape_cod(tri[b].rows, cl[b].cdf, prem)
    mk = {b: mack(tri[b].rows) for b in BASES}
    fit = odp_fit(tri["paid"].rows)
    boot = odp_bootstrap(tri["paid"].rows, policy.boot_n, policy.boot_seed + seed_offset,
                         ex["paid"].tail.factor)
    labels = tri["paid"].origin_labels
    ages = tri["paid"].ages
    resid = residual_points(fit.residuals, fit.phi, labels, ages, tri["paid"].calendar) \
        if fit else []
    ct = {b: calendar_test(tri[b].rows, tri[b].calendar) for b in BASES}
    ave = {b: actual_vs_expected(tri[b].rows, labels, ages, policy.average, policy.latest_n,
                                 _mask(tri[b], excluded))
           for b in (*BASES, "reported")}
    sens = None
    worst = ct["paid"].most_skewed()
    if worst and worst.p < 0.10 and worst.label not in excluded:
        alt = exhibit(tri["paid"], policy, excluded | {worst.label})
        alt_cl = chain_ladder(tri["paid"].rows, alt.selected, alt.tail.factor)
        sens = Sensitivity(worst.label, worst.p, cl["paid"].total_unpaid, alt_cl.total_unpaid)
    return Segment(name, tri, ex, cl, bf, cc, cc_elr, prem, apr, mk, boot, fit, resid, ct, ave,
                   first_age_share(tri["reported"].rows), sens)


def analyze(data: Dataset, policy: Policy) -> Analysis:
    if data.valuation is None or not data.txns:
        raise ValueError("no counted transactions to build a triangle from")
    origins = origin_span(data.txns, data.valuation, policy.origin_grain)
    segs: dict[str, Segment] = {}
    lines = [lob for lob in policy.lines if any(t.lob == lob for t in data.txns)]
    for n, lob in enumerate(lines):
        segs[lob] = segment(lob, [t for t in data.txns if t.lob == lob], data, policy, origins,
                            [lob], n)
    segs[ALL] = segment(ALL, data.txns, data, policy, origins, lines, len(lines))
    return Analysis(policy, data, data.valuation, origins, segs, data.issues)

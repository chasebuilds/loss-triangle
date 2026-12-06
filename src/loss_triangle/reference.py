"""The public validation triangle and the published results the methods must reproduce.

Taylor and Ashe (1983) published this 10 x 10 cumulative claims triangle; Mack (1993) used it
to illustrate his standard-error formula, and it has been reproduced in many papers and
reserving packages since. The figures below are the chain-ladder factors, reserves and
standard errors as published in Mack (1993), rounded the way the paper rounds them. Only the
numbers are taken from the sources; no text is.

- G. C. Taylor and F. R. Ashe (1983), "Second moments of estimates of outstanding claims",
  Journal of Econometrics 23(1), 37-61.
- T. Mack (1993), "Distribution-free calculation of the standard error of chain ladder
  reserve estimates", ASTIN Bulletin 23(2), 213-225.
- T. Mack (1994), "Measuring the variability of chain ladder reserve estimates", Casualty
  Actuarial Society Forum, Spring 1994 (the calendar-year test).
"""

from __future__ import annotations

from dataclasses import dataclass

TAYLOR_ASHE: tuple[tuple[int, ...], ...] = (
    (357848, 1124788, 1735330, 2218270, 2745596, 3319994, 3466336, 3606286, 3833515, 3901463),
    (352118, 1236139, 2170033, 3353322, 3799067, 4120063, 4647867, 4914039, 5339085),
    (290507, 1292306, 2218525, 3235179, 3985995, 4132918, 4628910, 4909315),
    (310608, 1418858, 2195047, 3757447, 4029929, 4381982, 4588268),
    (443160, 1136350, 2128333, 2897821, 3402672, 3873311),
    (396132, 1333217, 2180715, 2985752, 3691712),
    (440832, 1288463, 2419861, 3483130),
    (359480, 1421128, 2864498),
    (376686, 1363294),
    (344014,),
)

# Mack (1993): volume-weighted factors to three decimals.
FACTORS = (3.491, 1.747, 1.457, 1.174, 1.104, 1.086, 1.054, 1.077, 1.018)
# Reserves (ultimate less latest) and standard errors by origin, whole units.
RESERVES = (0, 94634, 469511, 709638, 984889, 1419459, 2177641, 3920301, 4278972, 4625811)
SE = (0, 75535, 121699, 133549, 261406, 411010, 558317, 875328, 971258, 1363155)
TOTAL_RESERVE = 18680856
TOTAL_SE = 2447095


def rows() -> list[list[float]]:
    return [[float(v) for v in r] for r in TAYLOR_ASHE]


@dataclass
class Check:
    name: str
    published: float
    computed: float
    tolerance: float

    @property
    def ok(self) -> bool:
        return abs(self.computed - self.published) <= self.tolerance


def checks() -> list[Check]:
    """Every published figure against this package's result. Tolerances are the published
    rounding: half a unit in the last decimal shown."""
    from loss_triangle.mack import mack

    m = mack(rows())
    out = [Check(f"factor {12 * (k + 1)}-{12 * (k + 2)}", f, m.factors[k], 0.0005)
           for k, f in enumerate(FACTORS)]
    out += [Check(f"reserve {k + 1}", r, m.reserve[k], 1.0) for k, r in enumerate(RESERVES)]
    out += [Check(f"se {k + 1}", s, m.se[k], 1.0) for k, s in enumerate(SE)]
    out += [Check("total reserve", TOTAL_RESERVE, m.total_reserve, 1.0),
            Check("total se", TOTAL_SE, m.total_se, 1.0)]
    return out

"""Calendar-year test, residual summaries, actual vs expected and reporting speed."""

import itertools
import math

import pytest

from loss_triangle.diagnostics import (
    AvE,
    Residual,
    _binom_two_sided,
    actual_vs_expected,
    calendar_test,
    first_age_share,
    group_means,
    residual_points,
)


def _exact_moments(n):
    zs = [min(sum(bits), n - sum(bits)) for bits in itertools.product((0, 1), repeat=n)]
    e = sum(zs) / len(zs)
    return e, sum((z - e) ** 2 for z in zs) / len(zs)


@pytest.mark.parametrize("n", range(1, 11))
def test_mack_moments_match_exact_enumeration(n):
    # The closed forms Mack gives for E[Z] and Var[Z] with Z = min(S, L), S ~ Bin(n, 1/2).
    m = (n - 1) // 2
    c = math.comb(n - 1, m)
    e = n / 2 - c * n / 2**n
    var = n * (n - 1) / 4 - c * n * (n - 1) / 2**n + e - e * e
    ee, vv = _exact_moments(n)
    assert e == pytest.approx(ee) and var == pytest.approx(vv)


@pytest.mark.parametrize("k,n,p", [(0, 8, 2 / 256), (8, 8, 2 / 256), (4, 8, 1.0),
                                   (0, 1, 1.0), (1, 5, 12 / 32), (0, 0, 1.0)])
def test_binomial_two_sided(k, n, p):
    assert _binom_two_sided(k, n) == pytest.approx(p)


def _square(n, bump=None):
    """A clean triangle with mild alternating noise; `bump` multiplies incrementals in one
    calendar period."""
    rows = []
    for i in range(n):
        acc, r = 0.0, []
        for k in range(n - i):
            inc = 1000 * 0.6**k * (1 + 0.03 * ((i * 7 + k * 3) % 5 - 2))
            if bump and i + k == bump:
                inc *= 1.6
            acc += inc
            r.append(acc)
        rows.append(r)
    return rows


def test_calendar_test_counts_and_sums():
    rows = _square(8)
    ct = calendar_test(rows, lambda i, k: str(i + k))
    assert ct.z == sum(d.z for d in ct.diagonals)
    assert ct.expected == pytest.approx(sum(d.expected for d in ct.diagonals))
    assert sum(d.n for d in ct.diagonals) == sum(
        (8 - 1 - k) - ((8 - 1 - k) % 2) for k in range(7))


def test_planted_diagonal_is_all_large():
    rows = _square(9, bump=6)
    ct = calendar_test(rows, lambda i, k: str(i + k))
    d = {x.label: x for x in ct.diagonals}["6"]
    assert d.small == 0 and d.large == d.n >= 5
    assert ct.most_skewed().label in ("6", "7")


def test_interval_and_rejects():
    ct = calendar_test(_square(8), lambda i, k: str(i + k))
    assert ct.low < ct.expected < ct.high
    assert ct.rejects == (not ct.low <= ct.z <= ct.high)


def test_empty_triangle_has_no_diagonals():
    ct = calendar_test([[1.0]], lambda i, k: "x")
    assert ct.diagonals == [] and ct.z == 0 and ct.most_skewed() is None


def test_residual_points_and_group_means():
    res = [[1.0, None], [-1.0]]
    pts = residual_points(res, 4.0, ["A", "B"], [12, 24], lambda i, k: str(i + k))
    assert [p.value for p in pts] == [0.5, -0.5]
    assert group_means(pts, "origin") == [("A", 0.5, 1), ("B", -0.5, 1)]
    assert group_means(pts, "calendar") == [("0", 0.5, 1), ("1", -0.5, 1)]


def test_group_means_orders_ages_numerically():
    pts = [Residual("A", a, "c", 1.0) for a in (120, 12, 24)]
    assert [g for g, _, _ in group_means(pts, "age")] == ["12", "24", "120"]


def test_actual_vs_expected():
    rows = [[100.0, 150.0, 160.0], [100.0, 150.0], [100.0]]
    out = actual_vs_expected(rows, ["a", "b", "c"], [12, 24, 36], "volume", 5,
                             lambda i, k: False)
    # Factors one period earlier: 12-24 = 1.5 (row a only). Row b expected 50, actual 50.
    assert [(a.origin, a.expected, a.actual) for a in out] == [("b", 50.0, 50.0)]
    assert out[0].pct == 0.0


def test_ave_pct_uses_absolute_expected():
    a = AvE("x", 12, 24, 100.0, -10.0, 5.0)
    assert a.diff == 15.0 and a.pct == pytest.approx(150.0)
    assert AvE("x", 12, 24, 100.0, 0.0, 5.0).pct is None


def test_first_age_share():
    assert first_age_share([[8.0, 10.0], [5.0], [0.0, 0.0]]) == [0.8, None, None]

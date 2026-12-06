"""ODP bootstrap: the fit, the residuals, determinism and sensible output."""

import math

import pytest
from helpers import TRI

from loss_triangle.bootstrap import PERCENTILES, odp_bootstrap, odp_fit
from loss_triangle.reference import rows as ta
from loss_triangle.triangle import cumulative


def test_fit_reproduces_latest_diagonal_and_row_totals():
    fit = odp_fit(ta())
    assert fit is not None
    for r, m in zip(ta(), fit.fitted, strict=True):
        assert sum(m) == pytest.approx(r[-1])


def test_fit_matches_column_totals():
    # The ODP fit with chain-ladder factors preserves column sums of incrementals.
    from loss_triangle.triangle import incremental

    fit = odp_fit(ta())
    actual = incremental(ta())
    for k in range(10):
        a = sum(r[k] for r in actual if len(r) > k)
        m = sum(r[k] for r in fit.fitted if len(r) > k)
        assert m == pytest.approx(a, rel=1e-9)


def test_degrees_of_freedom_and_phi():
    fit = odp_fit(ta())
    assert fit.cells == 55 and fit.params == 19 and fit.dof == 36
    assert fit.phi > 0


def test_corner_residuals_are_zero_by_construction():
    fit = odp_fit(ta())
    assert fit.residuals[0][-1] == pytest.approx(0, abs=1e-6)
    assert fit.residuals[-1][0] == pytest.approx(0, abs=1e-6)


def test_no_dof_returns_none():
    assert odp_fit([[1.0, 2.0], [3.0]]) is None
    assert odp_bootstrap([[1.0, 2.0], [3.0]], 10, 1) is None


def test_same_seed_same_draws():
    a = odp_bootstrap(ta(), 50, 11)
    b = odp_bootstrap(ta(), 50, 11)
    assert a is not None and b is not None and a.totals == b.totals


def test_different_seed_different_draws():
    a = odp_bootstrap(ta(), 50, 11)
    b = odp_bootstrap(ta(), 50, 12)
    assert a.totals != b.totals


def test_percentiles_ordered():
    b = odp_bootstrap(ta(), 200, 3)
    p = b.percentiles()
    assert list(p) == list(PERCENTILES)
    assert [p[q] for q in PERCENTILES] == sorted(p[q] for q in PERCENTILES)
    assert min(b.totals) <= p[50] <= max(b.totals)


def test_origin_draws_sum_to_totals():
    b = odp_bootstrap(ta(), 30, 5)
    for j in range(30):
        assert sum(d[j] for d in b.draws) == pytest.approx(b.totals[j])
    assert len(b.origin_mean) == 10 and b.origin_mean[0] == 0.0


def test_tail_raises_the_mean():
    a = odp_bootstrap(ta(), 200, 9)
    b = odp_bootstrap(ta(), 200, 9, tail=1.05)
    assert b.mean > a.mean
    latest = sum(r[-1] for r in ta())
    assert b.mean - a.mean == pytest.approx(0.05 * (latest + a.mean), rel=0.1)


def test_constant_triangle_has_tiny_spread():
    rows = cumulative([[100.0, 50.0, 25.0, 12.5, 6.0] [: 5 - i] for i in range(5)])
    rows = [[v * (1 + 0.001 * i * k) for k, v in enumerate(r)] for i, r in enumerate(rows)]
    b = odp_bootstrap(rows, 100, 1)
    assert b is not None and b.sd < 0.05 * max(b.mean, 1)


def test_hand_triangle_runs():
    b = odp_bootstrap(TRI, 20, 2)
    assert b is not None and math.isfinite(b.mean) and b.n == 20 and b.seed == 2


def test_scale_parameter_on_taylor_ashe():
    # The ODP scale parameter for this triangle (Pearson chi-square over 36 degrees of
    # freedom) is the widely reproduced 52,601.
    fit = odp_fit(ta())
    assert round(fit.phi) == 52_601


def test_process_draws_are_whole_cents():
    b = odp_bootstrap(ta(), 20, 3, tail=1.01)
    for d in b.draws[1:]:
        for v in d:
            assert round(v, 2) == pytest.approx(v, abs=1e-6)

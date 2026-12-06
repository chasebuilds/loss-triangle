"""Mack standard errors: structure and properties beyond the published validation."""

import math

import pytest
from helpers import TRI

from loss_triangle.mack import mack
from loss_triangle.reference import rows as ta


def test_no_variance_when_ratios_are_constant():
    rows = [[100.0 * (i + 1) * 1.4**k for k in range(5 - i)] for i in range(5)]
    m = mack(rows)
    assert all(s == pytest.approx(0, abs=1e-6) for s in m.se) and m.total_se == pytest.approx(
        0, abs=1e-6)


def test_oldest_origin_has_zero_error():
    m = mack(ta())
    assert m.se[0] == 0 and m.reserve[0] == 0


def test_se_squares_add_up_from_process_and_parameter():
    m = mack(ta())
    for s, p, q in zip(m.se, m.process_se, m.parameter_se, strict=True):
        assert s**2 == pytest.approx(p**2 + q**2)


def test_total_exceeds_root_sum_of_squares():
    # Parameter error is shared across origins, so the covariance terms are positive.
    m = mack(ta())
    assert m.total_se > math.sqrt(sum(s**2 for s in m.se))


def test_last_sigma_uses_mack_extrapolation():
    m = mack(ta())
    s = m.sigma2
    assert s[-1] == pytest.approx(min(s[-2] ** 2 / s[-3], s[-3], s[-2]))


def test_sigma_from_ratio_spread():
    m = mack(TRI)
    f0 = m.factors[0]
    pairs = [(100, 150), (110, 170), (120, 175)]
    assert m.sigma2[0] == pytest.approx(sum(a * (b / a - f0) ** 2 for a, b in pairs) / 2)


def test_cv_none_when_no_reserve():
    m = mack(ta())
    assert m.cv[0] is None and m.cv[-1] == pytest.approx(m.se[-1] / m.reserve[-1])
    assert m.total_cv == pytest.approx(m.total_se / m.total_reserve)


def test_scaling_the_triangle_scales_the_errors():
    a = mack(ta())
    b = mack([[v * 3 for v in r] for r in ta()])
    assert b.total_se == pytest.approx(3 * a.total_se)
    assert b.factors == pytest.approx(a.factors)


def test_ultimates_match_chain_ladder():
    from loss_triangle.methods import chain_ladder

    m = mack(ta())
    assert chain_ladder(ta(), m.factors, 1.0).ultimate == pytest.approx(m.ultimate)


def test_two_row_triangle_does_not_crash():
    m = mack([[100.0, 150.0], [120.0]])
    assert m.ultimate[1] == pytest.approx(180.0) and m.total_se == 0.0

"""Validation against a published triangle: Taylor and Ashe (1983) data as analysed by
Mack (1993). Every published factor, reserve and standard error must match within the
published rounding."""

import pytest

from loss_triangle.bootstrap import odp_bootstrap
from loss_triangle.cli import main
from loss_triangle.mack import mack
from loss_triangle.methods import average, chain_ladder
from loss_triangle.reference import (
    FACTORS,
    RESERVES,
    SE,
    TAYLOR_ASHE,
    TOTAL_RESERVE,
    TOTAL_SE,
    checks,
    rows,
)

CHECKS = checks()


def test_triangle_is_ten_by_ten():
    assert [len(r) for r in TAYLOR_ASHE] == list(range(10, 0, -1))
    assert TAYLOR_ASHE[0][0] == 357848 and TAYLOR_ASHE[-1] == (344014,)


def test_check_count():
    assert len(CHECKS) == len(FACTORS) + len(RESERVES) + len(SE) + 2 == 31


@pytest.mark.parametrize("check", CHECKS, ids=[c.name for c in CHECKS])
def test_published_figure_matches(check):
    assert check.ok, (check.published, check.computed)


def test_totals_are_sums_of_published_rows():
    assert sum(RESERVES) == pytest.approx(TOTAL_RESERVE, abs=5)


def test_mack_total_cv_is_thirteen_percent():
    assert round(mack(rows()).total_cv, 2) == 0.13


def test_chain_ladder_module_agrees_with_mack_module():
    f = [x for x in average(rows(), "volume") if x is not None]
    p = chain_ladder(rows(), f, 1.0)
    assert p.total_unpaid == pytest.approx(TOTAL_RESERVE, abs=1)


def test_bootstrap_mean_is_close_to_chain_ladder():
    b = odp_bootstrap(rows(), 400, 7)
    assert b is not None
    assert b.mean == pytest.approx(TOTAL_RESERVE, rel=0.03)


def test_bootstrap_spread_is_the_same_order_as_mack():
    # ODP and Mack are different models; on this triangle their prediction errors are of
    # the same size, so a gross error in either would show here.
    b = odp_bootstrap(rows(), 400, 7)
    assert b is not None
    assert 0.9 * TOTAL_SE < b.sd < 1.5 * TOTAL_SE


def test_validate_command(capsys):
    assert main(["validate"]) == 0
    out = capsys.readouterr().out
    assert "31 of 31 figures match" in out and "MISMATCH" not in out


def test_validate_detects_a_wrong_figure(monkeypatch, capsys):
    import loss_triangle.reference as ref

    monkeypatch.setattr(ref, "TOTAL_SE", 2_400_000)
    assert main(["validate"]) == 1
    assert "MISMATCH" in capsys.readouterr().out

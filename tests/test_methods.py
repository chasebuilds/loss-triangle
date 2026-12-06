"""Age-to-age factors, averages, selection, tails, chain-ladder, BF and Cape Cod by hand."""

import math

import pytest
from helpers import TRI

from loss_triangle.methods import (
    AVERAGE_LABELS,
    all_averages,
    average,
    bornhuetter_ferguson,
    cape_cod,
    cape_cod_elr,
    cdfs,
    chain_ladder,
    exponential_tail,
    link_ratios,
    select,
    tail_for,
)

AGES = [12, 24, 36, 48]


def test_link_ratios():
    r = link_ratios(TRI)
    assert r[0] == pytest.approx([1.5, 1.1, 170 / 165])
    assert r[1] == pytest.approx([170 / 110, 1.1]) and r[2] == pytest.approx([175 / 120])
    assert r[3] == []


def test_link_ratio_none_on_zero():
    assert link_ratios([[0.0, 5.0]]) == [[None]]


def test_volume_weighted():
    v = average(TRI, "volume")
    assert v[0] == pytest.approx((150 + 170 + 175) / (100 + 110 + 120))
    assert v[1] == pytest.approx((165 + 187) / (150 + 170))
    assert v[2] == pytest.approx(170 / 165)


def test_simple_average():
    s = average(TRI, "simple")
    assert s[0] == pytest.approx((1.5 + 170 / 110 + 175 / 120) / 3)


@pytest.mark.parametrize("method", ["volume_latest", "simple_latest"])
def test_latest_n_uses_most_recent_origins(method):
    got = average(TRI, method, n=2)[0]
    if method == "volume_latest":
        assert got == pytest.approx((170 + 175) / (110 + 120))
    else:
        assert got == pytest.approx((170 / 110 + 175 / 120) / 2)


def test_medial_drops_high_and_low():
    rows = [[100.0, 120.0], [100.0, 150.0], [100.0, 130.0], [100.0, 110.0], [100.0]]
    assert average(rows, "medial_latest", n=4)[0] == pytest.approx(1.25)
    # Fewer than three ratios: plain mean.
    assert average(rows[:2] + [[1.0]], "medial_latest", n=4)[0] == pytest.approx(1.35)


def test_all_averages_has_every_method():
    assert set(all_averages(TRI, 3)) == set(AVERAGE_LABELS)


@pytest.mark.parametrize("method", list(AVERAGE_LABELS))
def test_constant_development_gives_that_factor(method):
    rows = [[100.0 * (i + 1) * 1.5**k for k in range(4 - i)] for i in range(4)]
    assert all(f == pytest.approx(1.5) for f in average(rows, method, 3))


def test_exclusion_mask_removes_ratios():
    v = average(TRI, "volume", excluded=lambda i, k: i == 0)
    assert v[0] == pytest.approx((170 + 175) / (110 + 120)) and v[2] is None


def test_select_overrides_and_missing():
    sel, src = select([1.5, None, 1.02], AGES, {(24, 36): 1.1})
    assert sel == [1.5, 1.1, 1.02] and src == ["average", "user", "average"]
    sel, src = select([1.5, None, 1.02], AGES, {})
    assert sel[1] == 1.0 and src[1] == "none"


def test_cdfs():
    assert cdfs([2.0, 1.5, 1.1], 1.05) == pytest.approx([2 * 1.5 * 1.1 * 1.05,
                                                        1.5 * 1.1 * 1.05, 1.1 * 1.05, 1.05])


def test_exponential_tail_recovers_known_decay():
    a, b = -1.0, -0.5
    sel = [1 + math.exp(a + b * k) for k in range(8)]
    ages = [12 * (k + 1) for k in range(9)]
    t = exponential_tail(sel, ages, 12)
    assert t.a == pytest.approx(a) and t.b == pytest.approx(b) and t.r2 == pytest.approx(1)
    expected = 1.0
    for k in range(8, 200):
        f = 1 + math.exp(a + b * k)
        if f - 1 < 1e-6:
            break
        expected *= f
    assert t.factor == pytest.approx(expected) and t.factor > 1
    assert t.beyond[0] == (ages[-1], pytest.approx(1 + math.exp(a + b * 8)))


def test_exponential_tail_fit_from_skips_early_ages():
    sel = [5.0] + [1 + math.exp(-1 - 0.5 * k) for k in range(1, 8)]
    ages = [12 * (k + 1) for k in range(9)]
    assert exponential_tail(sel, ages, 24).b == pytest.approx(-0.5)
    assert len(exponential_tail(sel, ages, 24).points) == 7


def test_exponential_tail_needs_three_points():
    t = exponential_tail([1.5, 1.0, 1.0], [12, 24, 36, 48], 12)
    assert t.factor == 1.0 and "fewer than 3" in t.note


def test_exponential_tail_rejects_growth():
    sel = [1.01, 1.02, 1.04, 1.08]
    t = exponential_tail(sel, [12, 24, 36, 48, 60], 12)
    assert t.factor == 1.0 and "do not decay" in t.note and t.b > 0


@pytest.mark.parametrize("method,value,factor", [("none", 1.3, 1.0), ("value", 1.03, 1.03)])
def test_tail_for_simple_methods(method, value, factor):
    assert tail_for(method, value, [1.5, 1.1], [12, 24, 36], 12).factor == factor


def test_chain_ladder_by_hand():
    sel = [1.5, 1.1, 1.03]
    p = chain_ladder(TRI, sel, 1.0)
    assert p.latest == [170.0, 187.0, 175.0, 130.0]
    assert p.ultimate == pytest.approx([170.0, 187 * 1.03, 175 * 1.1 * 1.03,
                                        130 * 1.5 * 1.1 * 1.03])
    assert p.total_unpaid == pytest.approx(sum(p.ultimate) - sum(p.latest))


def test_chain_ladder_tail_scales_every_origin():
    a = chain_ladder(TRI, [1.5, 1.1, 1.03], 1.0)
    b = chain_ladder(TRI, [1.5, 1.1, 1.03], 1.02)
    assert [y / x for x, y in zip(a.ultimate, b.ultimate, strict=True)] == pytest.approx(
        [1.02] * 4)


def test_bornhuetter_ferguson_formula():
    cdf = [1.0, 1.03, 1.133, 1.7]
    prem = [200.0, 220.0, 240.0, 260.0]
    p = bornhuetter_ferguson(TRI, cdf, prem, 0.7)
    for i, r in enumerate(TRI):
        assert p.ultimate[i] == pytest.approx(r[-1] + prem[i] * 0.7 * (1 - 1 / cdf[i]))
    assert p.ultimate[0] == 170.0


def test_bf_takes_a_list_of_loss_ratios():
    p = bornhuetter_ferguson(TRI, [1.0, 2.0, 2.0, 2.0], [100.0] * 4, [0.5, 0.6, 0.7, 0.8])
    assert p.unpaid == pytest.approx([0.0, 30.0, 35.0, 40.0])


def test_cape_cod_elr_is_losses_over_used_up_premium():
    cdf = [1.0, 1.25, 2.0, 4.0]
    prem = [200.0, 200.0, 200.0, 200.0]
    elr = cape_cod_elr(TRI, cdf, prem)
    assert elr == pytest.approx((170 + 187 + 175 + 130) / (200 + 160 + 100 + 50))
    p, e = cape_cod(TRI, cdf, prem)
    assert e == elr and p.method == "cape-cod"


def test_cape_cod_equals_chain_ladder_when_loss_ratios_are_uniform():
    # If every origin's latest / used-up premium equals the same ELR, CC gives CL.
    cdf = [1.0, 1.25, 2.0, 4.0]
    latest = [r[-1] for r in TRI]
    prem = [x * c / 0.8 for x, c in zip(latest, cdf, strict=True)]
    p, elr = cape_cod(TRI, cdf, prem)
    assert elr == pytest.approx(0.8)
    assert p.ultimate == pytest.approx([x * c for x, c in zip(latest, cdf, strict=True)])


def test_bf_with_full_credibility_limits():
    # CDF of 1 means fully developed: BF ultimate equals latest whatever the premium.
    p = bornhuetter_ferguson(TRI, [1.0] * 4, [1e9] * 4, 5.0)
    assert p.ultimate == [r[-1] for r in TRI]

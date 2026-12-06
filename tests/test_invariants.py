"""Invariants that must hold for every segment and origin of the demo."""

import pytest
from test_demo import AN

from loss_triangle.bootstrap import PERCENTILES

CELLS = [(seg, i) for seg in AN.segments for i in range(len(AN.origin_labels))]
IDS = [f"{seg}-{AN.origin_labels[i]}" for seg, i in CELLS]


@pytest.mark.parametrize("seg,i", CELLS, ids=IDS)
def test_chain_ladder_is_latest_times_cdf(seg, i):
    s = AN.segments[seg]
    for b in ("paid", "incurred"):
        p = s.cl[b]
        assert p.ultimate[i] == pytest.approx(p.latest[i] * p.cdf[i])
        assert p.cdf[i] == pytest.approx(s.exhibit[b].cdf[len(s.tri[b].rows[i]) - 1])


@pytest.mark.parametrize("seg,i", CELLS, ids=IDS)
def test_bf_ultimate_reproduces_from_its_parts(seg, i):
    s = AN.segments[seg]
    p = s.bf["incurred"]
    expected = p.latest[i] + s.premium[i] * s.apriori[i] * (1 - 1 / p.cdf[i])
    assert p.ultimate[i] == pytest.approx(expected)


@pytest.mark.parametrize("seg,i", CELLS, ids=IDS)
def test_counts_are_consistent(seg, i):
    rep, clo = AN.segments[seg].tri["reported"].rows[i], AN.segments[seg].tri["closed"].rows[i]
    assert all(b >= a for a, b in zip(rep, rep[1:], strict=False))
    assert all(c <= r for c, r in zip(clo, rep, strict=True))


@pytest.mark.parametrize("seg,i", CELLS, ids=IDS)
def test_bootstrap_origin_mean_tracks_chain_ladder(seg, i):
    s = AN.segments[seg]
    cl = s.cl["paid"].unpaid[i]
    mean, sd = s.boot.origin_mean[i], s.boot.origin_sd[i]
    assert abs(mean - cl) <= 0.2 * sd + 0.06 * abs(cl) + 1000


@pytest.mark.parametrize("seg,i", CELLS, ids=IDS)
def test_mack_error_parts(seg, i):
    m = AN.segments[seg].mack["paid"]
    assert m.se[i] >= m.process_se[i] >= 0 and m.se[i] >= m.parameter_se[i] >= 0


@pytest.mark.parametrize("seg", list(AN.segments))
def test_bootstrap_percentiles_ordered(seg):
    p = AN.segments[seg].boot.percentiles()
    assert [p[q] for q in PERCENTILES] == sorted(p.values())


@pytest.mark.parametrize("seg", list(AN.segments))
def test_bootstrap_sd_same_order_as_mack(seg):
    s = AN.segments[seg]
    assert 0.6 < s.boot.sd / s.mack["paid"].total_se < 1.6

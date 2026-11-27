import numpy as np
import pandas as pd
import pytest

from scoring.normalize import percentile_in_group, piecewise, role_prior, shrink_rate, shrink_toward


def test_shrink_rate_zero_minutes_returns_prior():
    assert shrink_rate(pd.Series([0.0]), pd.Series([0.0]), 0.3, 6).iloc[0] == pytest.approx(0.3)


def test_shrink_rate_monotone_in_events():
    r = shrink_rate(pd.Series([0, 1, 2, 5]), pd.Series([900] * 4), 0.2, 6)
    assert r.is_monotonic_increasing and r.iloc[0] < r.iloc[-1]


def test_shrink_rate_large_sample_close_to_raw():
    assert shrink_rate(pd.Series([30]), pd.Series([27000]), 0.1, 6).iloc[0] == pytest.approx(30 / 300, rel=0.03)


def test_shrink_toward():
    out = shrink_toward(pd.Series([1.0, 1.0, 1.0]), pd.Series([0.0, 6.0, 600.0]), 0.0, 6)
    assert out.iloc[0] == 0 and out.iloc[1] == pytest.approx(0.5) and out.iloc[2] == pytest.approx(1, abs=0.01)


def test_percentile_ties_are_50():
    p = percentile_in_group(pd.Series([1.0] * 40), pd.Series(["A"] * 40))
    assert (p == 50).all()


def test_percentile_order_and_inverse():
    v = pd.Series(range(40), dtype=float)
    g = pd.Series(["A"] * 40)
    assert percentile_in_group(v, g).is_monotonic_increasing
    assert percentile_in_group(v, g, higher_is_better=False).is_monotonic_decreasing
    assert percentile_in_group(v, g).between(0, 100).all()


def test_percentile_small_group_uses_population():
    v = pd.Series(list(range(39)) + [100], dtype=float)
    g = pd.Series(["A"] * 39 + ["B"])
    assert percentile_in_group(v, g).iloc[-1] > 95


def test_percentile_nan_is_neutral():
    p = percentile_in_group(pd.Series([np.nan] + list(range(39)), dtype=float), pd.Series(["A"] * 40))
    assert p.iloc[0] == 50 and p.notna().all()


def test_percentile_keeps_index():
    v = pd.Series([3.0, 1.0, 2.0], index=[10, 20, 30])
    p = percentile_in_group(v, pd.Series(["A"] * 3, index=[10, 20, 30]), min_group=1)
    assert list(p.index) == [10, 20, 30] and p[10] > p[30] > p[20]


def test_piecewise():
    out = piecewise(pd.Series([10, 17, 18, 24, 40], dtype=float), [[17, 55], [19, 75], [24, 100]])
    assert list(out) == [55, 55, 65, 100, 100]


def test_piecewise_nan_passthrough():
    assert np.isnan(piecewise(pd.Series([np.nan]), [[17, 55], [24, 100]]).iloc[0])


def test_role_prior():
    pr = role_prior(pd.Series([2, 0, 0]),pd.Series([900, 900, 0]), pd.Series(["A", "A", "B"]))
    assert pr.iloc[0] == pytest.approx(0.1) and pr.iloc[2] == pytest.approx(0.1)   # B has no minutes → global

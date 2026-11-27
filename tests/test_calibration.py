import pytest

from conftest import ctx_with_pairs
from scoring.calibration import estimate_coefficients
from scoring.prepare import prepare
from scoring.sources.transfermarkt import load_tables


def test_youth_cap_applies(cfg):
    r = estimate_coefficients(ctx_with_pairs("P2", 200, 0.2, 0.4, cfg)).set_index("tier").loc["P2"]
    assert r.raw_estimate == pytest.approx(2.0) and r.used == 0.85 and r.pairs == 200


def test_few_pairs_use_prior(cfg):
    r = estimate_coefficients(ctx_with_pairs("B", 2, 0.1, 0.3, cfg)).set_index("tier").loc["B"]
    assert r.used == cfg["coef_prior"]["B"]


def test_blend_formula(cfg):
    r = estimate_coefficients(ctx_with_pairs("C", 100, 0.2, 0.3, cfg)).set_index("tier").loc["C"]
    assert r.used == pytest.approx((100 * 1.5 + 100 * cfg["coef_prior"]["C"]) / 200)


def test_every_tier_listed_and_d_is_one(cfg):
    df = estimate_coefficients(ctx_with_pairs("C", 5, 0.2, 0.3, cfg)).set_index("tier")
    assert set(cfg["coef_prior"]) <= set(df.index)
    assert df.loc["D", "used"] == 1.0
    assert df.loc["A", "pairs"] == 0


def test_zero_production_in_x_falls_back_to_prior(cfg):
    r = estimate_coefficients(ctx_with_pairs("C", 100, 0.0, 0.3, cfg)).set_index("tier").loc["C"]
    assert r.used == cfg["coef_prior"]["C"]


def test_real_db_coefficients_sane(real_db, cfg):
    ctx = prepare(load_tables(real_db), cfg, 2026)
    df = estimate_coefficients(ctx).set_index("tier")
    assert df.loc["C", "pairs"] >= 600 and (df.used > 0).all()
    assert (df.loc[cfg["youth_tiers"], "used"] <= 0.85).all()

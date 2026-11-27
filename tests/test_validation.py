import pytest

from conftest import ATT1_ID, DC1_ID, NOSTAT_ID, YOUNG_ID
from scoring.sources.transfermarkt import load_tables
from scoring.validation import build_features, build_target, run_validation


def test_features_use_no_future_data(mini_db, cfg):
    res = build_features(load_tables(mini_db), cfg, 2025)
    assert res.ctx.as_of == 2025 and res.ctx.stats.season_end.max() <= 2025


def test_features_shift_under_years(mini_db, cfg):
    res = build_features(load_tables(mini_db), cfg, 2025)
    assert res.ctx.config["under_years"] == [2005, 2006, 2007]
    assert res.ctx.config["age_reference_date"] == "2026-01-01"


def test_target_is_next_season_d_share(mini_db, cfg):
    y = build_target(load_tables(mini_db), cfg, 2026)
    assert y[ATT1_ID] == pytest.approx(2500 / 3060) and y[NOSTAT_ID] == 0 and y.between(0, 1).all()


def test_validation_shape_real(real_db, cfg):
    v = run_validation(real_db, cfg)
    assert {"metric", "aggregate", "regression"} <= set(v.scope)
    assert v.spearman.dropna().between(-1, 1).all()
    assert (v[(v.scope == "metric") & (v.role_group == "ALL")].n > 2000).all()
    tit = v[(v.scope == "metric") & (v.name == "titolarita") & (v.role_group == "ALL")].spearman.iloc[0]
    assert tit > 0.2       # coach trust last season must predict next season's minutes


def test_spearman_matches_rank_definition():
    import pandas as pd
    from scoring.validation import spearman
    a = pd.Series([1, 2, 3, 4, 5.0])
    assert spearman(a, a ** 3) == pytest.approx(1.0) and spearman(a, -a) == pytest.approx(-1.0)


def test_review_contract_shifted_and_excluded(mini_db, real_db, cfg):
    """Final review #4: contract thresholds shift with as_of and the 2026 deadline snapshot is not validated."""
    res = build_features(load_tables(mini_db), cfg, 2025)
    assert res.ctx.config["contract"]["free_until"] == "2025-06-30"
    assert 2026 in res.ctx.config["contract"]["by_year"]
    v = run_validation(real_db, cfg)
    assert "contratto" not in set(v.name)

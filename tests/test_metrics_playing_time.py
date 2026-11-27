import pytest

from conftest import DC1_ID, DC2_ID, MOVER_ID, NOSTAT_ID, ZERO_ID, add_minutes, raw_of, score_of


def test_titolarita_more_minutes_not_lower(mini_tables, cfg):
    more = add_minutes(mini_tables, DC2_ID, 2026, 900)
    assert score_of("titolarita", more, cfg, DC2_ID) >= score_of("titolarita", mini_tables, cfg, DC2_ID)
    assert raw_of("titolarita", more, cfg, DC2_ID) > raw_of("titolarita", mini_tables, cfg, DC2_ID)


def test_titolarita_zero_minutes_is_zero_raw(ctx_mini, cfg):
    assert raw_of("titolarita", ctx_mini, cfg, ZERO_ID) == 0
    assert raw_of("titolarita", ctx_mini, cfg, NOSTAT_ID) == 0


def test_titolarita_mover_equals_full_season(ctx_mini, cfg):
    assert raw_of("titolarita", ctx_mini, cfg, MOVER_ID) == pytest.approx(3030 / 3060, abs=0.01)


def test_titolarita_level_weighted(ctx_mini, cfg):
    # DC1: 2026 D share 3000/3060, 2025 C share 2400/(28*90) * level C; decay-weighted mean
    d, c = 3000 / 3060, 2400 / 2520 * cfg["level"]["C"]
    exp = (d * 1 + c * 0.55) / 1.55
    assert raw_of("titolarita", ctx_mini, cfg, DC1_ID) == pytest.approx(exp, rel=1e-6)


def test_career_level_c_beats_d(ctx_mini, cfg):
    assert raw_of("livello_carriera", ctx_mini, cfg, DC1_ID) > raw_of("livello_carriera", ctx_mini, cfg, MOVER_ID)


def test_career_level_no_seasons_zero(ctx_mini, cfg):
    assert raw_of("livello_carriera", ctx_mini, cfg, NOSTAT_ID) == 0


def test_primavera_counts_less_than_d(cfg):
    assert cfg["level"]["P1"] < cfg["level"]["D"] and cfg["level"]["P2"] < cfg["level"]["P1"]


def test_minutes_per_app_zero_apps_neutral(ctx_mini, cfg):
    assert 0 < raw_of("minuti_per_presenza", ctx_mini, cfg, ZERO_ID) < 90


def test_minutes_per_app_monotone(mini_tables, cfg):
    assert raw_of("minuti_per_presenza", add_minutes(mini_tables, DC2_ID, 2026, 100), cfg, DC2_ID) > \
        raw_of("minuti_per_presenza", mini_tables, cfg, DC2_ID)

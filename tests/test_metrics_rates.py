import pytest

from conftest import (ATT1_ID, ATT2_ID, DC1_ID, NOSTAT_ID, add_cards, add_goals, add_assists, prior_for, raw_of,
                      score_of)


def test_goals_monotone(mini_tables, cfg):
    assert score_of("gol_90", add_goals(mini_tables, ATT1_ID, 2026, 5), cfg, ATT1_ID) >= \
        score_of("gol_90", mini_tables, cfg, ATT1_ID)
    assert raw_of("gol_90", add_goals(mini_tables, ATT1_ID, 2026, 5), cfg, ATT1_ID) > \
        raw_of("gol_90", mini_tables, cfg, ATT1_ID)


def test_assists_monotone(mini_tables, cfg):
    assert raw_of("assist_90", add_assists(mini_tables, ATT1_ID, 2026, 3), cfg, ATT1_ID) > \
        raw_of("assist_90", mini_tables, cfg, ATT1_ID)


def test_small_sample_shrunk(ctx_mini, cfg):
    assert raw_of("gol_90", ctx_mini, cfg, ATT2_ID) < 2 / (200 / 90)


def test_zero_minutes_is_role_prior(ctx_mini, cfg):
    group = ctx_mini.role_groups[NOSTAT_ID]
    assert raw_of("gol_90", ctx_mini, cfg, NOSTAT_ID) == pytest.approx(prior_for(ctx_mini, group, "goals"))


def test_mini_db_uses_prior_coefficients(ctx_mini, cfg):
    assert ctx_mini.coefficients["C"] == cfg["coef_prior"]["C"]     # mini DB: too few pairs → prior


def test_discipline_more_cards_lower_score(mini_tables, cfg):
    assert score_of("disciplina", add_cards(mini_tables, DC1_ID, 2026, 5), cfg, DC1_ID) <= \
        score_of("disciplina", mini_tables, cfg, DC1_ID)
    assert raw_of("disciplina", add_cards(mini_tables, DC1_ID, 2026, 5), cfg, DC1_ID) > \
        raw_of("disciplina", mini_tables, cfg, DC1_ID)

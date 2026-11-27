import numpy as np

from conftest import (ATT1_ID, POR1_ID, POR2_ID, add_clean_sheets, add_goals_conceded, metric_out, raw_of,
                      score_of)


def test_on_off_better_keeper_positive(ctx_mini, cfg):
    assert raw_of("por_con_senza", ctx_mini, cfg, POR1_ID) > 0 > raw_of("por_con_senza", ctx_mini, cfg, POR2_ID)


def test_fewer_goals_against_not_lower(mini_tables, cfg):
    better = add_goals_conceded(mini_tables, POR1_ID, 2026, -5)
    assert score_of("por_gol_subiti", better, cfg, POR1_ID) >= score_of("por_gol_subiti", mini_tables, cfg, POR1_ID)
    assert raw_of("por_gol_subiti", better, cfg, POR1_ID) < raw_of("por_gol_subiti", mini_tables, cfg, POR1_ID)


def test_more_clean_sheets_not_lower(mini_tables, cfg):
    more = add_clean_sheets(mini_tables, POR1_ID, 2026, 3)
    assert score_of("por_clean_sheet", more, cfg, POR1_ID) >= score_of("por_clean_sheet", mini_tables, cfg, POR1_ID)
    assert raw_of("por_clean_sheet", more, cfg, POR1_ID) > raw_of("por_clean_sheet", mini_tables, cfg, POR1_ID)


def test_gk_metrics_neutral_for_outfield(ctx_mini, cfg):
    for m in ("por_con_senza", "por_gol_subiti", "por_clean_sheet"):
        out = metric_out(m, ctx_mini, cfg)
        assert out.score[ATT1_ID] == 50 and np.isnan(out.raw[ATT1_ID])

from datetime import date

import numpy as np
import pytest

from conftest import (ATT1_ID, DC1_ID, NOSTAT_ID, POR1_ID, YOUNG_ID, add_minutes, metric_out, raw_of,
                      synthetic_players_ctx)
from scoring.metrics.market import contract_score


def test_under_years(ctx_mini, cfg):
    s = metric_out("fascia_under", ctx_mini, cfg).score
    assert s[YOUNG_ID] == 100 and s[ATT1_ID] == 0 and s[NOSTAT_ID] == 0


def test_age_curve_values(cfg):
    ctx = synthetic_players_ctx(cfg, [("ATT", 24.0), ("ATT", 35.0), ("ATT", np.nan), ("POR", 26.0), ("POR", 37.0)])
    s = metric_out("eta", ctx, cfg).score.tolist()
    assert s == [100, 40, 50, 100, 40]


@pytest.mark.parametrize("deadline,exp", [(date(2026, 6, 30), 100), (date(2025, 6, 30), 100), (None, 70),
                                          (date(2026, 12, 31), 40), (date(2027, 7, 30), 40),
                                          (date(2028, 6, 30), 20)])
def test_contract(deadline, exp, cfg):
    assert contract_score(deadline, cfg["contract"]) == exp


def test_contract_metric_on_players(ctx_mini, cfg):
    s = metric_out("contratto", ctx_mini, cfg).score
    assert s[DC1_ID] == 40 and s[ATT1_ID] == 100 and s[NOSTAT_ID] == 70


def test_trajectory_more_recent_minutes_not_lower(mini_tables, cfg):
    assert raw_of("traiettoria", add_minutes(mini_tables, DC1_ID, 2026, -1500), cfg, DC1_ID) <= \
        raw_of("traiettoria", mini_tables, cfg, DC1_ID)


def test_trajectory_single_season_neutral(mini_tables, ctx_mini, cfg):
    assert raw_of("traiettoria", ctx_mini, cfg, POR1_ID) == 0
    assert raw_of("traiettoria", ctx_mini, cfg, NOSTAT_ID) == 0


def test_trajectory_rising_positive(ctx_mini, cfg):
    # YOUNG: 2025 P2 1800'/22 rounds * 0.70 = 0.64 ; 2026 D 1200'/3060 = 0.39 → falling in level-weighted terms
    # ATT1: 2025 D 2000', 2026 D 2500' → rising
    assert raw_of("traiettoria", ctx_mini, cfg, ATT1_ID) > 0


def test_reliability_bounds_and_missing(ctx_mini, cfg):
    out = metric_out("affidabilita", ctx_mini, cfg)
    assert out.raw.between(0, 1).all()
    # no seasons → mean of the same-role players' per-player means; no such player → population mean
    ps = ctx_mini.player_seasons.merge(ctx_mini.players[["player_id", "role_group"]])
    ps = ps.assign(r=(ps.share / 0.6).clip(upper=1))
    same = ps[ps.role_group == ctx_mini.role_groups[NOSTAT_ID]]
    pool = same if len(same) else ps
    assert out.raw[NOSTAT_ID] == pytest.approx(pool.groupby("player_id").r.mean().mean())


def test_height_missing_neutral(ctx_mini, cfg):
    assert metric_out("altezza", ctx_mini, cfg).score[NOSTAT_ID] == 50

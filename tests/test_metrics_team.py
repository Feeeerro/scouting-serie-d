from conftest import ATT1_ID, DC1_ID, DC2_ID, NOSTAT_ID, metric_out, raw_of, score_of, set_all_ga_equal, set_team_ga


def test_better_defence_higher_score(mini_tables, cfg):
    worse = set_team_ga(mini_tables, "T1", 2026, delta=20)
    assert score_of("difesa_squadra", worse, cfg, DC1_ID) <= score_of("difesa_squadra", mini_tables, cfg, DC1_ID)
    assert raw_of("difesa_squadra", worse, cfg, DC1_ID) < raw_of("difesa_squadra", mini_tables, cfg, DC1_ID)


def test_involvement_scales_credit(mini_tables, cfg):
    t = set_team_ga(set_team_ga(set_team_ga(mini_tables, "T1", 2026, to=30), "T3", 2026, to=30), "T2", 2026, to=60)
    assert raw_of("difesa_squadra", t, cfg, DC1_ID) > raw_of("difesa_squadra", t, cfg, DC2_ID) > 0


def test_no_serie_d_is_neutral(ctx_mini, cfg):
    assert raw_of("difesa_squadra", ctx_mini, cfg, NOSTAT_ID) == 0


def test_equal_ga_in_group_no_nan(mini_tables, cfg):
    t = set_all_ga_equal(set_all_ga_equal(mini_tables, 2025), 2026)
    out = metric_out("difesa_squadra", t, cfg)
    assert out.score.notna().all() and (out.raw == 0).all()


def test_points_and_goals_for(ctx_mini, cfg):
    # T1 is first with most goals scored in 2026 → ATT1 (T1 both seasons) gets positive credit
    assert raw_of("punti_squadra", ctx_mini, cfg, ATT1_ID) > 0
    assert raw_of("attacco_squadra", ctx_mini, cfg, ATT1_ID) > 0


def test_review_equal_values_rounding_gives_zero(mini_tables, cfg):
    """Final review #5: GA=1 for every team over 34 matches must give z = 0 (float rounding)."""
    t = set_all_ga_equal(set_all_ga_equal(mini_tables, 2025, value=1), 2026, value=1)
    assert (metric_out("difesa_squadra", t, cfg).raw == 0).all()

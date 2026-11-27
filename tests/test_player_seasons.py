import pytest

from conftest import DC1_ID, MOVER_ID, ZERO_ID, YOUNG_ID, NOSTAT_ID
from scoring.prepare import prepare
from scoring.sources.transfermarkt import load_tables


@pytest.fixture(scope="module")
def ps(mini_db, cfg):
    return prepare(load_tables(mini_db), cfg, 2026).player_seasons


def test_mover_share_not_penalised(ps):
    r = ps[(ps.player_id == MOVER_ID) & (ps.season_end == 2026)]
    assert len(r) == 1
    r = r.iloc[0]
    assert r.rounds == 34 and r.share == pytest.approx(3030 / (34 * 90))
    assert r.minutes == 3030          # the cup row is excluded


def test_share_capped_and_window(ps):
    assert ps.share.between(0, 1).all()
    assert ps.season_end.between(2023, 2026).all()
    assert not ps.tier.isin(["COPPA", "ALTRO"]).any()


def test_decay_and_level(ps, cfg):
    r = ps[(ps.player_id == DC1_ID) & (ps.season_end == 2025)].iloc[0]
    assert r.tier == "C" and r.level == cfg["level"]["C"] and r.decay == pytest.approx(0.55)


def test_non_d_rounds_max_of_observed_and_tier_minimum(ps, cfg):
    r = ps[(ps.player_id == YOUNG_ID) & (ps.season_end == 2025)].iloc[0]
    assert r.tier == "P2" and r.rounds == max(22, cfg["rounds"]["tier_min"]["P2"])


def test_zero_minute_player_has_share_zero(ps):
    z = ps[ps.player_id == ZERO_ID]
    assert len(z) == 1 and z.share.eq(0).all()


def test_player_without_stats_absent(ps):
    assert NOSTAT_ID not in set(ps.player_id)


def test_cards_weighted(ps):
    r = ps[(ps.player_id == DC1_ID) & (ps.season_end == 2026)].iloc[0]
    assert r.cards_w == 6


def test_review_rounds_use_tier_minimum(ps, cfg):
    """Final review #2: partial rosters underestimate rounds; C uses at least the configured 38."""
    r = ps[(ps.player_id == DC1_ID) & (ps.season_end == 2025)].iloc[0]
    assert r.rounds == cfg["rounds"]["tier_min"]["C"] == 38


def test_review_zero_matches_standings_no_nan(mini_tables, cfg):
    """Final review: a standings row with matches = 0 must not produce inf/NaN shares."""
    t = {k: v.copy() for k, v in mini_tables.items()}
    st = t["standings"]
    st.loc[(st.team_id == 101) & (st.season == "25/26"), "matches"] = 0
    p = prepare(t, cfg, 2026).player_seasons
    assert p.share.notna().all() and p.share.between(0, 1).all() and (p.rounds > 0).all()

from datetime import date

import numpy as np
import pytest

from conftest import MOVER_ID, NOSTAT_ID, ZERO_ID, GENX_ID, DC2_ID
from scoring.prepare import (age_at, classify_competition, clean_height, map_role, normalize_season,
                             parse_deadline, prepare)
from scoring.sources.transfermarkt import load_tables


@pytest.mark.parametrize("s,exp", [("25/26", 2026), ("14/15", 2015), ("98/99", 1999), ("99/00", 2000),
                                   ("2025", 2025), (None, None), ("", None)])
def test_normalize_season(s, exp):
    assert normalize_season(s) == exp


@pytest.mark.parametrize("name,tier", [
    ("Serie D - G", "D"), ("Serie C - B", "C"), ("Serie B", "B"), ("Serie A", "A"), ("Primavera 1", "P1"),
    ("Primavera 2 - A", "P2"), ("Primavera B", "P_OLD"), ("Under 17 - A", "U17"), ("Under 18", "U18"),
    ("Under 17 - Fase Finale", "COPPA"), ("Coppa Serie D", "COPPA"), ("Play-off Serie D", "COPPA"),
    ("Serie D play-out", "COPPA"), ("Taça de Portugal", "COPPA"), ("Kupa e Shqipërisë", "COPPA"), ("Kategoria Superiore", "ESTERO_2"),("ÖFB-Cup", "COPPA"),
    ("Premier League", "ESTERO_1"), ("Kadetska liga", "U18"), ("Camp. Sammarinese", "ESTERO_2"), (None, "ALTRO")])
def test_classify_competition(cfg, name, tier):
    assert classify_competition(name, cfg["competition_rules"]) == tier


@pytest.mark.parametrize("pos,exp", [("Portiere", ("POR", False)), ("Mediano", ("MED", False)),
                                     ("Centrocampista", ("CEN", False)), ("Seconda punta", ("SP", False)),
                                     ("Punta centrale", ("ATT", False)), ("Difesa", ("DC", True)),
                                     ("Centrocampo", ("CEN", True)), ("Attacco", ("ATT", True)),
                                     ("Esterno di destra", ("EST", False)), ("Libero", ("GEN", True)),
                                     (None, ("GEN", True))])
def test_map_role(cfg, pos, exp):
    assert map_role(pos, cfg["roles"]) == exp


def test_clean_height(cfg):
    assert np.isnan(clean_height(18, cfg["height"]))
    assert clean_height(186, cfg["height"]) == 186
    assert np.isnan(clean_height(None, cfg["height"]))


def test_parse_deadline():
    assert parse_deadline("30/06/2027") == date(2027, 6, 30)
    assert parse_deadline("�") is None
    assert parse_deadline(None) is None


def test_age_at():
    assert age_at("10/11/1990", 35, date(2027, 1, 1)) == pytest.approx(36.14, abs=0.01)
    assert age_at(None, 20, date(2027, 1, 1)) == 21
    assert age_at(None, None, date(2027, 1, 1)) is None


@pytest.fixture(scope="module")
def mini_ctx(mini_db, cfg):
    return prepare(load_tables(mini_db), cfg, 2026)


def test_prepare_null_stats_become_zero(mini_ctx):
    z = mini_ctx.stats[mini_ctx.stats.player_id == ZERO_ID]
    assert len(z) == 1
    assert (z[["goals", "assists", "minutes", "appearances"]] == 0).all().all()


def test_prepare_keeps_every_player(mini_db, mini_ctx):
    assert set(mini_ctx.players.player_id) == set(load_tables(mini_db)["players"].player_id)


def test_prepare_roles(mini_ctx):
    p = mini_ctx.players.set_index("player_id")
    assert p.loc[GENX_ID, "role_group"] == "GEN" and bool(p.loc[GENX_ID, "generic_role"])
    assert p.loc[DC2_ID, "role_group"] == "DC" and bool(p.loc[DC2_ID, "generic_role"])


def test_current_team_is_team_with_most_minutes(mini_ctx):
    p = mini_ctx.players.set_index("player_id")
    assert p.loc[MOVER_ID, "squadra_attuale"] == "T2"
    assert p.loc[MOVER_ID, "categoria"] == "Serie D - A"
    assert p.loc[NOSTAT_ID, "squadra_attuale"] == "sconosciuta"


def test_prepare_drops_future_seasons(mini_db, cfg):
    ctx = prepare(load_tables(mini_db), cfg, 2025)
    assert ctx.stats.season_end.max() <= 2025


def test_league_flag(mini_ctx):
    cup = mini_ctx.stats[mini_ctx.stats.competition == "Coppa Serie D"]
    assert not cup.is_league.any()
    assert mini_ctx.stats[mini_ctx.stats.tier == "D"].is_league.all()


def test_prepare_real_db_no_unclassified(real_db, cfg):
    t = load_tables(real_db)
    ctx = prepare(t, cfg, 2026)
    null_comp = int(t["player_stats"].competition.isna().sum())
    assert ctx.tables["log"]["tier_counts"].get("ALTRO", 0) <= null_comp
    assert len(ctx.players) == 4343
    assert ctx.players.squadra_attuale.notna().all()

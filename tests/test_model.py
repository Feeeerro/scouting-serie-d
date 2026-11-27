from copy import deepcopy

import numpy as np
import pandas as pd
import pytest

from conftest import ATT1_ID, DC1_ID, DC2_ID, GENX_ID, MOVER_ID, POR1_ID, bump, final_of
from scoring.model import aggregate
from scoring.pipeline import run

CSV_HEAD = ["player_id", "nome", "ruolo", "gruppo_ruolo", "ruolo_generico", "squadra_attuale", "categoria",
            "eta_2026_27", "punteggio_finale", "percentile_ruolo", "rendimento", "mercato", "confidenza"]


@pytest.fixture(scope="module")
def mini_scores(mini_db, cfg):
    return run(mini_db, cfg).scores


def test_final_range_and_all_players(mini_scores):
    assert len(mini_scores) == 11 and mini_scores.player_id.is_unique
    for c in ("rendimento", "mercato", "punteggio_finale", "percentile_ruolo", "confidenza"):
        lo, hi = (0, 1) if c == "confidenza" else (0, 100)
        assert mini_scores[c].between(lo, hi).all() and mini_scores[c].notna().all(), c


def test_columns_order(mini_scores, cfg):
    assert list(mini_scores.columns[:13]) == CSV_HEAD
    assert set(cfg["metrics"]) <= set(mini_scores.columns)


def test_final_is_weighted_combination(mini_scores):
    s = mini_scores
    assert np.allclose(s.punteggio_finale, 0.65 * s.rendimento + 0.35 * s.mercato)


def test_unmapped_role_scored_as_gen(mini_scores):
    s = mini_scores.set_index("player_id")
    assert s.loc[GENX_ID, "gruppo_ruolo"] == "GEN" and s.loc[GENX_ID, "ruolo_generico"] == 1


@pytest.mark.parametrize("pid,field,delta", [(ATT1_ID, "gol", 5), (MOVER_ID, "assist", 3),
                                             (DC2_ID, "total_minutes", 900), (POR1_ID, "clean_sheet", 3),
                                             (DC1_ID, "yellow_cards", -3)])
def test_final_monotone(mini_tables, cfg, pid, field, delta):
    assert final_of(bump(mini_tables, pid, 2026, field, delta), cfg, pid) >= final_of(mini_tables, cfg, pid)


def test_role_without_weights_is_error(mini_db, cfg):
    bad = deepcopy(cfg)
    del bad["weights"]["mercato"]["TRQ"]
    with pytest.raises(ValueError, match="TRQ"):
        run(mini_db, bad)


def test_unused_metric_is_blank_not_zero(mini_scores):
    s = mini_scores.set_index("player_id")
    assert np.isnan(s.loc[ATT1_ID, "por_con_senza"]) and np.isnan(s.loc[POR1_ID, "gol_90"])
    assert not np.isnan(s.loc[ATT1_ID, "gol_90"])


def test_aggregate_weights_normalised(cfg):
    players = pd.DataFrame({"player_id": [1, 2], "role_group": ["X", "X"]})
    scores = {"a": pd.Series([100.0, 0.0], index=[1, 2]), "b": pd.Series([0.0, 100.0], index=[1, 2])}
    w = {"rendimento": {"X": {"a": 3, "b": 1}}, "mercato": {"X": {"b": 2}}}
    out = aggregate(players, scores, w, 0.5, min_group=30).set_index("player_id")
    assert out.loc[1, "rendimento"] == 75 and out.loc[1, "mercato"] == 0 and out.loc[1, "punteggio_finale"] == 37.5


def test_real_db_run(real_db, cfg):
    s = run(real_db, cfg).scores
    assert len(s) == 4343 and s.player_id.is_unique and s.punteggio_finale.between(0, 100).all()
    assert s.punteggio_finale.notna().all()

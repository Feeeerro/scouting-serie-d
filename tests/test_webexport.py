import json

import pytest

from conftest import ATT1_ID, DC1_ID, NOSTAT_ID, POR1_ID, YOUNG_ID
from scoring.pipeline import run
from scoring.webexport import build_web_records, classify, write_web_data


@pytest.mark.parametrize("q,m,exp", [(80, 80, "top"), (80, 10, "bravo"), (10, 80, "appetibile"), (10, 10, ""),
                                     (70, 70, "top"), (69.9, 70, "appetibile")])
def test_classify(q, m, exp):
    assert classify(q, m, 70, 70) == exp


@pytest.fixture(scope="module")
def records(mini_db, cfg):
    return build_web_records(run(mini_db, cfg), cfg)


def test_one_record_per_player(records):
    assert len(records) == 11 and len({r["id"] for r in records}) == 11


def test_record_fields_and_ranges(records):
    for r in records:
        for k in ("id", "nome", "ruolo", "gruppo", "squadra", "girone", "voto", "qualita", "appetibilita",
                  "qualita_pct", "appetibilita_pct", "profilo", "rank_ruolo", "n_ruolo", "dati", "componenti"):
            assert k in r, k
        for k in ("voto", "qualita", "appetibilita", "qualita_pct", "appetibilita_pct"):
            assert 0 <= r[k] <= 100
        assert all(0 <= v <= 100 for v in r["componenti"].values())
        assert r["dati"] in ("completi", "parziali", "scarsi")


def test_last_season_facts(records):
    by = {r["id"]: r for r in records}
    assert by[ATT1_ID]["stagione"] == {"presenze": 30, "minuti": 2500, "gol": 15, "assist": 3}
    assert by[POR1_ID]["stagione"]["gol_subiti"] == 22 and by[POR1_ID]["stagione"]["porta_inviolata"] == 8
    assert by[NOSTAT_ID]["stagione"] is None


def test_best_category_and_under(records):
    by = {r["id"]: r for r in records}
    assert by[DC1_ID]["categoria_top"] == "Serie C"
    assert by[YOUNG_ID]["under"] is True and by[ATT1_ID]["under"] is False


def test_unused_components_omitted(records):
    by = {r["id"]: r for r in records}
    assert "por_con_senza" not in by[ATT1_ID]["componenti"] and "gol_90" in by[ATT1_ID]["componenti"]


def test_write_is_valid_js_json(tmp_path, records):
    p = write_web_data(records, tmp_path / "data.js", {"stagione": "2025/26"})
    txt = p.read_text(encoding="utf-8")
    assert txt.startswith("window.SCOUTING_DATA = ")
    payload = json.loads(txt[len("window.SCOUTING_DATA = "):].rstrip().rstrip(";"))
    assert payload["meta"]["stagione"] == "2025/26" and len(payload["giocatori"]) == 11
    assert "NaN" not in txt


def test_new_role_groups_exported(records):
    by = {r["id"]: r for r in records}
    assert by[NOSTAT_ID]["gruppo"] == "MED"       # 'Mediano' has its own group


def test_role_points_sum_to_100_and_match_config(cfg):
    from scoring.webexport import role_points
    pts = role_points(cfg)
    assert set(pts) == set(cfg["roles"])
    for group, p in pts.items():
        assert sum(p.values()) == pytest.approx(100, abs=0.01), group
    assert pts["ATT"]["gol_90"] == pytest.approx(0.35 * 65, abs=0.01)
    assert pts["DC"]["altezza"] == pytest.approx(0.10 * 35, abs=0.01)
    assert "por_con_senza" not in pts["ATT"]

def test_season_history(mini_db, cfg):
    from scoring.sources.transfermarkt import load_tables
    from scoring.webexport import season_history

    storico = season_history(load_tables(mini_db), cfg, [2025, 2026])

    # ATT1 ha giocato sia nel 24/25 sia nel 25/26: due voti, dal più vecchio
    att1 = storico[ATT1_ID]
    assert [s["stagione"] for s in att1] == ["24/25", "25/26"]

    # l'ultimo voto è esattamente il voto attuale del giocatore
    attuale = run(mini_db, cfg).scores.set_index("player_id").punteggio_finale[ATT1_ID]
    assert att1[-1]["voto"] == round(attuale, 1)

    # tutti i voti restano tra 0 e 100
    for righe in storico.values():
        for s in righe:
            for chiave in ("voto", "qualita", "appetibilita"):
                assert 0 <= s[chiave] <= 100

    # POR1 ha dati solo nel 25/26: una sola riga
    assert [s["stagione"] for s in storico[POR1_ID]] == ["25/26"]

    # un giocatore senza statistiche non ha storico
    assert NOSTAT_ID not in storico


def test_records_include_history(mini_db, cfg):
    storico = {ATT1_ID: [{"stagione": "25/26", "voto": 80.0, "qualita": 82.0, "appetibilita": 76.0}]}
    records = build_web_records(run(mini_db, cfg), cfg, storico)
    by = {r["id"]: r for r in records}
    assert by[ATT1_ID]["storico"] == storico[ATT1_ID]
    assert by[NOSTAT_ID]["storico"] == []          # chi non ha storico riceve una lista vuota
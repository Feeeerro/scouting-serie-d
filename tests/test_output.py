import sqlite3
from hashlib import sha256

import pandas as pd

from scoring import cli
from scoring.output import write_outputs
from scoring.pipeline import run

HEAD = ["player_id", "nome", "ruolo", "gruppo_ruolo", "ruolo_generico", "squadra_attuale", "categoria",
        "eta_2026_27", "punteggio_finale", "percentile_ruolo", "rendimento", "mercato", "confidenza"]


def test_csv_format(tmp_path, mini_db, cfg):
    paths = write_outputs(run(mini_db, cfg), tmp_path, cfg)
    assert paths["csv"].read_bytes().startswith(b"\xef\xbb\xbf")
    df = pd.read_csv(paths["csv"], sep=";", encoding="utf-8-sig")
    assert list(df.columns[:13]) == HEAD
    assert df.player_id.dtype.kind == "i" and len(df) == 11
    assert df.por_con_senza.isna().sum() > 0          # blank cells for unused metrics


def test_scores_db_tables_and_append(tmp_path, mini_db, cfg):
    r = run(mini_db, cfg)
    write_outputs(r, tmp_path, cfg)
    write_outputs(r, tmp_path, cfg)
    con = sqlite3.connect(tmp_path / "scores.db")
    assert con.execute("select count(distinct run_id) from player_scores").fetchone()[0] == 2
    names = {n for (n,) in con.execute("select name from sqlite_master")}
    assert {"runs", "player_scores", "metric_scores", "league_coefficients"} <= names
    assert con.execute("select count(*) from runs").fetchone()[0] == 2
    con.close()


def test_cli_run_does_not_touch_source(tmp_path, real_db):
    before = sha256(real_db.read_bytes()).hexdigest()
    assert cli.main(["run", "--db", str(real_db), "--out", str(tmp_path)]) == 0
    assert sha256(real_db.read_bytes()).hexdigest() == before
    assert len(pd.read_csv(tmp_path / "punteggi.csv", sep=";", encoding="utf-8-sig")) == 4343


def test_review_new_metric_column_appends(tmp_path, mini_db, cfg):
    """Final review #6: adding a metric after a first run must not crash and must keep CSV + DB in sync."""
    r = run(mini_db, cfg)
    write_outputs(r, tmp_path, cfg)
    r.scores["nuova_metrica"] = 1.0
    paths = write_outputs(r, tmp_path, cfg)
    con = sqlite3.connect(tmp_path / "scores.db")
    cols = [c[1] for c in con.execute("pragma table_info(player_scores)")]
    assert "nuova_metrica" in cols and con.execute("select count(*) from runs").fetchone()[0] == 2
    con.close()
    assert "nuova_metrica" in pd.read_csv(paths["csv"], sep=";", encoding="utf-8-sig").columns

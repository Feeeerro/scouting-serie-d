"""Persist results: output/scores.db (appended per run) and output/punteggi.csv (overwritten)."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path

import pandas as pd


def _sql_type(series: pd.Series) -> str:
    if pd.api.types.is_integer_dtype(series):
        return "INTEGER"
    if pd.api.types.is_numeric_dtype(series):
        return "REAL"
    return "TEXT"


def _append(con: sqlite3.Connection, name: str, df: pd.DataFrame) -> None:
    """Append rows; columns new to an existing table (e.g. a newly configured metric) are added first."""
    existing = [r[1] for r in con.execute(f'PRAGMA table_info("{name}")')]
    if existing:
        for col in df.columns:
            if col not in existing:
                con.execute(f'ALTER TABLE "{name}" ADD COLUMN "{col}" {_sql_type(df[col])}')
    else:
        cols = ", ".join(f'"{c}" {_sql_type(df[c])}' for c in df.columns)
        con.execute(f'CREATE TABLE "{name}" ({cols})')
    placeholders = ", ".join("?" * len(df.columns))
    names = ", ".join(f'"{c}"' for c in df.columns)
    rows = df.astype(object).where(df.notna(), None).itertuples(index=False, name=None)
    con.executemany(f'INSERT INTO "{name}" ({names}) VALUES ({placeholders})', rows)


def write_outputs(result, out_dir: Path, config: dict, validation: pd.DataFrame | None = None) -> dict[str, Path]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    run_id = uuid.uuid4().hex
    cfg_hash = hashlib.sha256(json.dumps(config, sort_keys=True, default=str).encode()).hexdigest()
    db_path, csv_path = out_dir / "scores.db", out_dir / "punteggi.csv"
    result.scores.to_csv(csv_path, sep=";", encoding="utf-8-sig", index=False, float_format="%.2f")
    tables = {"player_scores": result.scores, "metric_scores": result.metric_long,
              "league_coefficients": result.coefficients}
    if validation is not None:
        tables["validation"] = validation
    con = sqlite3.connect(db_path)
    try:
        with con:  # one transaction: all tables or nothing; the runs row is written last
            for name, df in tables.items():
                _append(con, name, df.assign(run_id=run_id))
            _append(con, "runs", pd.DataFrame([{
                "run_id": run_id, "created_at": datetime.now().isoformat(timespec="seconds"),
                "config_sha256": cfg_hash, "as_of": result.ctx.as_of}]))
    finally:
        con.close()
    return {"db": db_path, "csv": csv_path, "run_id": run_id}

"""Persist results: output/scores.db (appended per run) and output/punteggi.csv (overwritten)."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path

import pandas as pd


def write_outputs(result, out_dir: Path, config: dict, validation: pd.DataFrame | None = None) -> dict[str, Path]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    run_id = uuid.uuid4().hex
    cfg_hash = hashlib.sha256(json.dumps(config, sort_keys=True, default=str).encode()).hexdigest()
    db_path, csv_path = out_dir / "scores.db", out_dir / "punteggi.csv"
    con = sqlite3.connect(db_path)
    try:
        pd.DataFrame([{"run_id": run_id, "created_at": datetime.now().isoformat(timespec="seconds"),
                       "config_sha256": cfg_hash, "as_of": result.ctx.as_of}]).to_sql(
            "runs", con, if_exists="append", index=False)
        tables = {"player_scores": result.scores, "metric_scores": result.metric_long,
                  "league_coefficients": result.coefficients}
        if validation is not None:
            tables["validation"] = validation
        for name, df in tables.items():
            df.assign(run_id=run_id).to_sql(name, con, if_exists="append", index=False)
        con.commit()
    finally:
        con.close()
    result.scores.to_csv(csv_path, sep=";", encoding="utf-8-sig", index=False, float_format="%.2f")
    return {"db": db_path, "csv": csv_path, "run_id": run_id}

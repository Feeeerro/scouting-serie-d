"""Read-only loader for the Transfermarkt SQLite database."""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd

TABLES = ("players", "teams", "team_names", "player_stats", "standings")


def load_tables(db_path: str | Path) -> dict[str, pd.DataFrame]:
    """Open the DB with mode=ro (never writes) and return every table as a DataFrame."""
    path = Path(db_path).resolve()
    if not path.exists():
        raise FileNotFoundError(path)
    con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    try:
        return {t: pd.read_sql(f'SELECT * FROM "{t}"', con) for t in TABLES}
    finally:
        con.close()

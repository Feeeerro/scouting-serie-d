"""Shared fixtures: a tiny synthetic DB with the same schema as seried.db,
plus helpers to mutate tables for monotonicity tests."""
from __future__ import annotations

import copy
import sqlite3
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
REAL_DB = ROOT / "seried.db"

SCHEMA = [
    """CREATE TABLE players (player_id INTEGER PRIMARY KEY, name TEXT, position TEXT, height INTEGER,
        date_of_birth TEXT, age INTEGER, feet TEXT, deadline TEXT)""",
    "CREATE TABLE teams (team_id INTEGER PRIMARY KEY, name TEXT, slug TEXT)",
    "CREATE TABLE team_names (team_id INTEGER, name TEXT, PRIMARY KEY (team_id, name))",
    """CREATE TABLE player_stats (id INTEGER PRIMARY KEY AUTOINCREMENT, player_id INTEGER, team_id INTEGER,
        season TEXT, competition TEXT, appearances INTEGER, gol INTEGER, assist INTEGER, gol_conceded INTEGER,
        clean_sheet INTEGER, yellow_cards INTEGER, double_yellow_cards INTEGER, red_cards INTEGER,
        total_minutes INTEGER)""",
    """CREATE TABLE standings (id INTEGER PRIMARY KEY AUTOINCREMENT, team_id INTEGER, season TEXT, group_id TEXT,
        position INTEGER, matches INTEGER, points INTEGER, gol_scored INTEGER, gol_conceded INTEGER,
        gol_ratio INTEGER, status TEXT)""",
]

ATT1_ID, ATT2_ID, POR1_ID, POR2_ID, DC1_ID, DC2_ID = 1, 2, 3, 4, 5, 6
ZERO_ID, NOSTAT_ID, GENX_ID, MOVER_ID, YOUNG_ID = 7, 8, 9, 10, 11
T1, T2, T3 = 101, 102, 103

STAT_COLS = ["player_id", "team_id", "season", "competition", "appearances", "gol", "assist", "gol_conceded",
             "clean_sheet", "yellow_cards", "double_yellow_cards", "red_cards", "total_minutes"]


def _p(pid, name, pos, dob, age, height=180, deadline="30/06/2026", feet="destro"):
    return dict(player_id=pid, name=name, position=pos, height=height, date_of_birth=dob, age=age,
                feet=feet, deadline=deadline)


def _s(*vals):
    return dict(zip(STAT_COLS, vals))


N = None
MINI_PLAYERS = [
    _p(ATT1_ID, "Attaccante Uno", "Punta centrale", "01/03/1996", 30),
    _p(ATT2_ID, "Attaccante Due", "Punta centrale", "01/03/2003", 23),
    _p(POR1_ID, "Portiere Uno", "Portiere", "01/03/1995", 31, height=190),
    _p(POR2_ID, "Portiere Due", "Portiere", "01/03/2006", 20, height=185),
    _p(DC1_ID, "Difensore Uno", "Difensore centrale", "01/03/1998", 28, height=188, deadline="30/06/2027"),
    _p(DC2_ID, "Difensore Due", "Difesa", "01/03/2000", 26),
    _p(ZERO_ID, "Mai Impiegato", "Centrocampista", "01/03/2004", 22),
    _p(NOSTAT_ID, "Senza Dati", "Mediano", N, N, height=N, deadline=N, feet=N),
    _p(GENX_ID, "Ruolo Strano", "Libero", "01/03/1999", 27),
    _p(MOVER_ID, "Terzino Mobile", "Terzino destro", "01/03/2001", 25),
    _p(YOUNG_ID, "Giovane Ala", "Ala sinistra", "01/03/2007", 19),
]
MINI_STATS = [
    _s(ATT1_ID, T1, "25/26", "Serie D - A", 30, 15, 3, N, N, 4, N, N, 2500),
    _s(ATT1_ID, T1, "24/25", "Serie D - A", 28, 10, 2, N, N, 3, N, N, 2000),
    _s(ATT2_ID, T2, "25/26", "Serie D - A", 3, 2, N, N, N, N, N, N, 200),
    _s(POR1_ID, T1, "25/26", "Serie D - A", 22, N, N, 22, 8, 1, N, N, 2000),
    _s(POR2_ID, T1, "25/26", "Serie D - A", 12, N, N, 16, 2, N, N, N, 1060),
    _s(DC1_ID, T1, "25/26", "Serie D - A", 34, 2, N, N, N, 6, N, N, 3000),
    _s(DC1_ID, N, "24/25", "Serie C - B", 28, 1, N, N, N, 5, N, N, 2400),
    _s(DC2_ID, T3, "25/26", "Serie D - A", 6, N, N, N, N, N, N, N, 400),
    _s(ZERO_ID, T2, "25/26", "Serie D - A", N, N, N, N, N, N, N, N, N),
    _s(GENX_ID, T3, "25/26", "Serie D - A", 12, 1, 1, N, N, 2, N, N, 900),
    _s(MOVER_ID, T1, "25/26", "Serie D - A", 17, N, 2, N, N, 2, N, N, 1500),
    _s(MOVER_ID, T2, "25/26", "Serie D - A", 17, 1, 1, N, N, 1, N, N, 1530),
    _s(MOVER_ID, T2, "25/26", "Coppa Serie D", 2, 1, N, N, N, N, N, N, 180),
    _s(YOUNG_ID, N, "24/25", "Primavera 2 - A", 22, 6, 2, N, N, 1, N, N, 1800),
    _s(YOUNG_ID, T3, "25/26", "Serie D - A", 18, 3, 1, N, N, N, N, N, 1200),
]
MINI_TEAMS = [dict(team_id=T1, name="T1", slug="t1"), dict(team_id=T2, name="T2", slug="t2"),
              dict(team_id=T3, name="T3", slug="t3")]


def _st(team, season, pos, pts, gf, ga, status="Saved"):
    return dict(team_id=team, season=season, group_id="A", position=pos, matches=34, points=pts,
                gol_scored=gf, gol_conceded=ga, gol_ratio=gf - ga, status=status)


MINI_STANDINGS = [
    _st(T1, "25/26", 1, 60, 50, 38, "Promoted"), _st(T2, "25/26", 2, 45, 40, 45), _st(T3, "25/26", 3, 30, 30, 55),
    _st(T3, "24/25", 1, 50, 44, 35), _st(T1, "24/25", 2, 55, 45, 40), _st(T2, "24/25", 3, 40, 35, 40),
]


def make_db(path: Path, players: list[dict], stats: list[dict], standings: list[dict], teams: list[dict]) -> Path:
    con = sqlite3.connect(path)
    for ddl in SCHEMA:
        con.execute(ddl)
    for table, rows in (("players", players), ("player_stats", stats), ("standings", standings), ("teams", teams)):
        for r in rows:
            cols = ",".join(r)
            con.execute(f"INSERT INTO {table} ({cols}) VALUES ({','.join('?' * len(r))})", list(r.values()))
    for t in teams:
        con.execute("INSERT INTO team_names VALUES (?, ?)", (t["team_id"], t["name"]))
    con.commit()
    con.close()
    return path


@pytest.fixture(scope="session")
def mini_db(tmp_path_factory) -> Path:
    return make_db(tmp_path_factory.mktemp("db") / "mini.db", MINI_PLAYERS, MINI_STATS, MINI_STANDINGS, MINI_TEAMS)


@pytest.fixture
def mini_tables(mini_db) -> dict:
    from scoring.sources.transfermarkt import load_tables
    return copy.deepcopy(load_tables(mini_db))


@pytest.fixture(scope="session")
def cfg() -> dict:
    from scoring.config import load_config
    return load_config()


@pytest.fixture(scope="session")
def real_db() -> Path:
    if not REAL_DB.exists():
        pytest.skip("seried.db non presente")
    return REAL_DB


# ---------- helpers for mutation tests (added by later tasks) ----------

def bump(tables: dict, pid: int, season_end: int, field: str, delta: float) -> dict:
    """Deep-copy tables and add `delta` to `field` of the player's Serie D league row in that season."""
    t = copy.deepcopy(tables)
    ps = t["player_stats"]
    season = f"{(season_end - 1) % 100:02d}/{season_end % 100:02d}"
    mask = (ps.player_id == pid) & (ps.season == season) & ps.competition.str.match(r"^Serie D - [A-I]$")
    idx = ps.index[mask][0]
    cur = ps.at[idx, field]
    ps[field] = ps[field].astype("float")
    ps.at[idx, field] = (0 if pd.isna(cur) else cur) + delta
    return t


def ctx_with_pairs(tier: str, n: int, rate_x: float, rate_d: float, cfg: dict):
    """Synthetic Context: n players with 900' in `tier` (2025) then 900' in Serie D (2026)."""
    from scoring.context import Context
    rows = []
    for i in range(n):
        for season, t, rate in ((2025, tier, rate_x), (2026, "D", rate_d)):
            rows.append(dict(id=len(rows), player_id=i, team_id=None, season_end=season, competition=t, tier=t,
                             is_league=True, appearances=10.0, goals=rate * 10, assists=0.0, goals_conceded=0.0,
                             clean_sheets=0.0, yellow=0.0, double_yellow=0.0, red=0.0, minutes=900.0))
    players = pd.DataFrame({"player_id": range(n), "role_group": "ATT"})
    return Context(config=cfg, as_of=2026, players=players, stats=pd.DataFrame(rows),
                   standings=pd.DataFrame(columns=["team_id", "season_end", "group_id", "matches", "points",
                                                   "gf", "ga"]))


@pytest.fixture(scope="session")
def real_ctx(real_db, cfg):
    from scoring.pipeline import build_context
    return build_context(real_db, cfg, 2026)


@pytest.fixture(scope="session")
def ctx_mini(mini_db, cfg):
    from scoring.pipeline import build_context
    return build_context(mini_db, cfg, 2026)


def metric_out(name: str, tables_or_ctx, cfg: dict, as_of: int = 2026) -> pd.DataFrame:
    from scoring.metrics.base import build_metrics
    from scoring.pipeline import build_context_from_tables
    ctx = tables_or_ctx if hasattr(tables_or_ctx, "players") else build_context_from_tables(tables_or_ctx, cfg, as_of)
    return build_metrics(cfg, only=[name])[name].compute(ctx).set_index("player_id")


def score_of(name: str, tables: dict, cfg: dict, pid: int) -> float:
    return float(metric_out(name, tables, cfg).score[pid])


def raw_of(name: str, tables_or_ctx, cfg: dict, pid: int) -> float:
    return float(metric_out(name, tables_or_ctx, cfg).raw[pid])


def prior_for(ctx, group: str, event: str) -> float:
    """Independent re-computation of the role prior: Serie D, season as_of, minutes-weighted."""
    ps = ctx.player_seasons
    d = ps[(ps.tier == "D") & (ps.season_end == ctx.as_of)].merge(ctx.players[["player_id", "role_group"]])
    g = d[d.role_group == group]
    if g.minutes.sum() > 0:
        return g[event].sum() / g.minutes.sum() * 90
    return d[event].sum() / d.minutes.sum() * 90


def add_goals(t, pid, s, d): return bump(t, pid, s, "gol", d)
def add_assists(t, pid, s, d): return bump(t, pid, s, "assist", d)
def add_cards(t, pid, s, d): return bump(t, pid, s, "yellow_cards", d)
def add_minutes(t, pid, s, d): return bump(t, pid, s, "total_minutes", d)
def add_goals_conceded(t, pid, s, d): return bump(t, pid, s, "gol_conceded", d)
def add_clean_sheets(t, pid, s, d): return bump(t, pid, s, "clean_sheet", d)


def _season_label(season_end: int) -> str:
    return f"{(season_end - 1) % 100:02d}/{season_end % 100:02d}"


def set_team_ga(tables: dict, team_name: str, season_end: int, to: float | None = None,
                delta: float | None = None) -> dict:
    t = copy.deepcopy(tables)
    tid = t["teams"].set_index("name").team_id[team_name]
    st = t["standings"]
    m = (st.team_id == tid) & (st.season == _season_label(season_end))
    st.loc[m, "gol_conceded"] = to if to is not None else st.loc[m, "gol_conceded"] + delta
    return t


def set_all_ga_equal(tables: dict, season_end: int, value: float = 40) -> dict:
    t = copy.deepcopy(tables)
    st = t["standings"]
    st.loc[st.season == _season_label(season_end), "gol_conceded"] = value
    return t


def synthetic_players_ctx(cfg: dict, rows: list[tuple]):
    """Context with only players (role_group, age_ref); no stats."""
    from scoring.context import Context
    players = pd.DataFrame({"player_id": range(len(rows)), "role_group": [r[0] for r in rows],
                            "age_ref": [r[1] for r in rows], "birth_year": None, "deadline": None,
                            "height": float("nan")})
    empty_ps = pd.DataFrame(columns=["player_id", "season_end", "tier", "share", "level", "decay", "minutes",
                                     "appearances"])
    return Context(config=cfg, as_of=2026, players=players, stats=pd.DataFrame(), standings=pd.DataFrame(),
                   player_seasons=empty_ps)


def final_of(tables: dict, cfg: dict, pid: int) -> float:
    from scoring.pipeline import run_tables
    return float(run_tables(tables, cfg).scores.set_index("player_id").punteggio_finale[pid])

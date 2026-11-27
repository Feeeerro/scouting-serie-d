"""Cleaning of the raw tables into canonical tables (see spec §6.2)."""
from __future__ import annotations

import re
from collections import Counter
from datetime import date, datetime
from functools import lru_cache

import numpy as np
import pandas as pd

from scoring.context import Context

STAT_MAP = {
    "appearances": "appearances", "gol": "goals", "assist": "assists", "gol_conceded": "goals_conceded",
    "clean_sheet": "clean_sheets", "yellow_cards": "yellow", "double_yellow_cards": "double_yellow",
    "red_cards": "red", "total_minutes": "minutes",
}


# ---------------------------------------------------------------- scalar helpers

def normalize_season(s: str | None) -> int | None:
    """'25/26' -> 2026, '98/99' -> 1999, '2025' -> 2025 (calendar year), empty -> None."""
    if s is None or (isinstance(s, float) and np.isnan(s)):
        return None
    s = str(s).strip()
    m = re.fullmatch(r"(\d{2})/(\d{2})", s)
    if m:
        yy = int(m.group(2))
        return (1900 if yy >= 90 else 2000) + yy
    if re.fullmatch(r"\d{4}", s):
        return int(s)
    return None


def classify_competition(name: str | None, rules: list[dict]) -> str:
    if name is None or (isinstance(name, float) and np.isnan(name)):
        return "ALTRO"
    return _classify(str(name), tuple((r["tier"], r["pattern"]) for r in rules))


@lru_cache(maxsize=4096)
def _classify(name: str, rules: tuple) -> str:
    for tier, pattern in rules:
        if re.search(pattern, name):
            return tier
    return "ALTRO"


def map_role(position: str | None, roles: dict) -> tuple[str, bool]:
    if isinstance(position, str):
        for group, spec in roles.items():
            if position in spec.get("labels", []):
                return group, False
            if position in spec.get("generic", []):
                return group, True
    return "GEN", True


def _parse_ddmmyyyy(s) -> date | None:
    if not isinstance(s, str):
        return None
    try:
        return datetime.strptime(s.strip(), "%d/%m/%Y").date()
    except ValueError:
        return None


def parse_deadline(s: str | None) -> date | None:
    return _parse_ddmmyyyy(s)


def parse_birth_year(dob: str | None) -> int | None:
    d = _parse_ddmmyyyy(dob)
    return d.year if d else None


def age_at(dob: str | None, db_age, ref: date) -> float | None:
    d = _parse_ddmmyyyy(dob)
    if d:
        return (ref - d).days / 365.25
    if db_age is not None and not pd.isna(db_age):
        return float(db_age) + 1
    return None


def clean_height(h, bounds: dict) -> float:
    if h is None or pd.isna(h) or not (bounds["min"] <= float(h) <= bounds["max"]):
        return float("nan")
    return float(h)


# ---------------------------------------------------------------- tables

def _prepare_players(raw: pd.DataFrame, config: dict) -> pd.DataFrame:
    ref = date.fromisoformat(config["age_reference_date"])
    p = raw.copy()
    roles = p.position.map(lambda x: map_role(x, config["roles"]))
    out = pd.DataFrame({
        "player_id": p.player_id.astype(int),
        "name": p.name,
        "position": p.position,
        "role_group": [r[0] for r in roles],
        "generic_role": [r[1] for r in roles],
        "height": [clean_height(h, config["height"]) for h in p.height],
        "birth_year": [parse_birth_year(d) for d in p.date_of_birth],
        "age_ref": [age_at(d, a, ref) for d, a in zip(p.date_of_birth, p.age)],
        "deadline": [parse_deadline(d) for d in p.deadline],
    })
    out["age_ref"] = out.age_ref.astype(float)
    return out


def _prepare_stats(raw: pd.DataFrame, config: dict, as_of: int, log: dict) -> pd.DataFrame:
    s = raw.rename(columns=STAT_MAP).copy()
    s["season_end"] = s.season.map(normalize_season)
    dropped = s.season_end.isna() | (s.season_end > as_of)
    log["dropped_rows_season"] = int(dropped.sum())
    s = s[~dropped].copy()
    s["season_end"] = s.season_end.astype(int)
    for c in STAT_MAP.values():
        s[c] = pd.to_numeric(s[c], errors="coerce").fillna(0.0)
    rules = config["competition_rules"]
    s["tier"] = s.competition.map(lambda c: classify_competition(c, rules))
    s["is_league"] = ~s.tier.isin(config["non_league_tiers"])
    log["tier_counts"] = dict(Counter(s.tier))
    cols = ["id", "player_id", "team_id", "season_end", "competition", "tier", "is_league", *STAT_MAP.values()]
    return s[cols].reset_index(drop=True)


def _prepare_standings(raw: pd.DataFrame, as_of: int) -> pd.DataFrame:
    st = raw.rename(columns={"gol_scored": "gf", "gol_conceded": "ga"}).copy()
    st["season_end"] = st.season.map(normalize_season)
    st = st[st.season_end.notna() & (st.season_end <= as_of)].copy()
    st["season_end"] = st.season_end.astype(int)
    for c in ("matches", "points", "gf", "ga"):
        st[c] = st[c].astype(float)
    return st[["team_id", "season_end", "group_id", "position", "matches", "points", "gf", "ga", "status"]]


def _current_team(players: pd.DataFrame, stats: pd.DataFrame, teams: pd.DataFrame, as_of: int) -> pd.DataFrame:
    """Team with most Serie D league minutes in `as_of`; tie -> appearances -> latest row id.
    Fallback: last known league row; nothing -> 'sconosciuta'."""
    names = teams.set_index("team_id").name
    cur = stats[(stats.tier == "D") & (stats.season_end == as_of)]
    cur = cur.sort_values(["player_id", "minutes", "appearances", "id"]).groupby("player_id").tail(1)
    rest = stats[~stats.player_id.isin(cur.player_id)]
    rest = rest.sort_values(["player_id", "season_end", "is_league", "minutes", "id"]).groupby("player_id").tail(1)
    best = pd.concat([cur, rest]).set_index("player_id")
    team = best.team_id.map(names)
    out = players[["player_id"]].copy()
    out["squadra_attuale"] = out.player_id.map(team).fillna("sconosciuta")
    out["categoria"] = out.player_id.map(best.competition).fillna("sconosciuta")
    return out


def build_player_seasons(ctx: Context) -> pd.DataFrame:
    """One row per (player, season, tier) of league rows in the window, with playing-time share.

    rounds: Serie D -> max standings matches among the player's D teams (a mid-season mover is not
    penalised); other tiers -> max appearances observed in that competition-season (floor min_rounds).
    """
    cfg, as_of = ctx.config, ctx.as_of
    s = ctx.stats[ctx.stats.is_league].copy()
    comp_rounds = s.groupby(["competition", "season_end"]).appearances.transform("max")
    tier_min = s.tier.map(cfg["rounds"].get("tier_min", {})).fillna(cfg["rounds"]["min_rounds"])
    s["rounds"] = pd.concat([comp_rounds, tier_min], axis=1).max(axis=1)
    st = ctx.standings[["team_id", "season_end", "matches"]].drop_duplicates(["team_id", "season_end"])
    s = s.merge(st, on=["team_id", "season_end"], how="left")
    is_d = (s.tier == "D") & (s.matches > 0)
    s.loc[is_d, "rounds"] = s.loc[is_d, "matches"]
    s = s[s.season_end.between(as_of - cfg["window"] + 1, as_of)]
    s["cards_w"] = s.yellow + 2 * s.double_yellow + 3 * s.red
    agg = s.groupby(["player_id", "season_end", "tier"], as_index=False).agg(
        minutes=("minutes", "sum"), appearances=("appearances", "sum"), goals=("goals", "sum"),
        assists=("assists", "sum"), cards_w=("cards_w", "sum"), goals_conceded=("goals_conceded", "sum"),
        clean_sheets=("clean_sheets", "sum"), rounds=("rounds", "max"))
    agg["share"] = (agg.minutes / (agg.rounds * 90)).clip(0, 1)
    agg["level"] = agg.tier.map(cfg["level"]).astype(float)
    agg["decay"] = cfg["decay"] ** (as_of - agg.season_end)
    return agg


def prepare(tables: dict, config: dict, as_of: int) -> Context:
    log: dict = {}
    players = _prepare_players(tables["players"], config)
    stats = _prepare_stats(tables["player_stats"], config, as_of, log)
    standings = _prepare_standings(tables["standings"], as_of)
    players = players.merge(_current_team(players, stats, tables["teams"], as_of), on="player_id", how="left")
    ctx = Context(config=config, as_of=as_of, players=players, stats=stats, standings=standings,
                  tables={**tables, "log": log})
    ctx.player_seasons = build_player_seasons(ctx)
    return ctx

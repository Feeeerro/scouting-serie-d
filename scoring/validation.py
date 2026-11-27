"""Empirical check (approach C): metrics computed with data up to season t predict the Serie D minute
share in season t+1. Produces correlations and a standardised regression per role group, compared
with the configured weights. It never changes the weights by itself (spec §10)."""
from __future__ import annotations

import copy
import sqlite3
import uuid
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from scoring.pipeline import Result, load_source, run_tables
from scoring.prepare import prepare


def build_features(tables: dict, config: dict, as_of: int) -> Result:
    """Run the full model as of `as_of`, shifting the under years and age date by the same offset."""
    cfg = copy.deepcopy(config)
    shift = as_of - config["as_of"]
    cfg["under_years"] = [y + shift for y in config["under_years"]]
    ref = date.fromisoformat(config["age_reference_date"])
    cfg["age_reference_date"] = ref.replace(year=ref.year + shift).isoformat()
    c = cfg["contract"]
    free = date.fromisoformat(c["free_until"])
    c["free_until"] = free.replace(year=free.year + shift).isoformat()
    c["by_year"] = {int(y) + shift: v for y, v in c["by_year"].items()}
    return run_tables(tables, cfg, as_of)


def build_target(tables: dict, config: dict, season: int) -> pd.Series:
    ctx = prepare(tables, config, season)
    d = ctx.stats[(ctx.stats.tier == "D") & (ctx.stats.season_end == season)]
    mins = d.groupby("player_id").minutes.sum()
    return (mins / config["season_minutes_d"]).clip(upper=1.0).reindex(ctx.player_ids, fill_value=0.0)


def spearman(a: pd.Series, b: pd.Series) -> float:
    """Spearman = Pearson on average ranks (no scipy dependency)."""
    ok = a.notna() & b.notna()
    if ok.sum() < 3 or a[ok].nunique() < 2 or b[ok].nunique() < 2:
        return float("nan")
    return float(a[ok].rank().corr(b[ok].rank()))


def _weight(config: dict, group: str, metric: str) -> tuple[str, float]:
    for axis in ("rendimento", "mercato"):
        w = config["weights"][axis].get(group, {})
        if metric in w:
            return axis, w[metric] / sum(w.values())
    return "", np.nan


def run_validation(db_path: Path, config: dict, as_of_features: int = 2025, target_season: int = 2026) -> pd.DataFrame:
    tables = load_source(db_path, config)
    res = build_features(tables, config, as_of_features)
    y = build_target(tables, config, target_season)
    pop = pd.Index(res.ctx.player_seasons.player_id.unique())
    wide = res.metric_long.pivot(index="player_id", columns="metric", values="score").reindex(pop)
    # metrics built on a present-day snapshot that cannot be rebuilt at as_of (e.g. contract deadlines)
    wide = wide.drop(columns=[m for m in config.get("validation", {}).get("exclude", []) if m in wide])
    agg = res.scores.set_index("player_id").reindex(pop)[["rendimento", "mercato", "punteggio_finale"]]
    roles = res.ctx.role_groups.reindex(pop)
    target = y.reindex(pop)
    rows = []
    groups = ["ALL"] + [g for g, n in roles.value_counts().items() if n >= 30]
    for g in groups:
        mask = pd.Series(True, index=pop) if g == "ALL" else roles == g
        for scope, frame in (("metric", wide), ("aggregate", agg)):
            for col in frame.columns:
                axis, w = _weight(config, g, col) if scope == "metric" and g != "ALL" else ("", np.nan)
                rows.append(dict(scope=scope, name=col, role_group=g, n=int(mask.sum()), axis=axis,
                                 spearman=spearman(frame.loc[mask, col], target[mask]),
                                 coef_std=np.nan, weight_config=w))
        if g == "ALL":
            continue
        used = [m for m in wide.columns if _weight(config, g, m)[0]]
        X = wide.loc[mask, used]
        X = (X - X.mean()) / X.std(ddof=0).replace(0, np.nan)
        X = X.fillna(0.0)
        t = target[mask]
        t = (t - t.mean()) / (t.std(ddof=0) or 1.0)
        beta, *_ = np.linalg.lstsq(np.column_stack([np.ones(len(X)), X.values]), t.values, rcond=None)
        for m, b in zip(used, beta[1:]):
            axis, w = _weight(config, g, m)
            rows.append(dict(scope="regression", name=m, role_group=g, n=int(mask.sum()), axis=axis,
                             spearman=np.nan, coef_std=float(b), weight_config=w))
    return pd.DataFrame(rows)


def write_validation(v: pd.DataFrame, out_dir: Path) -> str:
    out_dir.mkdir(parents=True, exist_ok=True)
    v.to_csv(out_dir / "validazione.csv", sep=";", encoding="utf-8-sig", index=False, float_format="%.3f")
    con = sqlite3.connect(out_dir / "scores.db")
    try:
        v.assign(run_id=uuid.uuid4().hex).to_sql("validation", con, if_exists="append", index=False)
    finally:
        con.close()
    top = v[(v.scope == "metric") & (v.role_group == "ALL")].sort_values("spearman", ascending=False)
    lines = ["Spearman (tutti i ruoli) metrica 24/25 vs quota minuti D 25/26:"]
    lines += [f"  {r.name:22s} {r.spearman:+.3f}" for r in top.itertuples()]
    agg = v[(v.scope == "aggregate") & (v.role_group == "ALL")]
    lines += [f"  [{r.name}] {r.spearman:+.3f}" for r in agg.itertuples()]
    return "\n".join(lines)

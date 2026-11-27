"""End-to-end orchestration."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from scoring.calibration import estimate_coefficients
from scoring.context import Context
from scoring.metrics.base import build_metrics
from scoring.model import aggregate, confidence
from scoring.prepare import prepare
from scoring.sources import SOURCES

HEAD = ["player_id", "nome", "ruolo", "gruppo_ruolo", "ruolo_generico", "squadra_attuale", "categoria",
        "eta_2026_27", "punteggio_finale", "percentile_ruolo", "rendimento", "mercato", "confidenza"]


@dataclass
class Result:
    scores: pd.DataFrame
    metric_long: pd.DataFrame
    coefficients: pd.DataFrame
    ctx: Context


def build_context_from_tables(tables: dict, config: dict, as_of: int | None = None) -> Context:
    ctx = prepare(tables, config, as_of or config["as_of"])
    coefs = estimate_coefficients(ctx)
    ctx.coefficients = dict(zip(coefs.tier, coefs.used))
    ctx.tables["coefficients"] = coefs
    return ctx


def load_source(db_path: str | Path, config: dict) -> dict:
    return SOURCES[config.get("source", "transfermarkt_sqlite")](db_path)


def build_context(db_path: str | Path, config: dict, as_of: int | None = None) -> Context:
    return build_context_from_tables(load_source(db_path, config), config, as_of)


def run_tables(tables: dict, config: dict, as_of: int | None = None) -> Result:
    ctx = build_context_from_tables(tables, config, as_of)
    metrics = build_metrics(config)
    outs = {name: m.compute(ctx).set_index("player_id") for name, m in metrics.items()}
    agg = aggregate(ctx.players, {n: o.score for n, o in outs.items()}, config["weights"],
                    config["final_weight"], config["percentile"]["min_group"]).set_index("player_id")
    p = ctx.players.set_index("player_id")
    head = pd.DataFrame({
        "nome": p.name, "ruolo": p.position, "gruppo_ruolo": p.role_group,
        "ruolo_generico": p.generic_role.astype(int), "squadra_attuale": p.squadra_attuale,
        "categoria": p.categoria, "eta_2026_27": p.age_ref.round(1),
        "confidenza": confidence(ctx).reindex(p.index),
    })
    scores = head.join(agg).reset_index(names="player_id")
    scores = scores[HEAD + list(metrics)]
    long = pd.concat([o.reset_index().assign(metric=n) for n, o in outs.items()], ignore_index=True)
    return Result(scores=scores, metric_long=long[["player_id", "metric", "raw", "score"]],
                  coefficients=ctx.tables["coefficients"], ctx=ctx)


def run(db_path: str | Path, config: dict, as_of: int | None = None) -> Result:
    return run_tables(load_source(db_path, config), config, as_of)

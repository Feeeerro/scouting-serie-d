"""League-strength coefficients for per-90 rates, estimated from players moving X(t) -> Serie D(t+1).

coef[X] translates a goal+assist rate in tier X into Serie D terms. Raw estimate is blended with the
config prior (prior_pairs pseudo-observations); youth tiers are capped (user decision: youth football
must never count as much as Serie D). See spec §8.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from scoring.context import Context


def estimate_coefficients(ctx: Context) -> pd.DataFrame:
    cfg = ctx.config
    cal, prior = cfg["calibration"], cfg["coef_prior"]
    s = ctx.stats[ctx.stats.is_league & (ctx.stats.season_end <= ctx.as_of)]
    s = s.assign(ga=s.goals + s.assists)
    ps = s.groupby(["player_id", "season_end", "tier"], as_index=False)[["minutes", "ga"]].sum()
    ps = ps[ps.minutes >= cal["min_minutes"]]
    d = ps[ps.tier == "D"].assign(season_end=lambda x: x.season_end - 1)   # align D(t+1) with X(t)
    pairs = ps[ps.tier != "D"].merge(d, on=["player_id", "season_end"], suffixes=("_x", "_d"))

    rows = []
    for tier in sorted(set(prior) | set(pairs.tier_x)):
        p = pairs[pairs.tier_x == tier]
        n = len(p)
        rate_x = p.ga_x.sum() / p.minutes_x.sum() if n else 0.0
        rate_d = p.ga_d.sum() / p.minutes_d.sum() if n else np.nan
        raw = rate_d / rate_x if n and rate_x > 0 else np.nan
        pr = float(prior.get(tier, 1.0))
        if tier == "D":
            used = 1.0
        elif n < cal["min_pairs"] or np.isnan(raw):
            used = pr
        else:
            used = (n * raw + cal["prior_pairs"] * pr) / (n + cal["prior_pairs"])
        if tier in cfg["youth_tiers"]:
            used = min(used, cal["youth_cap"])
        rows.append(dict(tier=tier, pairs=n, raw_estimate=raw, prior=pr, used=float(used)))
    return pd.DataFrame(rows)

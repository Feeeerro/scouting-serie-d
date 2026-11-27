"""Shrinkage and 0-100 normalisation helpers (spec §7.1)."""
from __future__ import annotations

import numpy as np
import pandas as pd


def shrink_rate(events: pd.Series, minutes: pd.Series, prior_rate, k: float) -> pd.Series:
    """Empirical-Bayes per-90 rate: (events + k*prior) / (minutes/90 + k). Monotone in events."""
    return (events + k * prior_rate) / (minutes / 90.0 + k)


def shrink_toward(value: pd.Series, n: pd.Series, target, k: float) -> pd.Series:
    """(value*n + target*k) / (n + k); with n = 0 returns target. NaN value counts as no evidence."""
    v = value.fillna(0.0)
    n = n.where(value.notna(), 0.0)
    return (v * n + target * k) / (n + k)


def percentile_in_group(values: pd.Series, groups: pd.Series, min_group: int = 30,
                        higher_is_better: bool = True) -> pd.Series:
    """Percentile rank 100*(avg_rank-0.5)/n within each group. Groups smaller than `min_group`
    are ranked against the whole population. NaN -> 50 (neutral). Index is preserved."""
    v = values.astype(float)
    if not higher_is_better:
        v = -v
    g = groups.reindex(v.index)
    valid = v.notna()
    out = pd.Series(50.0, index=v.index)
    if valid.sum() == 0:
        return out
    pop = v[valid]
    pop_pct = 100 * (pop.rank(method="average") - 0.5) / len(pop)
    sizes = g[valid].map(g[valid].value_counts())
    grp_pct = pop.groupby(g[valid]).rank(method="average")
    grp_pct = 100 * (grp_pct - 0.5) / sizes
    out[valid] = np.where(sizes >= min_group, grp_pct, pop_pct)
    return out.clip(0, 100)


def piecewise(x: pd.Series, points: list[list[float]]) -> pd.Series:
    """Linear interpolation through `points`, constant beyond the ends; NaN stays NaN."""
    xs, ys = zip(*points)
    vals = np.interp(x.astype(float), xs, ys)
    return pd.Series(np.where(x.isna(), np.nan, vals), index=x.index)


def role_prior(events: pd.Series, minutes: pd.Series, groups: pd.Series) -> pd.Series:
    """Minutes-weighted per-90 rate of each group, mapped back to rows; empty group -> global rate."""
    df = pd.DataFrame({"e": events.values, "m": minutes.values, "g": groups.values}, index=events.index)
    tot = df.groupby("g")[["e", "m"]].sum()
    glob = df.e.sum() / df.m.sum() * 90 if df.m.sum() > 0 else 0.0
    rate = (tot.e / tot.m * 90).where(tot.m > 0, glob)
    return df.g.map(rate).astype(float)

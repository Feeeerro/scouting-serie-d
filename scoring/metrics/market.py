"""Market-side metrics: age value, under-quota rule, trajectory, reliability, contract, height."""
from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

from scoring.context import Context
from scoring.metrics.base import Metric, register
from scoring.metrics.playing_time import season_values
from scoring.normalize import piecewise, shrink_toward


def _players(ctx: Context) -> pd.DataFrame:
    return ctx.players.set_index("player_id")


@register("age_curve")
class AgeMetric(Metric):
    """Explicit curve on age at the reference date; goalkeepers shifted by POR_shift years."""

    def raw(self, ctx: Context) -> pd.Series:
        return _players(ctx).age_ref.astype(float)

    def score(self, ctx: Context, raw: pd.Series) -> pd.Series:
        curve = self.config["age_curve"]
        shift = raw.index.map(ctx.role_groups).to_series(index=raw.index).eq("POR") * curve["POR_shift"]
        return piecewise(raw - shift, curve["default"]).fillna(50.0)


@register("under_quota")
class UnderQuotaMetric(Metric):
    """100 if born in one of the configured under years for next season, else 0."""

    def raw(self, ctx: Context) -> pd.Series:
        return pd.to_numeric(_players(ctx).birth_year, errors="coerce").astype(float)

    def score(self, ctx: Context, raw: pd.Series) -> pd.Series:
        return raw.isin(self.config["under_years"]).astype(float) * 100


def contract_score(deadline: date | None, params: dict) -> float:
    if deadline is None or (isinstance(deadline, float) and np.isnan(deadline)):
        return float(params["unknown"])
    if deadline <= date.fromisoformat(params["free_until"]):
        return float(params["free"])
    for year in sorted(int(y) for y in params["by_year"]):
        if deadline.year <= year:
            return float(params["by_year"][year])
    return float(params["later"])


@register("contract")
class ContractMetric(Metric):
    """Ease of signing from the contract deadline (explicit values in config)."""

    def raw(self, ctx: Context) -> pd.Series:
        return _players(ctx).deadline.map(lambda d: d.year if isinstance(d, date) else np.nan).astype(float)

    def score(self, ctx: Context, raw: pd.Series) -> pd.Series:
        p = _players(ctx)
        return p.deadline.map(lambda d: contract_score(d if isinstance(d, date) else None,
                                                       self.config["contract"])).reindex(raw.index)


@register("trajectory")
class TrajectoryMetric(Metric):
    """Decay-weighted slope of the level-weighted share over the last 3 seasons, shrunk toward 0."""
    requires = ("player_seasons",)

    def raw(self, ctx: Context) -> pd.Series:
        sv = season_values(ctx)
        sv = sv[sv.season_end >= ctx.as_of - 2]
        w, x, y = sv.decay, sv.season_end.astype(float), sv.value
        g = sv.player_id
        xm = (w * x).groupby(g).transform("sum") / w.groupby(g).transform("sum")
        ym = (w * y).groupby(g).transform("sum") / w.groupby(g).transform("sum")
        num = (w * (x - xm) * (y - ym)).groupby(g).sum()
        den = (w * (x - xm) ** 2).groupby(g).sum()
        slope = (num / den).where(den > 0)
        n = (g.value_counts() - 1).reindex(slope.index).astype(float)
        out = shrink_toward(slope, n, 0.0, self.params["k"])
        return out.reindex(ctx.player_ids, fill_value=0.0)


@register("reliability")
class ReliabilityMetric(Metric):
    """Mean of min(share/target_share, 1) over seasons in a squad, shrunk toward the role mean."""
    requires = ("player_seasons",)

    def raw(self, ctx: Context) -> pd.Series:
        sv = season_values(ctx)
        ids = ctx.player_ids
        sv = sv.assign(r=(sv.share_total / self.params["target_share"]).clip(upper=1.0))
        mean = sv.groupby("player_id").r.mean().reindex(ids)
        n = sv.groupby("player_id").size().reindex(ids, fill_value=0).astype(float)
        roles = ctx.role_groups.reindex(ids)
        role_mean = mean.groupby(roles).mean()
        target = roles.map(role_mean).fillna(mean.mean() if mean.notna().any() else 0.5)
        return shrink_toward(mean, n, target, self.params["k"])


@register("height")
class HeightMetric(Metric):
    """Height percentile within the role among players with a valid height; missing -> 50."""

    def raw(self, ctx: Context) -> pd.Series:
        return _players(ctx).height.astype(float)

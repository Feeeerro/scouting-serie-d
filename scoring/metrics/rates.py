"""Per-90 rate metrics with league coefficients, recency decay and empirical-Bayes shrinkage."""
from __future__ import annotations

import pandas as pd

from scoring.context import Context
from scoring.metrics.base import Metric, register
from scoring.normalize import shrink_rate


def role_prior_d(ctx: Context, column: str) -> pd.Series:
    """Prior per-90 rate per role group: Serie D, season as_of, minutes-weighted; empty group -> global."""
    ps = ctx.player_seasons
    d = ps[(ps.tier == "D") & (ps.season_end == ctx.as_of)].merge(ctx.players[["player_id", "role_group"]])
    glob = d[column].sum() / d.minutes.sum() * 90 if d.minutes.sum() > 0 else 0.0
    tot = d.groupby("role_group")[[column, "minutes"]].sum()
    rate = (tot[column] / tot.minutes * 90).where(tot.minutes > 0, glob)
    return ctx.role_groups.map(rate).fillna(glob).astype(float)


def decayed_sums(ctx: Context, column: str, use_coef: bool) -> tuple[pd.Series, pd.Series]:
    ps = ctx.player_seasons
    coef = ps.tier.map(ctx.coefficients or ctx.config["coef_prior"]).fillna(1.0) if use_coef else 1.0
    ev = (ps[column] * coef * ps.decay).groupby(ps.player_id).sum()
    mins = (ps.minutes * ps.decay).groupby(ps.player_id).sum()
    ids = ctx.player_ids
    return ev.reindex(ids, fill_value=0.0), mins.reindex(ids, fill_value=0.0)


@register("rate")
class RateMetric(Metric):
    """params: event ('goals'|'assists'), k (prior strength in 90-minute games)."""
    requires = ("player_seasons",)

    def raw(self, ctx: Context) -> pd.Series:
        event = self.params["event"]
        ev, mins = decayed_sums(ctx, event, use_coef=True)
        return shrink_rate(ev, mins, role_prior_d(ctx, event).reindex(ev.index), self.params["k"])


@register("discipline")
class DisciplineMetric(Metric):
    """Weighted cards per 90 (yellow 1, double yellow 2, red 3); lower is better."""
    requires = ("player_seasons",)
    higher_is_better = False

    def raw(self, ctx: Context) -> pd.Series:
        ev, mins = decayed_sums(ctx, "cards_w", use_coef=False)
        return shrink_rate(ev, mins, role_prior_d(ctx, "cards_w").reindex(ev.index), self.params["k"])

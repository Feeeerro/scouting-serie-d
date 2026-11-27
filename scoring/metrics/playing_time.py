"""Playing-time metrics: coach trust (share of available minutes), starter vs sub, career level."""
from __future__ import annotations

import pandas as pd

from scoring.context import Context
from scoring.metrics.base import Metric, register
from scoring.normalize import shrink_toward


def season_values(ctx: Context) -> pd.DataFrame:
    """Per (player, season): value = Σ share_tier * level_tier with Σ share capped at 1. The cap is
    filled from the highest level down (monotone in every tier's minutes; a proportional rescale
    would let extra lower-tier minutes lower the value). share_total = min(Σ share, 1)."""
    ps = ctx.player_seasons.sort_values(["player_id", "season_end", "level"], ascending=[True, True, False])
    taken_before = ps.groupby(["player_id", "season_end"]).share.cumsum() - ps.share
    capped = ps.share.clip(upper=(1.0 - taken_before).clip(lower=0.0))
    ps = ps.assign(sl=capped * ps.level, capped=capped)
    g = ps.groupby(["player_id", "season_end"]).agg(share_total=("capped", "sum"), value=("sl", "sum"),
                                                    decay=("decay", "first")).reset_index()
    return g[["player_id", "season_end", "value", "share_total", "decay"]]


@register("starter_share")
class StarterShareMetric(Metric):
    """Decay-weighted mean of seasonal level-weighted share; seasons not in a squad do not count."""
    requires = ("player_seasons",)

    def raw(self, ctx: Context) -> pd.Series:
        sv = season_values(ctx)
        num = (sv.value * sv.decay).groupby(sv.player_id).sum()
        den = sv.decay.groupby(sv.player_id).sum()
        return (num / den).reindex(ctx.player_ids, fill_value=0.0)


@register("minutes_per_app")
class MinutesPerAppMetric(Metric):
    """Minutes per appearance, shrunk toward the role ratio (k appearances); 0 apps -> role ratio."""
    requires = ("player_seasons",)

    def raw(self, ctx: Context) -> pd.Series:
        ps = ctx.player_seasons
        ids = ctx.player_ids
        mins = (ps.minutes * ps.decay).groupby(ps.player_id).sum().reindex(ids, fill_value=0.0)
        apps = (ps.appearances * ps.decay).groupby(ps.player_id).sum().reindex(ids, fill_value=0.0)
        roles = ctx.role_groups.reindex(ids)
        tot = pd.DataFrame({"m": mins, "a": apps, "g": roles}).groupby("g")[["m", "a"]].sum()
        glob = mins.sum() / apps.sum() if apps.sum() > 0 else 90.0
        role_ratio = (tot.m / tot.a).where(tot.a > 0, glob)
        target = roles.map(role_ratio).fillna(glob)
        value = (mins / apps).where(apps > 0)
        return shrink_toward(value, apps, target, self.params["k"])


@register("career_level")
class CareerLevelMetric(Metric):
    """Σ decay * share * level over the window (a sum: more good seasons = more pedigree)."""
    requires = ("player_seasons",)

    def raw(self, ctx: Context) -> pd.Series:
        sv = season_values(ctx)
        return (sv.value * sv.decay).groupby(sv.player_id).sum().reindex(ctx.player_ids, fill_value=0.0)

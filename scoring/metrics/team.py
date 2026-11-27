"""Team context weighted by involvement: the team's standing relative to its group (z-score per
match), credited in proportion to the share of the team's minutes the player was on the pitch.
One class, three configured metrics (goals against, goals for, points)."""
from __future__ import annotations

import pandas as pd

from scoring.context import Context
from scoring.metrics.base import Metric, register

STATS = {"ga": ("ga", -1.0), "gf": ("gf", 1.0), "points": ("points", 1.0)}


def team_z(standings: pd.DataFrame, stat: str) -> pd.DataFrame:
    col, sign = STATS[stat]
    st = standings[standings.matches > 0].copy()
    st["x"] = st[col] / st.matches
    grp = st.groupby(["season_end", "group_id"]).x
    sd = grp.transform(lambda v: v.std(ddof=0))
    mean = grp.transform("mean")
    flat = sd <= 1e-9 * mean.abs().clip(lower=1.0)          # equal values up to float rounding
    st["z"] = (sign * (st.x - mean) / sd).where(~flat, 0.0)
    return st[["team_id", "season_end", "matches", "z"]]


@register("team_context")
class TeamContextMetric(Metric):
    """params: stat in {'ga', 'gf', 'points'}. No Serie D season -> 0 (neutral)."""
    requires = ("standings",)

    def raw(self, ctx: Context) -> pd.Series:
        lo = ctx.as_of - ctx.config["window"] + 1
        s = ctx.stats[(ctx.stats.tier == "D") & ctx.stats.team_id.notna() & ctx.stats.season_end.between(lo, ctx.as_of)]
        pts = s.groupby(["player_id", "team_id", "season_end"], as_index=False).minutes.sum()
        pts = pts.merge(team_z(ctx.standings, self.params["stat"]), on=["team_id", "season_end"])
        pts["contrib"] = pts.z * (pts.minutes / (pts.matches * 90)).clip(upper=1.0)
        per_season = pts.groupby(["player_id", "season_end"], as_index=False).contrib.sum()
        per_season["decay"] = ctx.config["decay"] ** (ctx.as_of - per_season.season_end)
        num = (per_season.contrib * per_season.decay).groupby(per_season.player_id).sum()
        den = per_season.decay.groupby(per_season.player_id).sum()
        return (num / den).reindex(ctx.player_ids, fill_value=0.0)

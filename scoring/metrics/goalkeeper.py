"""Goalkeeper metrics. Only goalkeepers have individual goals-against, which allows a true
with/without comparison (team goals conceded while he was off the pitch). Non-goalkeepers get NaN
(neutral 50); these metrics are weighted only for POR."""
from __future__ import annotations

import pandas as pd

from scoring.context import Context
from scoring.metrics.base import Metric, register
from scoring.normalize import shrink_toward


def _gk_ids(ctx: Context) -> pd.Index:
    return pd.Index(ctx.players.loc[ctx.players.role_group == "POR", "player_id"])


def gk_team_seasons(ctx: Context) -> pd.DataFrame:
    """Goalkeeper Serie D rows in the window joined with standings and the group mean GA per match."""
    lo = ctx.as_of - ctx.config["window"] + 1
    s = ctx.stats[(ctx.stats.tier == "D") & ctx.stats.team_id.notna() & ctx.stats.season_end.between(lo, ctx.as_of)
                  & ctx.stats.player_id.isin(_gk_ids(ctx))]
    s = s.groupby(["player_id", "team_id", "season_end"], as_index=False)[["minutes", "goals_conceded"]].sum()
    st = ctx.standings[ctx.standings.matches > 0].copy()
    st["ga_pm"] = st.ga / st.matches
    st["group_ga_pm"] = st.groupby(["season_end", "group_id"]).ga_pm.transform("mean")
    s = s.merge(st[["team_id", "season_end", "matches", "ga", "group_ga_pm"]], on=["team_id", "season_end"])
    s["decay"] = ctx.config["decay"] ** (ctx.as_of - s.season_end)
    return s


def _outfield_nan(ctx: Context, values: pd.Series) -> pd.Series:
    gk = _gk_ids(ctx)
    out = pd.Series(float("nan"), index=ctx.player_ids)
    out[gk] = values.reindex(gk).values
    return out


@register("gk_goals_against")
class GkGoalsAgainstMetric(Metric):
    """GA per 90 minus the group's GA per match, minutes*decay weighted, shrunk toward 0."""
    higher_is_better = False
    requires = ("standings",)

    def raw(self, ctx: Context) -> pd.Series:
        s = gk_team_seasons(ctx)
        s = s[s.minutes > 0]
        s["rel"] = s.goals_conceded / (s.minutes / 90) - s.group_ga_pm
        w = s.minutes * s.decay
        val = (s.rel * w).groupby(s.player_id).sum() / w.groupby(s.player_id).sum()
        n = (w / 90).groupby(s.player_id).sum()
        gk = _gk_ids(ctx)
        shrunk = shrink_toward(val.reindex(gk), n.reindex(gk, fill_value=0.0), 0.0, self.params["k"])
        return _outfield_nan(ctx, shrunk)


@register("gk_clean_sheets")
class GkCleanSheetMetric(Metric):
    """Clean sheets per appearance (all league tiers), shrunk toward the goalkeepers' mean."""
    requires = ("player_seasons",)

    def raw(self, ctx: Context) -> pd.Series:
        gk = _gk_ids(ctx)
        ps = ctx.player_seasons[ctx.player_seasons.player_id.isin(gk)]
        cs = (ps.clean_sheets * ps.decay).groupby(ps.player_id).sum().reindex(gk, fill_value=0.0)
        apps = (ps.appearances * ps.decay).groupby(ps.player_id).sum().reindex(gk, fill_value=0.0)
        target = cs.sum() / apps.sum() if apps.sum() > 0 else 0.0
        return _outfield_nan(ctx, shrink_toward((cs / apps).where(apps > 0), apps, target, self.params["k"]))


@register("gk_on_off")
class GkOnOffMetric(Metric):
    """Team GA/90 without him minus his GA/90, shrunk by min(his minutes, others' minutes)."""
    requires = ("standings",)

    def raw(self, ctx: Context) -> pd.Series:
        s = gk_team_seasons(ctx)
        team_min = s.matches * 90
        off_min = team_min - s.minutes
        s = s[(s.minutes > 0) & (off_min > 0)].copy()
        off_min = off_min[s.index]
        on = s.goals_conceded / (s.minutes / 90)
        off = (s.ga - s.goals_conceded).clip(lower=0) / (off_min / 90)
        n = pd.concat([s.minutes, off_min], axis=1).min(axis=1) / 90
        k = self.params["k"]
        s["val"] = (off - on) * n / (n + k)
        per_season = s.groupby(["player_id", "season_end"], as_index=False).agg(val=("val", "mean"),
                                                                                decay=("decay", "first"))
        num = (per_season.val * per_season.decay).groupby(per_season.player_id).sum()
        den = per_season.decay.groupby(per_season.player_id).sum()
        return _outfield_nan(ctx, (num / den).reindex(_gk_ids(ctx), fill_value=0.0))

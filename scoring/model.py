"""Aggregation: per-role weighted means -> Rendimento, Mercato, Finale (spec §9)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from scoring.context import Context
from scoring.normalize import percentile_in_group


def aggregate(players: pd.DataFrame, metric_scores: dict[str, pd.Series], weights: dict, final_weight: float,
              min_group: int = 30) -> pd.DataFrame:
    """Weights are normalised to sum 1 per role and axis. A metric with no weight for a player's role
    is reported as NaN (blank), never as 0. A role without weights is an explicit error."""
    ids = pd.Index(players.player_id)
    roles = players.set_index("player_id").role_group.reindex(ids)
    out = pd.DataFrame(index=ids)
    used = pd.DataFrame(False, index=ids, columns=list(metric_scores))
    for axis in ("rendimento", "mercato"):
        col = pd.Series(np.nan, index=ids)
        for group in roles.unique():
            if group not in weights[axis]:
                raise ValueError(f"nessun peso '{axis}' per il gruppo di ruolo '{group}'")
            w = weights[axis][group]
            total = sum(w.values())
            mask = roles == group
            col[mask] = sum(metric_scores[m].reindex(ids)[mask] * (v / total) for m, v in w.items())
            used.loc[mask, list(w)] = True
        out[axis] = col
    out["punteggio_finale"] = final_weight * out.rendimento + (1 - final_weight) * out.mercato
    out["percentile_ruolo"] = percentile_in_group(out.punteggio_finale, roles, min_group)
    for m, s in metric_scores.items():
        out[m] = s.reindex(ids).where(used[m])
    return out.reset_index(names="player_id")


def confidence(ctx: Context) -> pd.Series:
    ps = ctx.player_seasons
    mins = (ps.minutes * ps.decay).groupby(ps.player_id).sum()
    return (mins / ctx.config["season_minutes_d"]).clip(upper=1.0).reindex(ctx.player_ids, fill_value=0.0)

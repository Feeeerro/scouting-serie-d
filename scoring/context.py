"""Shared state passed to every metric."""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd


@dataclass
class Context:
    config: dict
    as_of: int
    players: pd.DataFrame
    stats: pd.DataFrame
    standings: pd.DataFrame
    player_seasons: pd.DataFrame | None = None
    coefficients: dict[str, float] | None = None
    tables: dict = field(default_factory=dict)

    @property
    def player_ids(self) -> pd.Index:
        return pd.Index(self.players.player_id, name="player_id")

    @property
    def role_groups(self) -> pd.Series:
        return self.players.set_index("player_id").role_group

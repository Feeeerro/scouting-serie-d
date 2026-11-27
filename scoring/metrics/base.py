"""Metric interface and registry.

A metric is a class registered under a `type` key; the config instantiates it under a `name` with
`params`. Every metric returns one row per player with a raw value and a 0-100 score.
"""
from __future__ import annotations

import pandas as pd

from scoring.context import Context
from scoring.normalize import percentile_in_group

REGISTRY: dict[str, type["Metric"]] = {}


def register(type_key: str):
    def deco(cls):
        cls.type_key = type_key
        REGISTRY[type_key] = cls
        return cls
    return deco


class Metric:
    type_key: str = ""
    higher_is_better: bool = True
    requires: tuple[str, ...] = ()       # Context attributes or ctx.tables keys needed

    def __init__(self, name: str, params: dict, config: dict):
        self.name, self.params, self.config = name, params or {}, config

    def raw(self, ctx: Context) -> pd.Series:   # indexed by player_id; NaN = neutral
        raise NotImplementedError

    def score(self, ctx: Context, raw: pd.Series) -> pd.Series:
        groups = ctx.role_groups.reindex(raw.index)
        return percentile_in_group(raw, groups, self.config["percentile"]["min_group"], self.higher_is_better)

    def compute(self, ctx: Context) -> pd.DataFrame:
        for req in self.requires:
            if getattr(ctx, req, None) is None and req not in ctx.tables:
                raise ValueError(f"metrica '{self.name}': manca il dato richiesto '{req}'")
        ids = ctx.player_ids
        raw = self.raw(ctx).reindex(ids).astype(float)
        score = self.score(ctx, raw).reindex(ids).astype(float).fillna(50.0).clip(0, 100)
        return pd.DataFrame({"player_id": ids.values, "raw": raw.values, "score": score.values})


def build_metrics(config: dict, only: list[str] | None = None) -> dict[str, Metric]:
    """Instantiate configured metrics. Weighted-but-unconfigured metric -> ValueError;
    unregistered type -> KeyError naming the metric."""
    import scoring.metrics  # noqa: F401  (registers all metric modules)
    configured = config["metrics"]
    required_groups = set(config["roles"]) | {"GEN"}
    for axis in ("rendimento", "mercato"):
        missing = required_groups - set(config["weights"].get(axis, {}))
        if missing:
            raise ValueError(f"nessun peso '{axis}' per i gruppi di ruolo: {', '.join(sorted(missing))}")
    for axis, groups in config["weights"].items():
        for group, weights in groups.items():
            for m in weights:
                if m not in configured:
                    raise ValueError(f"pesi '{axis}/{group}': metrica '{m}' non definita in 'metrics'")
    out = {}
    for name in (only if only is not None else configured):
        spec = configured[name]
        if spec["type"] not in REGISTRY:
            raise KeyError(f"metrica '{name}': tipo '{spec['type']}' non registrato")
        out[name] = REGISTRY[spec["type"]](name, spec.get("params", {}), config)
    return out

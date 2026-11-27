"""Properties every metric must satisfy (spec §13). Parametrised over every metric in the config."""
from copy import deepcopy

import pytest

import scoring.metrics  # noqa: F401  (populates the registry)
from scoring.config import load_config
from scoring.metrics.base import REGISTRY, build_metrics

_CFG = load_config()
METRIC_NAMES = list(_CFG["metrics"])


@pytest.mark.parametrize("name", METRIC_NAMES)
def test_metric_range_no_nan_all_players(ctx_mini, cfg, name):
    out = build_metrics(cfg, only=[name])[name].compute(ctx_mini)
    assert set(out.player_id) == set(ctx_mini.players.player_id)
    assert out.player_id.is_unique
    assert out.score.between(0, 100).all() and out.score.notna().all()


@pytest.mark.parametrize("name", METRIC_NAMES)
def test_metric_on_real_db(real_ctx, cfg, name):
    out = build_metrics(cfg, only=[name])[name].compute(real_ctx)
    assert len(out) == 4343 and out.score.between(0, 100).all() and out.score.notna().all()


def test_every_configured_type_is_registered(cfg):
    assert {m["type"] for m in cfg["metrics"].values()} <= set(REGISTRY)


def test_unknown_metric_type_is_explicit_error(cfg):
    bad = deepcopy(cfg)
    bad["metrics"]["boh"] = {"type": "inesistente", "params": {}}
    with pytest.raises(KeyError, match="boh"):
        build_metrics(bad, only=["boh"])


def test_weighted_metric_missing_from_metrics_is_error(cfg):
    bad = deepcopy(cfg)
    bad["weights"]["rendimento"]["ATT"]["fantasma"] = 0.1
    with pytest.raises(ValueError, match="fantasma"):
        build_metrics(bad)

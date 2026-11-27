"""End-to-end orchestration."""
from __future__ import annotations

from pathlib import Path

from scoring.calibration import estimate_coefficients
from scoring.context import Context
from scoring.prepare import prepare
from scoring.sources import SOURCES


def build_context_from_tables(tables: dict, config: dict, as_of: int | None = None) -> Context:
    ctx = prepare(tables, config, as_of or config["as_of"])
    coefs = estimate_coefficients(ctx)
    ctx.coefficients = dict(zip(coefs.tier, coefs.used))
    ctx.tables["coefficients"] = coefs
    return ctx


def build_context(db_path: str | Path, config: dict, as_of: int | None = None) -> Context:
    tables = SOURCES[config.get("source", "transfermarkt_sqlite")](db_path)
    return build_context_from_tables(tables, config, as_of)

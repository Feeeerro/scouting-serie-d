"""Command line: python -m scoring run | validate | report."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from scoring.config import load_config


def _cmd_run(args) -> int:
    from scoring.output import write_outputs
    from scoring.pipeline import run
    cfg = load_config(args.config)
    res = run(args.db, cfg, args.as_of)
    paths = write_outputs(res, Path(args.out), cfg)
    log = res.ctx.tables["log"]
    print(f"giocatori: {len(res.scores)} | righe scartate per stagione: {log['dropped_rows_season']}")
    print(f"righe per categoria: {log['tier_counts']}")
    print(f"scritto: {paths['csv']} e {paths['db']} (run {paths['run_id']})")
    return 0


def _cmd_validate(args) -> int:
    from scoring.validation import run_validation, write_validation
    cfg = load_config(args.config)
    v = run_validation(Path(args.db), cfg)
    print(write_validation(v, Path(args.out)))
    return 0


def _cmd_report(args) -> int:
    import pandas as pd
    from scoring.report import sanity_report
    scores = pd.read_csv(args.csv, sep=";", encoding="utf-8-sig")
    txt = sanity_report(scores, args.top)
    out = Path(args.csv).with_name("report_sanita.txt")
    out.write_text(txt, encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    print(txt)
    return 0


def _cmd_web(args) -> int:
    from datetime import date
    from scoring.pipeline import load_source, run_tables
    from scoring.webexport import build_web_records, role_points, season_history, write_web_data
    cfg = load_config(args.config)
    tables = load_source(args.db, cfg)
    res = run_tables(tables, cfg)
    stagioni = list(range(cfg["as_of"] - cfg["window"] + 1, cfg["as_of"] + 1))
    storico = season_history(tables, cfg, stagioni)
    meta = {"stagione": "2025/26", "mercato": "2026/27", "generato": date.today().isoformat(),
            "under": cfg["under_years"], "soglia_bravo": cfg["web"]["bravo_pct"],
            "soglia_appetibile": cfg["web"]["appetibile_pct"], "peso_qualita": cfg["final_weight"],
            "pesi": role_points(cfg)}
    path = write_web_data(build_web_records(res, cfg, storico), Path(args.out), meta)
    print(f"scritto: {path} ({len(res.scores)} giocatori)")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="scoring")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("run", "validate"):
        s = sub.add_parser(name)
        s.add_argument("--db", default="seried.db")
        s.add_argument("--out", default="output")
        s.add_argument("--config", default=None)
        s.add_argument("--as-of", dest="as_of", type=int, default=None)
    r = sub.add_parser("report")
    r.add_argument("--csv", default="output/punteggi.csv")
    r.add_argument("--top", type=int, default=20)
    w = sub.add_parser("web")
    w.add_argument("--db", default="seried.db")
    w.add_argument("--out", default="webapp/data.js")
    w.add_argument("--config", default=None)
    args = p.parse_args(argv)
    return {"run": _cmd_run, "validate": _cmd_validate, "report": _cmd_report, "web": _cmd_web}[args.cmd](args)

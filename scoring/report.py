"""Sanity report: top N per role group and score distribution (quantiles + text histogram)."""
from __future__ import annotations

import pandas as pd

TOP_COLS = ["nome", "squadra_attuale", "eta_2026_27", "punteggio_finale", "rendimento", "mercato", "confidenza"]


def _histogram(values: pd.Series, width: int = 40) -> list[str]:
    clipped = values.clip(0, 99.999)            # 100 falls in the last bin
    counts = pd.cut(clipped, bins=range(0, 101, 10), right=False).value_counts(sort=False)
    peak = max(int(counts.max()), 1)
    return [f"  {int(b.left):3d}-{int(b.right):3d} | {'#' * round(width * c / peak):<{width}} {c}"
            for b, c in counts.items()]


def sanity_report(scores: pd.DataFrame, top_n: int = 20) -> str:
    lines: list[str] = []
    for group, df in sorted(scores.groupby("gruppo_ruolo"), key=lambda x: x[0]):
        df = df.sort_values("punteggio_finale", ascending=False)
        lines.append(f"== {group} == ({len(df)} giocatori)")
        top = df[TOP_COLS].head(top_n).copy()
        top.insert(0, "#", range(1, len(top) + 1))
        lines.append(top.to_string(index=False, float_format=lambda v: f"{v:.1f}"))
        q = df.punteggio_finale.quantile([0, .1, .25, .5, .75, .9, 1])
        lines.append("Distribuzione punteggio_finale: " + "  ".join(
            f"{lab}={v:.1f}" for lab, v in zip(["min", "p10", "p25", "p50", "p75", "p90", "max"], q)))
        lines.extend(_histogram(df.punteggio_finale))
        lines.append("")
    return "\n".join(lines)

"""Export of the computed scores for the local scouting web app (webapp/).

Writes `window.SCOUTING_DATA = {...};` so the page works by opening index.html directly,
with no server and no network.
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

import pandas as pd

from scoring.normalize import percentile_in_group
from scoring.validation import build_features

TIER_LABELS = {"A": "Serie A", "B": "Serie B", "C": "Serie C", "D": "Serie D", "P1": "Primavera 1",
               "P2": "Primavera 2", "P_OLD": "Primavera", "U18": "Under 18/19", "U17": "Under 17",
               "ESTERO_1": "Estero (prima fascia)", "ESTERO_2": "Estero"}


def classify(q_pct: float, m_pct: float, thr_q: float, thr_m: float) -> str:
    """'top' = good and attractive, 'bravo' = good, 'appetibile' = attractive, '' = neither."""
    good, attractive = q_pct >= thr_q, m_pct >= thr_m
    return "top" if good and attractive else "bravo" if good else "appetibile" if attractive else ""


def role_points(config: dict) -> dict[str, dict[str, float]]:
    """Points (out of 100) each component can bring to the final score, per role group:
    weight within its axis (normalised) × final_weight (Rendimento) or 1 − final_weight (Mercato)."""
    w = config["final_weight"]
    out = {}
    for group in config["roles"]:
        pts = {}
        for axis, share in (("rendimento", w), ("mercato", 1 - w)):
            weights = config["weights"][axis][group]
            total = sum(weights.values())
            for metric, v in weights.items():
                pts[metric] = round(v / total * share * 100, 2)
        out[group] = pts
    return out


def _season_label(season_end: int) -> str:
    return f"{(season_end - 1) % 100:02d}/{season_end % 100:02d}"


def season_history(tables: dict, config: dict, seasons: list[int]) -> dict[int, list[dict]]:
    """Voto a fine stagione: per ogni stagione rilancia il modello come se fossimo alla fine
    di quella stagione, con la stessa finestra di 4 stagioni del voto finale.

    Restituisce {player_id: [{"stagione", "voto", "qualita", "appetibilita"}, ...]},
    dalla stagione piu' vecchia alla piu' recente. Un giocatore compare in una stagione
    solo se ha almeno una stagione di campionato nella finestra fino a quel momento.
    """
    storico: dict[int, list[dict]] = {}
    for stagione in sorted(seasons):
        risultato = build_features(tables, config, stagione)
        con_dati = set(risultato.ctx.player_seasons.player_id)
        for riga in risultato.scores.itertuples():
            pid = int(riga.player_id)
            if pid not in con_dati:
                continue
            storico.setdefault(pid, []).append({
                "stagione": _season_label(stagione),
                "voto": round(float(riga.punteggio_finale), 1),
                "qualita": round(float(riga.rendimento), 1),
                "appetibilita": round(float(riga.mercato), 1),
            })
    return storico


def _last_season(ctx) -> dict[int, dict]:
    s = ctx.stats[(ctx.stats.tier == "D") & (ctx.stats.season_end == ctx.as_of)]
    g = s.groupby("player_id")[["appearances", "minutes", "goals", "assists", "goals_conceded", "clean_sheets"]].sum()
    gk = set(ctx.players.loc[ctx.players.role_group == "POR", "player_id"])
    out = {}
    for pid, r in g.iterrows():
        d = {"presenze": int(r.appearances), "minuti": int(r.minutes), "gol": int(r.goals), "assist": int(r.assists)}
        if pid in gk:
            d = {"presenze": d["presenze"], "minuti": d["minuti"], "gol_subiti": int(r.goals_conceded),
                 "porta_inviolata": int(r.clean_sheets)}
        out[int(pid)] = d
    return out


def _best_category(ctx, min_share: float = 0.25) -> dict[int, tuple[str, str]]:
    ps = ctx.player_seasons[ctx.player_seasons.share >= min_share]
    ps = ps.sort_values(["player_id", "level", "season_end"], ascending=[True, False, False])
    best = ps.groupby("player_id").head(1)
    return {int(r.player_id): (TIER_LABELS.get(r.tier, r.tier), _season_label(int(r.season_end)))
            for r in best.itertuples()}


def _clean(v):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return None
    return v


def build_web_records(result, config: dict, history: dict | None = None) -> list[dict]:
    web = config.get("web", {})
    thr_q, thr_m = web.get("bravo_pct", 70), web.get("appetibile_pct", 70)
    s = result.scores.set_index("player_id")
    groups = s.gruppo_ruolo
    q_pct = percentile_in_group(s.rendimento, groups, min_group=1)
    m_pct = percentile_in_group(s.mercato, groups, min_group=1)
    rank = s.groupby("gruppo_ruolo").punteggio_finale.rank(ascending=False, method="min")
    n_role = groups.map(groups.value_counts())
    facts, best = _last_season(result.ctx), _best_category(result.ctx)
    players = result.ctx.players.set_index("player_id")
    metrics = list(config["metrics"])
    records = []
    for pid, r in s.iterrows():
        pid = int(pid)
        comps = {m: int(round(r[m])) for m in metrics if not pd.isna(r[m])}
        girone = re.sub(r"^Serie D - ([A-I])$", r"Girone \1", str(r.categoria))
        conf = float(r.confidenza)
        by = players.birth_year.get(pid)
        cat = best.get(pid)
        records.append({
            "id": pid, "nome": r.nome, "ruolo": _clean(r.ruolo) or "Non indicato", "gruppo": r.gruppo_ruolo,
            "squadra": r.squadra_attuale, "girone": girone,
            "eta": _clean(None if pd.isna(r.eta_2026_27) else round(float(r.eta_2026_27), 1)),
            "anno": None if by is None or pd.isna(by) else int(by),
            "under": bool(r.get("fascia_under", 0) == 100) if "fascia_under" in r else False,
            "voto": round(float(r.punteggio_finale), 1),
            "qualita": round(float(r.rendimento), 1), "appetibilita": round(float(r.mercato), 1),
            "qualita_pct": round(float(q_pct[pid]), 1), "appetibilita_pct": round(float(m_pct[pid]), 1),
            "profilo": classify(q_pct[pid], m_pct[pid], thr_q, thr_m),
            "rank_ruolo": int(rank[pid]), "n_ruolo": int(n_role[pid]),
            "dati": "completi" if conf >= 0.7 else "parziali" if conf >= 0.3 else "scarsi",
            "stagione": facts.get(pid),
            "categoria_top": cat[0] if cat else None, "categoria_top_stagione": cat[1] if cat else None,
            "componenti": comps,
            "storico": (history or {}).get(pid, []),
        })
    return records


def write_web_data(records: list[dict], path: Path, meta: dict) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps({"meta": meta, "giocatori": records}, ensure_ascii=False, allow_nan=False,
                         separators=(",", ":"))
    path.write_text(f"window.SCOUTING_DATA = {payload};\n", encoding="utf-8")
    return path

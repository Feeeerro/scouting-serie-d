from scoring.pipeline import run
from scoring.report import sanity_report


def test_report_has_every_role(mini_db, cfg):
    scores = run(mini_db, cfg).scores
    txt = sanity_report(scores, top_n=3)
    for g in scores.gruppo_ruolo.unique():
        assert f"== {g} ==" in txt


def test_report_top_n_limited_and_sorted(mini_db, cfg):
    scores = run(mini_db, cfg).scores
    txt = sanity_report(scores, top_n=1)
    block = txt.split("== POR ==")[1].split("==")[0]
    best = scores[scores.gruppo_ruolo == "POR"].sort_values("punteggio_finale").nome.iloc[-1]
    worst = scores[scores.gruppo_ruolo == "POR"].sort_values("punteggio_finale").nome.iloc[0]
    assert best in block and worst not in block.split("Distribuzione")[0]
    assert "p50" in block

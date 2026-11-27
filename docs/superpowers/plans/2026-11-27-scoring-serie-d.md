# Punteggio di appetibilità Serie D — Piano di implementazione

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Calcolo batch di un punteggio 0–100 (Rendimento, Mercato, Finale e componenti) per ogni giocatore di `seried.db`, salvato in `output/scores.db` e `output/punteggi.csv`, con verifica empirica e MODEL.md.

**Architecture:** Pacchetto `scoring/` a pipeline: sorgente read-only → pulizia in tabelle canoniche (`Context`) → calibrazione coefficienti di categoria → metriche registrate (un modulo per famiglia, istanziate dalla config) → aggregazione per gruppo di ruolo → output. Tutto è calcolato rispetto a una stagione `as_of`, così la stessa pipeline con `as_of=2025` alimenta la verifica.

**Tech Stack:** Python 3.10, pandas, numpy, pyyaml, pytest, sqlite3 (stdlib).

**Spec:** `docs/superpowers/specs/2026-11-27-scoring-serie-d-design.md` — le sezioni citate come §N sono di questo file; i valori numerici (pesi, curve, livelli, prior) vanno copiati da lì.

## Global Constraints

- Il DB originale si apre solo con URI `file:<path>?mode=ro`; nessuna scrittura. Test con hash SHA-256 prima/dopo.
- Output solo in `output/scores.db` e `output/punteggi.csv` (UTF-8 con BOM, separatore `;`, decimali con il punto).
- Ogni metrica restituisce **una riga per ogni giocatore di `players`**, punteggio in [0, 100], mai NaN.
- `player_id` in uscita identico al DB (intero).
- Stagione di riferimento `as_of` = 2026 (25/26); finestra 4 stagioni; decadimento 0.55^k.
- Anni under 26/27: `[2006, 2007, 2008]`. Età calcolata al 2027-01-01.
- Finale = 0.65·Rendimento + 0.35·Mercato. `tetto_giovanili = 0.85` su `coef` di P1, P2, P_OLD, U18, U17.
- Ogni valore numerico del modello sta in `scoring/config.yaml`, non nel codice.
- Nomi delle colonne CSV come in spec §11, in italiano.
- Comandi da `C:\Users\ferra\Desktop\ASI_Claude` con l'ambiente `.venv` attivo; pytest come `.venv/Scripts/python -m pytest`.

## Review Focus

1. Giocatore con due squadre di D nella stessa stagione (634 casi reali): la titolarità usa il massimo delle giornate, non la somma — test in Task 3.
2. Nome competizione strano o con caratteri non ASCII (`Taça de Portugal`, `ÖFB-Cup`): classificato senza errori, mai NULL — test in Task 2.
3. Scadenza contratto malformata (`'�'`, `'30/07/2027'`, NULL): punteggio contratto definito (sconosciuta → 70) — test in Task 10.
4. Gruppo di ruolo con tutti valori uguali o deviazione standard 0 (es. girone con GA identici): niente NaN, percentile 50 — test in Task 4 e Task 8.
5. Config che cita una metrica non registrata o un ruolo senza pesi: errore esplicito con il nome, non salto silenzioso — test in Task 6 e Task 11.

---

## Struttura dei file

```
.gitignore                      .venv/, output/, __pycache__/, .pytest_cache/
requirements.txt                pandas, numpy, pyyaml, pytest
scoring/__init__.py
scoring/__main__.py             entrypoint → cli.main()
scoring/config.yaml             tutti i parametri (spec §6–§9)
scoring/config.py               load_config()
scoring/sources/__init__.py     SOURCES registry
scoring/sources/transfermarkt.py  load_tables()
scoring/prepare.py              pulizia, Context, player_seasons
scoring/context.py              dataclass Context
scoring/normalize.py            shrink_rate, percentile_in_group, piecewise
scoring/calibration.py          estimate_coefficients()
scoring/metrics/__init__.py     importa i moduli → popola il registro
scoring/metrics/base.py         Metric, register, build_metrics
scoring/metrics/rates.py        RateMetric (gol_90, assist_90), DisciplineMetric
scoring/metrics/playing_time.py titolarita, minuti_per_presenza, livello_carriera
scoring/metrics/team.py         TeamContextMetric
scoring/metrics/goalkeeper.py   por_gol_subiti, por_clean_sheet, por_con_senza
scoring/metrics/market.py       eta, fascia_under, traiettoria, affidabilita, contratto, altezza
scoring/model.py                aggregate()
scoring/pipeline.py             run() → Result
scoring/output.py               write_outputs()
scoring/validation.py           run_validation()
scoring/report.py               sanity_report()
scoring/cli.py                  run | validate | report
tests/conftest.py               make_db(), mini_db, cfg, real_db
tests/test_*.py
MODEL.md
```

**Commit:** lavorare su un branch `feature/scoring` (il repo non ha ancora commit: il primo commit su `main` contiene solo `.gitignore` e la spec). Un commit per task.

---

### Task 1: Ambiente, config, sorgente read-only

**Files:**
- Create: `.gitignore`, `requirements.txt`, `scoring/__init__.py`, `scoring/config.yaml`, `scoring/config.py`, `scoring/sources/__init__.py`, `scoring/sources/transfermarkt.py`, `tests/conftest.py`, `tests/test_sources.py`

**Interfaces:**
- Produces:
  - `load_config(path: str | Path | None = None) -> dict` (default `scoring/config.yaml`)
  - `load_tables(db_path: str | Path) -> dict[str, pd.DataFrame]` con chiavi `players, teams, team_names, player_stats, standings`
  - `SOURCES: dict[str, Callable[[Path], dict[str, DataFrame]]]` con `"transfermarkt_sqlite": load_tables`
  - `tests/conftest.py`: `make_db(path: Path, players: list[dict], stats: list[dict], standings: list[dict], teams: list[dict]) -> Path` che crea un SQLite con lo **stesso schema** di `seried.db` (copiare i `CREATE TABLE` dal DB); fixture `cfg` (config caricata), `real_db` (Path di `seried.db`, `pytest.skip` se assente), `mini_db` (vedi sotto), `mini_tables` (copia profonda di `load_tables(mini_db)`), costanti `ATT1_ID, ATT2_ID, POR1_ID, POR2_ID, DC1_ID, DC2_ID, ZERO_ID, NOSTAT_ID, GENX_ID, MOVER_ID, YOUNG_ID`.
  - Helper aggiunti in `conftest.py` dai task che li usano per primi: `bump(tables, pid, season_end, field, delta)` (campi di `player_stats`; Task 6), `score_of`, `prior_for` (Task 6), `set_team_ga(tables, team_name, season_end, to=None, delta=None)`, `set_all_ga_equal(tables, season_end)` (Task 8), `synthetic_players_ctx(cfg, rows: list[tuple[role_group, age]])` (Task 10), `final_of` (Task 11). Nei test, `add_goals/add_cards/add_minutes/add_goals_conceded/add_clean_sheets(t, pid, s, d)` sono alias di `bump` sul campo corrispondente.

**Scenario `mini_db`** (riusato da tutti i task; un girone `A` di D con 3 squadre `T1, T2, T3`, stagioni 24/25 e 25/26, 34 partite, più storico in altre categorie):
- `ATT1` Punta centrale, 25/26 T1: 30 pres, 2500', 15 gol, 3 assist.
- `ATT2` Punta centrale, 25/26 T2: 3 pres, 200', 2 gol (campione piccolo).
- `POR1`, `POR2` Portiere, T1 25/26: 2000'/22 GA/8 CS e 1060'/16 GA/2 CS.
- `DC1` Difensore centrale T1, 3000', 2 gol, 6 gialli; 24/25 `Serie C - B` 2400'.
- `DC2` Difesa (generico), T3, 400'.
- `ZERO` Centrocampista, riga 25/26 T2 tutta NULL (in rosa, mai impiegato).
- `NOSTAT` Mediano, nessuna riga in `player_stats`, altezza NULL, nascita NULL, deadline NULL.
- `GENX` posizione `'Libero'` (non mappata) → GEN, 900' in T3.
- `MOVER` Terzino destro: 25/26 T1 1500' (17 pres) + T2 1530' (17 pres).
- `YOUNG` Ala sinistra nato 2007, 24/25 `Primavera 2 - A` 1800' 6 gol, 25/26 T3 1200' 3 gol.
- `standings` 25/26 e 24/25 per T1, T2, T3 (matches 34, punti/GF/GA diversi; in una stagione due squadre con GA uguali).
- `config.yaml` contiene i blocchi: `as_of, window, decay, final_weight, under_years, age_reference_date, roles (gruppo → etichette, generiche), competition_rules (lista ordinata {tier, pattern}), league_tiers, youth_tiers, level, coef_prior, calibration {min_minutes: 450, min_pairs: 30, prior_pairs: 100, youth_cap: 0.85}, rounds {min_rounds: 10}, height {min: 150, max: 215}, percentile {min_group: 30}, metrics (nome → {type, params}), weights {rendimento: {gruppo: {metrica: peso}}, mercato: {...}}, age_curve {default: [[17,55],...], POR_shift: 2}, contract {...}`. Valori da spec §7–§9 e Task 2 (regole competizioni).

- [ ] **Step 1: Creare `.venv` e installare**

Run: `python -m venv .venv; .venv/Scripts/python -m pip install pandas numpy pyyaml pytest`
Expected: installazione completata; `.venv/Scripts/python -c "import pandas, yaml"` senza errori. Scrivere `requirements.txt` e `.gitignore`.

- [ ] **Step 2: Test che falliscono** in `tests/test_sources.py`

```python
def test_load_tables_returns_all_tables(real_db):
    t = load_tables(real_db)
    assert set(t) == {"players", "teams", "team_names", "player_stats", "standings"}
    assert len(t["players"]) == 4343

def test_load_tables_does_not_modify_db(real_db):
    before = sha256(real_db.read_bytes()).hexdigest()
    load_tables(real_db)
    assert sha256(real_db.read_bytes()).hexdigest() == before

def test_load_tables_is_read_only(mini_db):
    # la connessione usata è ro: una scrittura tramite la stessa URI fallisce
    with pytest.raises(sqlite3.OperationalError):
        con = sqlite3.connect(f"file:{mini_db}?mode=ro", uri=True); con.execute("create table x(a)")

def test_config_has_weights_for_every_role_group(cfg):
    for axis in ("rendimento", "mercato"):
        assert set(cfg["weights"][axis]) == set(cfg["roles"]) | {"GEN"}
```

- [ ] **Step 3: Eseguire** `.venv/Scripts/python -m pytest tests/test_sources.py -v` → FAIL (import error).
- [ ] **Step 4: Implementare** `load_config`, `load_tables` (connessione `file:{path}?mode=ro`, `pd.read_sql` per ogni tabella), `config.yaml` completa, `make_db` e le fixture.
- [ ] **Step 5: Eseguire** i test → PASS.
- [ ] **Step 6: Commit** `feat: environment, config and read-only source`

---

### Task 2: Pulizia (stagioni, categorie, ruoli, anagrafica, squadra attuale)

**Files:**
- Create: `scoring/context.py`, `scoring/prepare.py` (parte 1), `tests/test_prepare.py`

**Interfaces:**
- Consumes: `load_tables`, `load_config`.
- Produces:
  - `normalize_season(s: str | None) -> int | None` — `"25/26"→2026`, `"98/99"→1999`, `"2025"→2025`, `None`/`""`→`None`.
  - `classify_competition(name: str | None, rules: list[dict]) -> str` — prima regola che fa match (`re.search`); `None`→`"ALTRO"`.
  - `map_role(position: str | None, roles: dict) -> tuple[str, bool]` — `(gruppo, generico)`; non mappato/None → `("GEN", True)`.
  - `parse_birth_year(dob: str | None) -> int | None`, `age_at(dob: str | None, db_age: int | None, ref: date) -> float | None` (fallback `db_age + 1`).
  - `clean_height(h) -> float` (NaN fuori da [150, 215]).
  - `parse_deadline(s: str | None) -> date | None` (`dd/mm/yyyy`, altrimenti None).
  - `@dataclass Context`: `config: dict, as_of: int, players: DataFrame, stats: DataFrame, standings: DataFrame, player_seasons: DataFrame | None = None, coefficients: dict[str, float] | None = None, tables: dict = field(default_factory=dict)`.
  - `prepare(tables: dict, config: dict, as_of: int) -> Context` — `players` con colonne `player_id, name, position, role_group, generic_role, height, birth_year, age_ref, deadline`; `stats` con `player_id, team_id, season_end, competition, tier, is_league, appearances, goals, assists, goals_conceded, clean_sheets, yellow, double_yellow, red, minutes` (NULL→0; `is_league = tier not in {"COPPA","ALTRO"}`; righe con `season_end > as_of` o `None` scartate e contate in `ctx.tables["log"]`); `standings` con `team_id, season_end, group_id, matches, points, gf, ga, status`; `players` include `squadra_attuale, categoria`.

**Regole competizioni (ordine = priorità, in config):**
1. `COPPA`: `(?i)coppa|cup|copa |copa$|coupe|pokal|\bkup\b|beker|karikas|kupasi|kypello|trophy|ta[cç]a|bikar|cupen|play-?off|play-?out|poule|supercoppa|fase finale|viareggio|youth league|champions league|europa league|qual|libertadores|sudamericana|copinha|reducido|promotion stage|promoci|retrocessione|intermedio`
2. `D` `^Serie D - [A-I]$` · `C` `^Serie C - [A-C]$` · `B` `^Serie B$` · `A` `^Serie A$` · `P1` `^Primavera 1$` · `P2` `^Primavera 2` · `P_OLD` `^Primavera [ABC]$` · `U18` `^Under 18` · `U17` `^Under 17`
3. `U18` (giovanili estere): `(?i)u1[789]|u2[013]|under|junior|youth|proyecci|revela|giovanili`
4. `ESTERO_1`: `^(Premier League|Bundesliga|2\. Bundesliga|LaLiga|LaLiga2|Ligue 1|Ligue 2|Liga Portugal|Liga Portugal 2|Jupiler Pro League|Eredivisie|Keuken Kampioen Divisie|Süper Lig|Super League 1|Super League|Challenge League|Championship|Superliga \(- 23/24\)|Primera Nacional|Série A|Ekstraklasa|SuperSport HNL|Super liga Srbije|efbet Liga|Niké Liga|Veikkausliiga|USLC)$`
5. `ESTERO_2`: `.*` (ogni altro campionato estero).

Così `ALTRO` è solo per nome NULL. Il log conta le righe per categoria.

- [ ] **Step 1: Test che falliscono**

```python
@pytest.mark.parametrize("s,exp", [("25/26",2026),("14/15",2015),("98/99",1999),("2025",2025),(None,None),("",None)])
def test_normalize_season(s, exp): assert normalize_season(s) == exp

@pytest.mark.parametrize("name,tier", [("Serie D - G","D"),("Serie C - B","C"),("Serie B","B"),("Primavera 1","P1"),
  ("Primavera 2 - A","P2"),("Primavera B","P_OLD"),("Under 17 - A","U17"),("Under 17 - Fase Finale","COPPA"),
  ("Coppa Serie D","COPPA"),("Play-off Serie D","COPPA"),("Serie D play-out","COPPA"),("Taça de Portugal","COPPA"),
  ("ÖFB-Cup","COPPA"),("Premier League","ESTERO_1"),("Kadetska liga","U18"),("Camp. Sammarinese","ESTERO_2"),(None,"ALTRO")])
def test_classify_competition(cfg, name, tier): assert classify_competition(name, cfg["competition_rules"]) == tier
```
(nota: `Kadetska liga` → aggiungere `kadet` al pattern giovanili.)

```python
@pytest.mark.parametrize("pos,exp", [("Portiere",("POR",False)),("Difesa",("DC",True)),("Centrocampo",("CEN",True)),
  ("Attacco",("ATT",True)),("Esterno di destra",("EST",False)),("Libero",("GEN",True)),(None,("GEN",True))])
def test_map_role(cfg, pos, exp): assert map_role(pos, cfg["roles"]) == exp

def test_clean_height(): assert np.isnan(clean_height(18)) and clean_height(186) == 186 and np.isnan(clean_height(None))
def test_parse_deadline(): assert parse_deadline("30/06/2027") == date(2027,6,30) and parse_deadline("�") is None and parse_deadline(None) is None
def test_age_at(): assert age_at("10/11/1990", 35, date(2027,1,1)) == pytest.approx(36.14, abs=0.01); assert age_at(None, 20, date(2027,1,1)) == 21

def test_prepare_null_stats_become_zero(mini_db, cfg):
    ctx = prepare(load_tables(mini_db), cfg, 2026)
    z = ctx.stats[ctx.stats.player_id == ZERO_ID]
    assert (z[["goals","assists","minutes","appearances"]] == 0).all().all()

def test_prepare_keeps_every_player(mini_db, cfg):
    ctx = prepare(load_tables(mini_db), cfg, 2026)
    assert set(ctx.players.player_id) == set(load_tables(mini_db)["players"].player_id)

def test_current_team_is_team_with_most_minutes(mini_db, cfg):
    p = prepare(load_tables(mini_db), cfg, 2026).players.set_index("player_id")
    assert p.loc[MOVER_ID, "squadra_attuale"] == "T2"     # 1530' > 1500'
    assert p.loc[MOVER_ID, "categoria"] == "Serie D - A"
    assert p.loc[NOSTAT_ID, "squadra_attuale"] == "sconosciuta"

def test_prepare_drops_future_seasons(mini_db, cfg):
    ctx = prepare(load_tables(mini_db), cfg, 2025)
    assert ctx.stats.season_end.max() <= 2025
```

- [ ] **Step 2: Eseguire** `pytest tests/test_prepare.py -v` → FAIL.
- [ ] **Step 3: Implementare** le funzioni e `prepare` (nome squadra da `teams.name`; parità minuti → più presenze → `id` riga più alto; senza righe 25/26 → ultima stagione nota; nessuna riga → `"sconosciuta"`).
- [ ] **Step 4: Eseguire** → PASS; poi `pytest tests/test_prepare.py -v -k real` con un test aggiuntivo `test_prepare_real_db_tiers_logged(real_db, cfg)` che verifica `ctx.tables["log"]["tier_counts"]["ALTRO"] == 0` oppure uguale al numero di righe con competizione NULL.
- [ ] **Step 5: Commit** `feat: data preparation`

---

### Task 3: Stagioni per giocatore (quota minuti, finestra, decadimento)

**Files:**
- Modify: `scoring/prepare.py` (parte 2)
- Test: `tests/test_player_seasons.py`

**Interfaces:**
- Consumes: `Context` da Task 2.
- Produces: `build_player_seasons(ctx: Context) -> pd.DataFrame`, chiamata in fondo a `prepare` e salvata in `ctx.player_seasons`. Una riga per `(player_id, season_end, tier)` con solo righe `is_league` nella finestra `[as_of-3, as_of]`. Colonne: `minutes, appearances, goals, assists, cards_w (giallo 1, doppio giallo 2, rosso 3), goals_conceded, clean_sheets, rounds, share, level, decay`.
  - `rounds`: per `D` = massimo di `standings.matches` tra le squadre di D del giocatore in quella stagione; per le altre categorie = presenze massime osservate in quella competizione-stagione su tutto il DB, con minimo `rounds.min_rounds` (10). Più competizioni della stessa categoria nella stessa stagione: minuti sommati, `rounds` = massimo.
  - `share = min(minutes / (rounds · 90), 1)`.
  - `level = config.level[tier]`, `decay = config.decay ** (as_of - season_end)`.

- [ ] **Step 1: Test che falliscono**

```python
def test_mover_share_not_penalised(mini_db, cfg):
    ps = prepare(load_tables(mini_db), cfg, 2026).player_seasons
    r = ps[(ps.player_id == MOVER_ID) & (ps.season_end == 2026)].iloc[0]
    assert r.rounds == 34 and r.share == pytest.approx(3030 / (34*90))

def test_share_capped_and_window(mini_db, cfg):
    ps = prepare(load_tables(mini_db), cfg, 2026).player_seasons
    assert ps.share.between(0, 1).all()
    assert ps.season_end.between(2023, 2026).all()
    assert not ps.tier.isin(["COPPA", "ALTRO"]).any()

def test_decay_and_level(mini_db, cfg):
    ps = prepare(load_tables(mini_db), cfg, 2026).player_seasons
    r = ps[(ps.player_id == DC1_ID) & (ps.season_end == 2025)].iloc[0]
    assert r.tier == "C" and r.level == cfg["level"]["C"] and r.decay == pytest.approx(0.55)

def test_zero_minute_player_has_share_zero(mini_db, cfg):
    ps = prepare(load_tables(mini_db), cfg, 2026).player_seasons
    assert ps[ps.player_id == ZERO_ID].share.eq(0).all()
```

- [ ] **Step 2: Eseguire** → FAIL. **Step 3: Implementare.** **Step 4: Eseguire** → PASS.
- [ ] **Step 5: Commit** `feat: per-player season table`

---

### Task 4: Strumenti di normalizzazione

**Files:**
- Create: `scoring/normalize.py`, `tests/test_normalize.py`

**Interfaces:**
- Produces:
  - `shrink_rate(events: Series, minutes: Series, prior_rate: Series | float, k: float) -> Series` = `(events + k·prior)/(minutes/90 + k)`.
  - `shrink_toward(value: Series, n: Series, target: Series | float, k: float) -> Series` = `(value·n + target·k)/(n + k)`; con `n=0` → `target`.
  - `percentile_in_group(values: Series, groups: Series, min_group: int = 30, higher_is_better: bool = True) -> Series` — `100·(rango_medio − 0.5)/n` nel gruppo; gruppi con meno di `min_group` elementi usano la popolazione intera; NaN in ingresso → 50; risultato in [0, 100].
  - `piecewise(x: Series, points: list[list[float]]) -> Series` — interpolazione lineare (`np.interp`), costante oltre gli estremi.
  - `role_prior(rate_events: Series, minutes: Series, groups: Series) -> Series` — tasso medio pesato per minuti per gruppo (Σeventi/Σminuti·90), mappato sulle righe; gruppo senza minuti → media globale.

- [ ] **Step 1: Test che falliscono**

```python
def test_shrink_rate_zero_minutes_returns_prior(): assert shrink_rate(pd.Series([0]), pd.Series([0]), 0.3, 6).iloc[0] == pytest.approx(0.3)
def test_shrink_rate_monotone_in_events():
    r = shrink_rate(pd.Series([0,1,2,5]), pd.Series([900]*4), 0.2, 6); assert r.is_monotonic_increasing
def test_shrink_rate_large_sample_close_to_raw():
    assert shrink_rate(pd.Series([30]), pd.Series([27000]), 0.1, 6).iloc[0] == pytest.approx(30/300, rel=0.03)
def test_percentile_range_and_ties():
    p = percentile_in_group(pd.Series([1,1,1,1]*10), pd.Series(["A"]*40)); assert (p == 50).all()
def test_percentile_order_and_inverse():
    v = pd.Series(range(40)); g = pd.Series(["A"]*40)
    assert percentile_in_group(v, g).is_monotonic_increasing
    assert percentile_in_group(v, g, higher_is_better=False).is_monotonic_decreasing
def test_percentile_small_group_uses_population():
    v = pd.Series(list(range(39)) + [100]); g = pd.Series(["A"]*39 + ["B"])
    assert percentile_in_group(v, g).iloc[-1] > 95     # non 50
def test_percentile_nan_is_neutral():
    p = percentile_in_group(pd.Series([np.nan] + list(range(39))), pd.Series(["A"]*40)); assert p.iloc[0] == 50
def test_piecewise(): assert list(piecewise(pd.Series([10,17,18,24,40]), [[17,55],[19,75],[24,100]])) == [55,55,65,100,100]
```

- [ ] **Step 2: Eseguire** → FAIL. **Step 3: Implementare.** **Step 4: Eseguire** → PASS.
- [ ] **Step 5: Commit** `feat: normalisation utilities`

---

### Task 5: Calibrazione dei coefficienti di categoria

**Files:**
- Create: `scoring/calibration.py`, `tests/test_calibration.py`

**Interfaces:**
- Consumes: `Context.stats` (tutte le stagioni ≤ `as_of`, non solo la finestra), `config.calibration`, `config.coef_prior`, `config.youth_tiers`.
- Produces: `estimate_coefficients(ctx: Context) -> pd.DataFrame` con colonne `tier, pairs, raw_estimate, prior, used`; la pipeline imposta `ctx.coefficients = dict(tier → used)` con `D = 1.0`.
  - Coppie: stesso giocatore, `≥ min_minutes` (450) in `tier` X (campionato) nella stagione t e `≥ 450` in `D` nella stagione t+1, entrambe ≤ `as_of`.
  - `raw = (ΣGA_D/Σmin_D) / (ΣGA_X/Σmin_X)` con GA = gol + assist; se il denominatore è 0 → `raw = NaN`.
  - `pairs < min_pairs` (30) o `raw` NaN → `used = prior`; altrimenti `used = (n·raw + 100·prior)/(n + 100)`.
  - Per `youth_tiers` (`P1, P2, P_OLD, U18, U17`): `used = min(used, youth_cap)` (0.85).
  - Le categorie senza coppie compaiono con `pairs = 0`.

- [ ] **Step 1: Test che falliscono**

```python
def test_youth_cap_applies(cfg):      # contesto sintetico: P2 → D con produzione che raddoppia
    df = estimate_coefficients(ctx_with_pairs("P2", n=200, rate_x=0.2, rate_d=0.4, cfg=cfg))
    r = df.set_index("tier").loc["P2"]; assert r.raw_estimate == pytest.approx(2.0) and r.used == 0.85

def test_few_pairs_use_prior(cfg):
    r = estimate_coefficients(ctx_with_pairs("B", n=2, rate_x=0.1, rate_d=0.3, cfg=cfg)).set_index("tier").loc["B"]
    assert r.used == cfg["coef_prior"]["B"]

def test_blend_formula(cfg):
    r = estimate_coefficients(ctx_with_pairs("C", n=100, rate_x=0.2, rate_d=0.3, cfg=cfg)).set_index("tier").loc["C"]
    assert r.used == pytest.approx((100*1.5 + 100*cfg["coef_prior"]["C"]) / 200)

def test_real_db_coefficients_sane(real_db, cfg):
    ctx = prepare(load_tables(real_db), cfg, 2026); df = estimate_coefficients(ctx).set_index("tier")
    assert df.loc["C","pairs"] >= 600 and (df.used > 0).all()
    assert (df.loc[cfg["youth_tiers"], "used"] <= 0.85).all()
```
`ctx_with_pairs(tier, n, rate_x, rate_d, cfg)` è un helper in `tests/conftest.py` che costruisce un `Context` sintetico con `n` giocatori, 900' in `tier` nella stagione 2025 e 900' in D nella 2026.

- [ ] **Step 2: Eseguire** → FAIL. **Step 3: Implementare.** **Step 4: Eseguire** → PASS.
- [ ] **Step 5: Commit** `feat: league coefficient calibration with youth cap`

---

### Task 6: Interfaccia delle metriche, registro, metriche a tasso, test di proprietà comuni

**Files:**
- Create: `scoring/metrics/__init__.py`, `scoring/metrics/base.py`, `scoring/metrics/rates.py`, `tests/test_metrics_common.py`, `tests/test_metrics_rates.py`

**Interfaces:**
- Consumes: `Context` con `player_seasons` e `coefficients`; `normalize.*`.
- Produces:
  - `REGISTRY: dict[str, type[Metric]]`; decoratore `register(type_key: str)`.
  - `class Metric`: `__init__(self, name: str, params: dict, config: dict)`; attributi `higher_is_better: bool = True`, `requires: tuple[str, ...] = ()` (nomi di attributi del Context o di `ctx.tables`); `raw(self, ctx) -> pd.Series` (indicizzata per `player_id`, tutti i giocatori, può avere NaN = neutro); `score(self, ctx, raw) -> pd.Series` (default `percentile_in_group(raw, role_group, min_group, higher_is_better)`); `compute(self, ctx) -> pd.DataFrame[player_id, raw, score]` (reindicizza su `ctx.players.player_id`, verifica `requires`).
  - `build_metrics(config: dict) -> dict[str, Metric]` — una istanza per ogni voce di `config.metrics`; `type` non registrato → `KeyError` con il nome della metrica; metrica citata in `weights` ma assente da `metrics` → `ValueError` con il nome.
  - `@register("rate") RateMetric` — `params: {event: "goals"|"assists", k: 6}`. Eventi equivalenti = Σ `event · coef[tier] · decay`; minuti = Σ `minutes · decay`; prior = `role_prior` sulla popolazione D della stagione `as_of`; raw = `shrink_rate`.
  - `@register("discipline") DisciplineMetric` — come sopra su `cards_w`, senza `coef`, `higher_is_better = False`.
  - Config: `gol_90 {type: rate, params: {event: goals, k: 6}}`, `assist_90 {type: rate, params: {event: assists, k: 6}}`, `disciplina {type: discipline, params: {k: 6}}`.

**Test di proprietà comuni** (`tests/test_metrics_common.py`), parametrizzati su **tutte** le metriche di `cfg["metrics"]`; si estendono da soli man mano che i task successivi registrano metriche:

```python
@pytest.fixture(scope="module")
def ctx_mini(mini_db, cfg): return pipeline.build_context(mini_db, cfg, 2026)   # prepare + coefficienti

@pytest.mark.parametrize("name", METRIC_NAMES)   # = list(load_config()["metrics"])
def test_metric_range_no_nan_all_players(ctx_mini, cfg, name):
    m = build_metrics(cfg)[name]; out = m.compute(ctx_mini)
    assert set(out.player_id) == set(ctx_mini.players.player_id)
    assert out.score.between(0, 100).all() and out.score.notna().all()

@pytest.mark.parametrize("name", METRIC_NAMES)
def test_metric_on_real_db(real_ctx, cfg, name):            # real_ctx: fixture di sessione sul DB vero
    out = build_metrics(cfg)[name].compute(real_ctx)
    assert len(out) == 4343 and out.score.between(0, 100).all() and out.score.notna().all()

def test_unknown_metric_type_is_explicit_error(cfg):
    bad = deepcopy(cfg); bad["metrics"]["boh"] = {"type": "inesistente", "params": {}}
    with pytest.raises(KeyError, match="boh"): build_metrics(bad)

def test_weighted_metric_missing_from_metrics_is_error(cfg):
    bad = deepcopy(cfg); bad["weights"]["rendimento"]["ATT"]["fantasma"] = 0.1
    with pytest.raises(ValueError, match="fantasma"): build_metrics(bad)
```
`pipeline.build_context(db_path, config, as_of) -> Context` va creata qui in `scoring/pipeline.py` (load → prepare → `estimate_coefficients` → `ctx.coefficients`); Task 11 aggiunge `run`. Finché una metrica non è registrata, escluderla da `METRIC_NAMES` filtrando per `type in REGISTRY`; dal Task 11 il filtro va tolto.

- [ ] **Step 1: Test specifici** in `tests/test_metrics_rates.py`:

```python
def test_goals_monotone(mini_tables, cfg):       # mini_tables: copia modificabile delle tabelle di mini_db
    s1 = score_of("gol_90", mini_tables, cfg, ATT1_ID)
    s2 = score_of("gol_90", add_goals(mini_tables, ATT1_ID, 2026, +5), cfg, ATT1_ID)
    assert s2 >= s1
def test_small_sample_shrunk(ctx_mini, cfg):
    raw = build_metrics(cfg)["gol_90"].compute(ctx_mini).set_index("player_id").raw
    assert raw[ATT2_ID] < 2 / (200/90)               # 0.9 grezzo, shrinkato verso il prior
def test_zero_minutes_is_role_prior(ctx_mini, cfg):
    out = build_metrics(cfg)["gol_90"].compute(ctx_mini).set_index("player_id")
    assert out.raw[NOSTAT_ID] == pytest.approx(prior_for(ctx_mini, "CEN", "goals"))
def test_discipline_more_cards_lower_score(mini_tables, cfg):
    assert score_of("disciplina", add_cards(mini_tables, DC1_ID, 2026, +5), cfg, DC1_ID) <= score_of("disciplina", mini_tables, cfg, DC1_ID)
```
Helper in `conftest.py`: `score_of(metric, tables, cfg, pid) -> float` (prepare+calibra+compute dalle tabelle in memoria: `pipeline.build_context_from_tables`), `add_goals/add_cards/add_minutes(tables, pid, season_end, delta) -> dict` (copia profonda, modifica la riga di campionato D).

- [ ] **Step 2: Eseguire** `pytest tests/test_metrics_common.py tests/test_metrics_rates.py -v` → FAIL.
- [ ] **Step 3: Implementare** base, registro, `RateMetric`, `DisciplineMetric`, `pipeline.build_context` e `build_context_from_tables(tables, config, as_of)`.
- [ ] **Step 4: Eseguire** → PASS.
- [ ] **Step 5: Commit** `feat: metric interface, registry and rate metrics`

---

### Task 7: Metriche di impiego (titolarità, minuti per presenza, livello di carriera)

**Files:**
- Create: `scoring/metrics/playing_time.py`, `tests/test_metrics_playing_time.py`
- Modify: `scoring/config.yaml` (voci `titolarita`, `minuti_per_presenza`, `livello_carriera`)

**Interfaces:**
- Consumes: `ctx.player_seasons`, `Metric`, `register`, `normalize`.
- Produces:
  - `@register("starter_share") StarterShareMetric` — per stagione: `Σ_tier share·level`, con la somma delle `share` troncata a 1 (scalare proporzionalmente le quote se superano 1); raw = media pesata per `decay` sulle stagioni presenti; nessuna stagione → 0.
  - `@register("minutes_per_app") MinutesPerAppMetric` — `params: {k: 5}`; `Σmin·decay / Σpres·decay` con `shrink_toward(valore, n=Σpres·decay, target=media del ruolo, k=5)`; 0 presenze → media del ruolo.
  - `@register("career_level") CareerLevelMetric` — raw = `Σ decay · share · level` (somma, non media); nessuna stagione → 0.

- [ ] **Step 1: Test che falliscono**

```python
def test_titolarita_more_minutes_not_lower(mini_tables, cfg):
    assert score_of("titolarita", add_minutes(mini_tables, DC2_ID, 2026, +900), cfg, DC2_ID) >= score_of("titolarita", mini_tables, cfg, DC2_ID)
def test_titolarita_zero_minutes_is_zero_raw(ctx_mini, cfg):
    out = build_metrics(cfg)["titolarita"].compute(ctx_mini).set_index("player_id")
    assert out.raw[ZERO_ID] == 0 and out.raw[NOSTAT_ID] == 0
def test_titolarita_mover_equals_full_season(ctx_mini, cfg):
    out = build_metrics(cfg)["titolarita"].compute(ctx_mini).set_index("player_id")
    assert out.raw[MOVER_ID] == pytest.approx(3030/3060, abs=0.01)
def test_career_level_c_beats_d(ctx_mini, cfg):   # DC1 ha C nel 24/25: livello > stesso minutaggio solo in D
    raw = build_metrics(cfg)["livello_carriera"].compute(ctx_mini).set_index("player_id").raw
    assert raw[DC1_ID] > raw[MOVER_ID]
def test_primavera_counts_less_than_d(cfg):
    assert cfg["level"]["P1"] < cfg["level"]["D"] and cfg["level"]["P2"] < cfg["level"]["P1"]
def test_minutes_per_app_zero_apps_neutral(ctx_mini, cfg):
    out = build_metrics(cfg)["minuti_per_presenza"].compute(ctx_mini).set_index("player_id")
    assert 0 < out.raw[ZERO_ID] < 90
```

- [ ] **Step 2: Eseguire** → FAIL. **Step 3: Implementare** + voci config. **Step 4: Eseguire** questi test e `tests/test_metrics_common.py` → PASS.
- [ ] **Step 5: Commit** `feat: playing-time metrics`

---

### Task 8: Metrica di contesto squadra (difesa, attacco, punti)

**Files:**
- Create: `scoring/metrics/team.py`, `tests/test_metrics_team.py`
- Modify: `scoring/config.yaml` (voci `difesa_squadra {type: team_context, params: {stat: ga}}`, `attacco_squadra {… stat: gf}`, `punti_squadra {… stat: points}`)

**Interfaces:**
- Consumes: `ctx.stats` (righe `tier == "D"`, `team_id` non nullo, finestra), `ctx.standings`.
- Produces: `@register("team_context") TeamContextMetric`, `params: {stat: "ga"|"gf"|"points"}`.
  - Per squadra-stagione: `x = stat / matches`; `z = (x − media_girone) / std_girone` (std della popolazione, `ddof=0`); per `ga` il segno è invertito (`z = (media − x)/std`); `std == 0` → `z = 0`.
  - Per giocatore-squadra-stagione: `contributo = z · min(minutes / (matches·90), 1)`.
  - raw = Σ(`contributo · decay`) / Σ(`decay`) sulle stagioni di D presenti; nessuna stagione di D → 0.

- [ ] **Step 1: Test che falliscono**

```python
def test_better_defence_higher_score(mini_tables, cfg):
    worse = set_team_ga(mini_tables, "T1", 2026, delta=+20)
    assert score_of("difesa_squadra", worse, cfg, DC1_ID) <= score_of("difesa_squadra", mini_tables, cfg, DC1_ID)
def test_involvement_scales_credit(mini_tables, cfg):     # stessa GA per T1 e T3, T2 molto peggio → z(T1) == z(T3) > 0
    t = set_team_ga(set_team_ga(mini_tables, "T1", 2026, to=30), "T3", 2026, to=30); t = set_team_ga(t, "T2", 2026, to=60)
    raw = build_metrics(cfg)["difesa_squadra"].compute(build_context_from_tables(t, cfg, 2026)).set_index("player_id").raw
    assert raw[DC1_ID] > raw[DC2_ID] > 0                   # 3000' contro 400'
def test_no_serie_d_is_neutral(ctx_mini, cfg):
    assert build_metrics(cfg)["difesa_squadra"].compute(ctx_mini).set_index("player_id").raw[NOSTAT_ID] == 0
def test_equal_ga_in_group_no_nan(mini_tables, cfg):
    t = set_all_ga_equal(mini_tables, 2025)
    out = build_metrics(cfg)["difesa_squadra"].compute(build_context_from_tables(t, cfg, 2026))
    assert out.score.notna().all()
```

- [ ] **Step 2: Eseguire** → FAIL. **Step 3: Implementare.** **Step 4: Eseguire** con i test comuni → PASS.
- [ ] **Step 5: Commit** `feat: team-context metric`

---

### Task 9: Metriche del portiere

**Files:**
- Create: `scoring/metrics/goalkeeper.py`, `tests/test_metrics_goalkeeper.py`
- Modify: `scoring/config.yaml`

**Interfaces:**
- Consumes: `ctx.stats` righe D della finestra, `ctx.standings`, `ctx.players.role_group`.
- Produces (tutte calcolate per chiunque abbia minuti, ma pesate solo per POR; i non portieri ricevono raw neutro = NaN → 50):
  - `@register("gk_goals_against") GkGoalsAgainstMetric` `params: {k: 6}`, `higher_is_better = False`: per stagione `GA_portiere/90 − GA_medi_girone_per_partita`, poi `shrink_toward(media pesata per decay, n = Σ(min·decay)/90, target = 0, k)`.
  - `@register("gk_clean_sheets") GkCleanSheetMetric` `params: {k: 6}`: `ΣCS·decay / Σpres·decay`, `shrink_toward` verso la media dei portieri.
  - `@register("gk_on_off") GkOnOffMetric` `params: {k: 6}`: per squadra-stagione `off = (GA_squadra − GA_portiere) / ((matches·90 − min_portiere)/90)`, `on = GA_portiere/(min_portiere/90)`, `diff = off − on`, `n = min(min_portiere, matches·90 − min_portiere)/90`, valore `diff · n/(n+k)`; nessun confronto (minuti altrui ≤ 0 o portiere a 0') → 0; più stagioni → media pesata per `decay`.

- [ ] **Step 1: Test che falliscono**

```python
def test_on_off_better_keeper_positive(ctx_mini, cfg):     # POR1 22 GA in 2000', POR2 16 GA in 1060'
    raw = build_metrics(cfg)["por_con_senza"].compute(ctx_mini).set_index("player_id").raw
    assert raw[POR1_ID] > 0 > raw[POR2_ID]
def test_fewer_goals_against_not_lower(mini_tables, cfg):
    assert score_of("por_gol_subiti", add_goals_conceded(mini_tables, POR1_ID, 2026, -5), cfg, POR1_ID) >= score_of("por_gol_subiti", mini_tables, cfg, POR1_ID)
def test_more_clean_sheets_not_lower(mini_tables, cfg):
    assert score_of("por_clean_sheet", add_clean_sheets(mini_tables, POR1_ID, 2026, +3), cfg, POR1_ID) >= score_of("por_clean_sheet", mini_tables, cfg, POR1_ID)
def test_gk_metrics_neutral_for_outfield(ctx_mini, cfg):
    assert build_metrics(cfg)["por_con_senza"].compute(ctx_mini).set_index("player_id").score[ATT1_ID] == 50
```

- [ ] **Step 2: Eseguire** → FAIL. **Step 3: Implementare.** **Step 4: Eseguire** con i test comuni → PASS.
- [ ] **Step 5: Commit** `feat: goalkeeper metrics`

---

### Task 10: Metriche di mercato

**Files:**
- Create: `scoring/metrics/market.py`, `tests/test_metrics_market.py`
- Modify: `scoring/config.yaml` (`eta, fascia_under, traiettoria, affidabilita, contratto, altezza`; `age_curve`, `contract`)

**Interfaces:**
- Consumes: `ctx.players` (`age_ref, birth_year, deadline, height, role_group`), `ctx.player_seasons`.
- Produces (le prime tre e `contratto` sovrascrivono `score` con funzioni esplicite, non percentili):
  - `@register("age_curve") AgeMetric`: `piecewise(age_ref, age_curve.default)`; per POR la curva è spostata di `POR_shift` (+2) anni; età mancante → 50.
  - `@register("under_quota") UnderQuotaMetric`: 100 se `birth_year in under_years` altrimenti 0 (anche se mancante).
  - `@register("contract") ContractMetric`: `params` da `config.contract`: `deadline ≤ 2026-06-30 → 100`, `None → 70`, anno 2027 → 40, anno ≥ 2028 → 20.
  - `@register("trajectory") TrajectoryMetric` `params: {k: 2}`: sulle ultime 3 stagioni (`season_end ≥ as_of-2`) presenti, valore stagionale come in `StarterShareMetric`; pendenza della regressione lineare pesata (`np.polyfit(x, y, 1, w=decay)`) se ci sono ≥ 2 stagioni; poi `shrink_toward(pendenza, n = numero di stagioni − 1, target = 0, k = 2)`; < 2 stagioni → 0. Percentile.
  - `@register("reliability") ReliabilityMetric` `params: {k: 2, target_share: 0.6}`: media su stagioni presenti (finestra) di `min(share_totale_stagione / 0.6, 1)`, `shrink_toward(media, n = stagioni, target = media del ruolo, k = 2)`; nessuna stagione → media del ruolo. Percentile.
  - `@register("height") HeightMetric`: percentile di `height` nel ruolo tra chi ce l'ha; mancante → 50.

- [ ] **Step 1: Test che falliscono**

```python
def test_under_years(ctx_mini, cfg):
    s = build_metrics(cfg)["fascia_under"].compute(ctx_mini).set_index("player_id").score
    assert s[YOUNG_ID] == 100 and s[ATT1_ID] == 0 and s[NOSTAT_ID] == 0
def test_age_curve_values(cfg):
    ctx = synthetic_players_ctx(cfg, rows=[("ATT", 24.0), ("ATT", 35.0), ("ATT", np.nan), ("POR", 26.0), ("POR", 37.0)])
    s = build_metrics(cfg)["eta"].compute(ctx).score.tolist()
    assert s == [100, 40, 50, 100, 40]                      # portiere spostato di +2 anni
@pytest.mark.parametrize("deadline,exp", [(date(2026,6,30),100),(None,70),(date(2027,7,30),40),(date(2028,6,30),20)])
def test_contract(deadline, exp, cfg): assert contract_score(deadline, cfg["contract"]) == exp
def test_trajectory_more_recent_minutes_not_lower(mini_tables, cfg):
    raw = lambda t: build_metrics(cfg)["traiettoria"].compute(build_context_from_tables(t, cfg, 2026)).set_index("player_id").raw[DC1_ID]
    assert raw(bump(mini_tables, DC1_ID, 2026, "total_minutes", -1500)) <= raw(mini_tables)
def test_trajectory_single_season_neutral(ctx_mini, cfg):
    assert build_metrics(cfg)["traiettoria"].compute(ctx_mini).set_index("player_id").raw[ATT1_ID] == 0
def test_height_missing_neutral(ctx_mini, cfg):
    assert build_metrics(cfg)["altezza"].compute(ctx_mini).set_index("player_id").score[NOSTAT_ID] == 50
```
(`contract_score(deadline: date | None, params: dict) -> float` è una funzione di modulo usata da `ContractMetric`.)

- [ ] **Step 2: Eseguire** → FAIL. **Step 3: Implementare.** **Step 4: Eseguire** con i test comuni → PASS.
- [ ] **Step 5: Commit** `feat: market metrics`

---

### Task 11: Aggregazione e pipeline

**Files:**
- Create: `scoring/model.py`, `tests/test_model.py`
- Modify: `scoring/pipeline.py`, `tests/test_metrics_common.py` (rimuovere il filtro su `REGISTRY`)

**Interfaces:**
- Consumes: `build_metrics`, `build_context`.
- Produces:
  - `aggregate(players: DataFrame, metric_scores: dict[str, Series], weights: dict, final_weight: float) -> DataFrame` con colonne `player_id, rendimento, mercato, punteggio_finale, percentile_ruolo` e una colonna per metrica (NaN dove la metrica non ha peso per il ruolo). Pesi normalizzati a somma 1 per ruolo e asse. Ruolo senza pesi → `ValueError` con il nome del ruolo.
  - `confidence(ctx) -> Series` = `min(Σ minutes·decay / (34·90), 1)`.
  - `@dataclass Result: scores: DataFrame, metric_long: DataFrame, coefficients: DataFrame, ctx: Context`.
  - `run(db_path: str | Path, config: dict, as_of: int | None = None) -> Result` — `scores` ha le colonne CSV di spec §11 nell'ordine: `player_id, nome, ruolo, gruppo_ruolo, ruolo_generico, squadra_attuale, categoria, eta_2026_27, punteggio_finale, percentile_ruolo, rendimento, mercato, confidenza, <metriche…>`; `metric_long` = `player_id, metric, raw, score`.

- [ ] **Step 1: Test che falliscono**

```python
def test_final_range_and_all_players(mini_db, cfg):
    s = run(mini_db, cfg).scores
    assert len(s) == n_players(mini_db)
    for c in ("rendimento", "mercato", "punteggio_finale", "percentile_ruolo"):
        assert s[c].between(0, 100).all() and s[c].notna().all()
def test_final_is_weighted_combination(mini_db, cfg):
    s = run(mini_db, cfg).scores
    assert np.allclose(s.punteggio_finale, 0.65*s.rendimento + 0.35*s.mercato)
def test_unmapped_role_scored_as_gen(mini_db, cfg):
    s = run(mini_db, cfg).scores.set_index("player_id")
    assert s.loc[GENX_ID, "gruppo_ruolo"] == "GEN" and s.loc[GENX_ID, "ruolo_generico"] == 1
@pytest.mark.parametrize("pid,field,delta", [(ATT1_ID,"gol",5), (MOVER_ID,"assist",3), (DC2_ID,"total_minutes",900), (POR1_ID,"clean_sheet",3), (DC1_ID,"yellow_cards",-3)])
def test_final_monotone(mini_tables, cfg, pid, field, delta):
    assert final_of(bump(mini_tables, pid, 2026, field, delta), cfg, pid) >= final_of(mini_tables, cfg, pid)
def test_role_without_weights_is_error(mini_db, cfg):
    bad = deepcopy(cfg); del bad["weights"]["mercato"]["TRQ"]
    with pytest.raises(ValueError, match="TRQ"): run(mini_db, bad)
def test_unused_metric_is_blank_not_zero(mini_db, cfg):
    s = run(mini_db, cfg).scores.set_index("player_id")
    assert np.isnan(s.loc[ATT1_ID, "por_con_senza"]) and np.isnan(s.loc[POR1_ID, "gol_90"])
def test_real_db_run(real_db, cfg):
    s = run(real_db, cfg).scores
    assert len(s) == 4343 and s.player_id.is_unique and s.punteggio_finale.between(0, 100).all()
```
`final_of(tables, cfg, pid) -> float` e `bump(tables, pid, season_end, field, delta) -> dict` (copia profonda, modifica il campo della riga di campionato D; sostituisce `add_goals/add_cards/...` del Task 6, che diventano alias) vivono in `conftest.py`. Nota: aggiungere gol sposta di poco anche il prior di ruolo, ma non può abbassare il rango del giocatore; se un test di monotonicità fallisce, indagare (systematic-debugging) prima di cambiare l'algoritmo.

- [ ] **Step 2: Eseguire** → FAIL. **Step 3: Implementare.** **Step 4: Eseguire** tutta la suite `pytest -v` → PASS.
- [ ] **Step 5: Commit** `feat: aggregation and pipeline`

---

### Task 12: Output (scores.db, CSV) e CLI `run`

**Files:**
- Create: `scoring/output.py`, `scoring/cli.py`, `scoring/__main__.py`, `tests/test_output.py`

**Interfaces:**
- Consumes: `Result`.
- Produces:
  - `write_outputs(result: Result, out_dir: Path, config: dict, validation: DataFrame | None = None) -> dict[str, Path]` — crea `out_dir`; `scores.db` con tabelle `runs(run_id TEXT, created_at TEXT, config_sha256 TEXT, as_of INT)`, `player_scores` (colonne CSV + `run_id`), `metric_scores` (+`run_id`), `league_coefficients` (+`run_id`), `validation` (+`run_id`, se presente). Ogni run **aggiunge** righe con un nuovo `run_id` (uuid4). CSV `punteggi.csv` sovrascritto: `encoding="utf-8-sig"`, `sep=";"`, `float_format="%.2f"`, celle vuote per NaN.
  - `cli.main(argv: list[str] | None = None) -> int` con sottocomandi `run --db seried.db --out output [--config ...] [--as-of 2026]`, `validate`, `report` (questi ultimi due collegati nei Task 13–14).

- [ ] **Step 1: Test che falliscono**

```python
def test_csv_format(tmp_path, mini_db, cfg):
    paths = write_outputs(run(mini_db, cfg), tmp_path, cfg)
    raw = paths["csv"].read_bytes(); assert raw.startswith(b"\xef\xbb\xbf")
    df = pd.read_csv(paths["csv"], sep=";", encoding="utf-8-sig")
    assert list(df.columns[:13]) == ["player_id","nome","ruolo","gruppo_ruolo","ruolo_generico","squadra_attuale","categoria","eta_2026_27","punteggio_finale","percentile_ruolo","rendimento","mercato","confidenza"]
    assert df.player_id.dtype.kind == "i"
def test_scores_db_tables_and_append(tmp_path, mini_db, cfg):
    r = run(mini_db, cfg); write_outputs(r, tmp_path, cfg); write_outputs(r, tmp_path, cfg)
    con = sqlite3.connect(tmp_path / "scores.db")
    assert con.execute("select count(distinct run_id) from player_scores").fetchone()[0] == 2
    assert {"runs","player_scores","metric_scores","league_coefficients"} <= {n for (n,) in con.execute("select name from sqlite_master")}
def test_cli_run_does_not_touch_source(tmp_path, real_db):
    before = sha256(real_db.read_bytes()).hexdigest()
    assert cli.main(["run", "--db", str(real_db), "--out", str(tmp_path)]) == 0
    assert sha256(real_db.read_bytes()).hexdigest() == before and (tmp_path / "punteggi.csv").exists()
```

- [ ] **Step 2: Eseguire** → FAIL. **Step 3: Implementare.** **Step 4: Eseguire** → PASS.
- [ ] **Step 5: Commit** `feat: outputs and CLI`

---

### Task 13: Verifica empirica (approccio C)

**Files:**
- Create: `scoring/validation.py`, `tests/test_validation.py`
- Modify: `scoring/cli.py` (sottocomando `validate`), `scoring/output.py` (nessuna modifica se `validation` già supportata)

**Interfaces:**
- Consumes: `run`, `build_context`.
- Produces: `run_validation(db_path: Path, config: dict, as_of_features: int = 2025, target_season: int = 2026) -> pd.DataFrame` con colonne `scope ("metric"|"aggregate"|"regression"), name, role_group ("ALL" o gruppo), n, spearman, coef_std, weight_config`.
  - Feature: `run(db, config, as_of=2025)` (nessun dato 25/26: garantito da `prepare`).
  - Target: quota minuti in campionato di D nel 2026 = Σ minuti D 25/26 / (34·90), troncata a 1, dalle tabelle complete.
  - Popolazione: giocatori con almeno una riga in `player_seasons` al 2025.
  - Spearman con `Series.corr(method="spearman")` per metrica × (ALL + ogni gruppo con n ≥ 30), più `rendimento`, `mercato`, `punteggio_finale`.
  - Regressione: per gruppo, minimi quadrati (`np.linalg.lstsq`) del target standardizzato sugli score standardizzati delle metriche con peso nel gruppo; `coef_std` = coefficiente, `weight_config` = peso attuale in config.
  - `cli validate --db … --out …` scrive la tabella in `scores.db` (`validation`) e `output/validazione.csv`.

- [ ] **Step 1: Test che falliscono**

```python
def test_validation_uses_no_future_data(mini_db, cfg, monkeypatch):
    seen = []; orig = prepare_mod.prepare
    monkeypatch.setattr(prepare_mod, "prepare", lambda t, c, a: seen.append(a) or orig(t, c, a))
    run_validation(mini_db, cfg); assert 2025 in seen
def test_validation_shape(real_db, cfg):
    v = run_validation(real_db, cfg)
    assert {"metric","aggregate","regression"} <= set(v.scope)
    assert v.spearman.dropna().between(-1, 1).all()
    assert (v[(v.scope=="metric") & (v.role_group=="ALL")].n > 2000).all()
```

- [ ] **Step 2: Eseguire** → FAIL. **Step 3: Implementare.** **Step 4: Eseguire** → PASS.
- [ ] **Step 5: Commit** `feat: empirical validation`

---

### Task 14: Report di sanità, esecuzione reale, MODEL.md

**Files:**
- Create: `scoring/report.py`, `tests/test_report.py`, `MODEL.md`
- Modify: `scoring/cli.py` (sottocomando `report`)

**Interfaces:**
- Consumes: `output/punteggi.csv` o `Result.scores`.
- Produces: `sanity_report(scores: DataFrame, top_n: int = 20) -> str` — per ogni `gruppo_ruolo`: tabella top N (`nome, squadra_attuale, eta_2026_27, punteggio_finale, rendimento, mercato, confidenza`), quantili (min, p10, p25, p50, p75, p90, max) di `punteggio_finale`, istogramma testuale a 10 bin di 10 punti. `cli report --csv output/punteggi.csv` lo stampa e lo salva in `output/report_sanita.txt`.

- [ ] **Step 1: Test che fallisce**

```python
def test_report_has_every_role(mini_db, cfg):
    txt = sanity_report(run(mini_db, cfg).scores, top_n=3)
    for g in run(mini_db, cfg).scores.gruppo_ruolo.unique(): assert f"== {g} ==" in txt
```
- [ ] **Step 2: Eseguire** → FAIL. **Step 3: Implementare.** **Step 4: Eseguire** → PASS.
- [ ] **Step 5: Esecuzione reale**

Run: `.venv/Scripts/python -m scoring run --db seried.db --out output; .venv/Scripts/python -m scoring validate --db seried.db --out output; .venv/Scripts/python -m scoring report --csv output/punteggi.csv`
Expected: 4343 righe nel CSV; report con 9 gruppi; tabella di validazione. Controllo manuale: nessun gruppo con top 20 fatta di giocatori a confidenza < 0.2; distribuzioni non degeneri (p10 ≠ p90). Se qualcosa non torna, aprire `superpowers:systematic-debugging` prima di cambiare pesi.

- [ ] **Step 6: Scrivere `MODEL.md`** con: scopo; dati e limiti (spec §4); pipeline; ogni metrica con formula, perché, trattamento dei mancanti; pesi per ruolo e motivazione; coefficienti stimati (tabella da `league_coefficients` del run reale, con valore grezzo e usato); risultati della verifica C (Spearman per metrica e ruolo, confronto `coef_std` vs pesi, correzioni suggerite in forma di proposta); ipotesi; limiti; idee per dati futuri (spec §14) con, per ciascuna, quale modulo aggiungere e quale riga di config.
- [ ] **Step 7: Suite completa** `.venv/Scripts/python -m pytest -v` → tutto PASS.
- [ ] **Step 8: Commit** `feat: sanity report, model documentation`

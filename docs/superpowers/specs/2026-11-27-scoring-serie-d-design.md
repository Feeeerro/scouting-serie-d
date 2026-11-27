# Design — Punteggio di appetibilità per un DS di Serie D

Data: 2026-11-27 · Stato: approvato dall'utente (con tetto sulle giovanili)

## 1. Intento

Un punteggio 0–100 per ogni giocatore del database che dica quanto è appetibile
per un Direttore Sportivo di Serie D in fase di mercato (estate 2026, stagione
2026/27). Il modello deve essere **indipendente** da quello già esistente
dell'utente: serve a confrontarli e far emergere parametri o trattamenti dei dati
a cui l'utente non ha pensato. Per questo ogni scelta è esplicita, motivata e
configurabile.

Il punteggio è diviso in due assi, tenuti separati e poi combinati:

- **Rendimento** — quanto vale in campo, per quello che i dati mostrano.
- **Mercato** — quanto conviene prenderlo: età, fascia under, traiettoria,
  affidabilità, contratto, fisico.
- **Finale** = `w · Rendimento + (1 − w) · Mercato`, con `w = 0.65` di default.
  *Mia scelta:* il rendimento domina, il mercato corregge. Configurabile.

## 2. Obiettivi, non-obiettivi, anti-obiettivi

**Obiettivi**
- Un punteggio finale, Rendimento, Mercato e tutte le componenti per ogni
  giocatore, in una tabella dedicata e in CSV, con `player_id` identico al DB.
- Architettura a moduli: una metrica = un modulo; ruoli, pesi e parametri nel
  file di configurazione; una nuova fonte dati = un nuovo modulo sorgente più
  eventuali nuove metriche, senza toccare il resto.
- Verifica empirica (approccio C) che dica quali metriche predicono davvero.

**Non-obiettivi**
- Nessuna fonte esterna, nessuno scraping.
- Nessuna interfaccia grafica: calcolo batch da riga di comando.
- Non stimare valori di mercato in euro né ingaggi.

**Anti-obiettivi** (sarebbe un fallimento anche se "funziona")
- Giocatori esclusi in silenzio (ruolo ignoto, zero minuti, nessuna statistica).
- Classifiche dominate da chi ha giocato 200 minuti con 2 gol.
- Una stagione in Serie C trattata come una in Serie D.
- Pesi "magici" non spiegati.
- Modifiche al database originale.

## 3. Vincoli

- Python. Solo i dati di `seried.db`, aperto **in sola lettura**
  (`file:seried.db?mode=ro`).
- Risultati in un database separato `output/scores.db` e in `output/punteggi.csv`.
- Test per ogni metrica e per il finale: valori in [0, 100], minuti zero e dati
  mancanti gestiti, monotonicità, nessun giocatore escluso per ruolo mancante.

## 4. Cosa c'è nei dati (e i limiti che guidano il design)

- 4.343 giocatori: le rose dei 9 gironi di Serie D 2025/26 (162 squadre), con lo
  storico di carriera. 62.796 righe `player_stats` (giocatore × stagione ×
  competizione), nessun dato per partita.
- `team_id` e `standings` esistono **solo per la Serie D** (12 stagioni, 9
  gironi). Le righe di C, B, A, Primavera, giovanili, estero hanno solo il nome
  della competizione.
- Le rose passate sono parziali (il DB contiene solo chi è in D oggi): i minuti
  registrati coprono il 96% dei minuti di squadra nel 25/26, il 65% nel 24/25, il
  6% nel 14/15. → Le metriche "di squadra" sono affidabili soprattutto sul 25/26.
- `NULL` in gol/assist/cartellini con presenze valorizzate = 0. Righe tutte
  `NULL` = in rosa, mai impiegato (13.579).
- Gol subiti e clean sheet solo per i portieri (coerenti al 97% con le classifiche).
- Altezza mancante per il 40% (10 valori assurdi < 150 cm), piede mancante per il
  28%, scadenza 30/06/2026 per l'87%.
- 634 giocatori hanno giocato per due squadre di D nel 25/26, senza ordine.
- Stagioni miste: `YY/YY` e anni solari `YYYY` (estero), più qualche `NULL`/`98/99`.
- Transizioni utili per stimare i coefficienti di categoria (≥ 450' in entrambe
  le stagioni, categoria X nell'anno t → Serie D nell'anno t+1): C 648,
  Primavera 2 405, U17/U18 174, Primavera 1 100, vecchia Primavera 83, B 2.

## 5. Approcci considerati

| | Idea | Pro | Contro |
|---|---|---|---|
| A | Percentili per ruolo, media pesata | Trasparente, robusto | Serve soglia minuti rigida (taglia gli under), percentili appiattiscono, C = D |
| **B** | Tassi con shrinkage, convertiti in "equivalente Serie D" con coefficienti di categoria stimati dai dati, poi 0–100 | Nessuno escluso, confronta categorie, ogni scelta è un parametro | Più complesso, coefficienti su campioni piccoli da fissare a mano |
| C | Pesi imparati predicendo la quota minuti 25/26 dalle stagioni ≤ 24/25 | Indipendente, scopre parametri | Minuti ≠ qualità; tutti sono in D oggi, non si può imparare "chi sale" |

**Scelta dell'utente: B come modello, C come verifica.** B produce i punteggi;
C misura quanto ogni metrica calcolata "al 24/25" predice la quota minuti del
25/26 e il risultato finisce in MODEL.md e in una tabella, come guida per
correggere i pesi (non li sovrascrive automaticamente).

## 6. Pipeline

```
seried.db (ro) ─► sorgenti ─► pulizia ─► calibrazione coefficienti ─► metriche ─► aggregazione ─► output
                                                                                        └─► verifica (C)
```

1. **Sorgenti** (`sources/`): ogni sorgente carica tabelle grezze in un
   dizionario `tables`. Oggi c'è solo `transfermarkt_sqlite`. Una nuova fonte
   (es. dati per partita, GPS, scouting) è un nuovo modulo sorgente.
2. **Pulizia** (`prepare.py`): produce tabelle canoniche.
   - `NULL → 0` nelle statistiche quando la riga ha presenze o minuti; righe tutte
     `NULL` restano come "in rosa, 0 minuti".
   - Stagioni normalizzate a un intero `season_end` (`25/26 → 2026`). Anni solari:
     `2025 → 2025` (cioè assimilato al 24/25). *Mia scelta:* un campionato solare
     2025 si chiude nel 2025, come il 24/25. `NULL` e stagioni fuori finestra
     ignorate e contate nel log.
   - Ogni competizione riceve una **categoria** (`tier`) tramite regole regex in
     config: `D`, `C`, `B`, `A`, `P1`, `P2`, `P_OLD` (Primavera A/B/C), `U18`,
     `U17`, `ESTERO_1` (massime serie estere), `ESTERO_2` (serie minori estere),
     `COPPA` (coppe, playoff, playout, supercoppe, tornei). Le competizioni senza
     regola diventano `ALTRO` e sono contate nel log. Per le metriche di
     rendimento contano solo i campionati (`COPPA` e `ALTRO` esclusi di default:
     campioni minuscoli e contesto diverso).
   - Altezza < 150 o > 215 → mancante.
   - **Squadra attuale**: la squadra di D con più minuti in campionato nel 25/26;
     parità → più presenze → `id` riga più alto. **Categoria attuale**: la
     competizione corrispondente (es. `Serie D - G`). Chi non ha righe 25/26 →
     ultima squadra/competizione nota, oppure "sconosciuta".
   - **Gruppo di ruolo** (config):

     | Gruppo | Etichette Transfermarkt |
     |---|---|
     | POR | Portiere |
     | DC | Difensore centrale, *Difesa* |
     | TER | Terzino destro, Terzino sinistro |
     | CEN | Mediano, Centrocampista, *Centrocampo* |
     | EST | Esterno di destra, Esterno di sinistra |
     | TRQ | Trequartista |
     | ALA | Ala destra, Ala sinistra |
     | ATT | Punta centrale, Seconda punta, *Attacco* |
     | GEN | qualsiasi etichetta non mappata o vuota |

     Le etichette generiche (corsivo) vanno nel gruppo più plausibile, con un flag
     `ruolo_generico = 1`. `GEN` ha pesi propri che usano solo metriche valide per
     ogni ruolo: **nessun giocatore resta senza punteggio**.
3. **Calibrazione** (`calibration.py`): stima i coefficienti di categoria (§8).
4. **Metriche**: ogni modulo produce un valore grezzo e un punteggio 0–100 per
   giocatore (§7).
5. **Aggregazione** (`model.py`): media pesata per gruppo di ruolo → Rendimento,
   Mercato, Finale (§9).
6. **Output** (§11) e **verifica C** (§10).

Tutto è calcolato rispetto a una **stagione di riferimento** (`as_of`, default
2026 = 25/26). La stessa pipeline con `as_of = 2025` serve alla verifica C:
nessun dato successivo ad `as_of` deve entrare nel calcolo.

## 7. Le metriche

### 7.1 Strumenti comuni

**Finestra e decadimento.** Si usano le ultime 4 stagioni fino ad `as_of`, con
peso `0.55^k` (k = 0 per la stagione di riferimento). *Perché:* la stagione
appena chiusa è la più informativa, ma una sola stagione è rumorosa; con 0.55 la
stagione corrente pesa circa quanto le tre precedenti insieme (1 vs 0.86).

**Equivalente Serie D.** Per i tassi (gol, assist) gli eventi di una stagione in
categoria X sono moltiplicati per il coefficiente `coef[X]` (§8) prima di
sommarli: un gol in C "vale" `coef[C]` gol di D.

**Shrinkage (empirical Bayes).** Per un tasso per 90':

```
tasso = (eventi_eq + k · tasso_prior_ruolo) / (minuti_eq / 90 + k)
```

`tasso_prior_ruolo` = media del gruppo di ruolo nella popolazione di riferimento
(Serie D, stagione `as_of`, pesata per minuti); `k` = forza del prior in "partite
equivalenti" (default 6). *Perché:* chi ha giocato poco viene avvicinato alla
media del suo ruolo invece di essere escluso o di finire in cima; con 6 partite
un giocatore con 30 presenze pesa per l'83% sui suoi dati, uno con 3 presenze per
il 33%. È monotona: a parità di minuti, più eventi danno un tasso più alto.

**Normalizzazione a 0–100.** Di default il **rango percentile nel gruppo di
ruolo** (ex aequo con rango medio), sulla popolazione corrente:
`100 · (rango − 0.5) / n`. *Perché:* è la scala che un DS legge al volo ("82 =
meglio dell'82% dei pari ruolo"), non risente dei valori estremi, è monotona e
mette sulla stessa scala metriche diverse. Il difetto (appiattisce i distacchi)
è mitigato dallo shrinkage, che toglie i falsi estremi a monte. Le metriche
"di profilo" del Mercato (età, under, contratto) usano invece **funzioni
esplicite** definite in config, perché il loro valore non dipende da come sono
distribuiti gli altri.

Ogni metrica ha un campo `higher_is_better` (es. cartellini: no) e una regola
esplicita per il dato mancante.

### 7.2 Rendimento

| Metrica | Cosa misura | Calcolo | Mancante / 0 minuti |
|---|---|---|---|
| `titolarita` | Fiducia dell'allenatore | Per ogni stagione di campionato: minuti / (giornate × 90), con giornate = partite della squadra in `standings` per la D, oppure presenze massime osservate in quella competizione-stagione per le altre categorie. Quota moltiplicata per un fattore di livello `level[tier]` (D = 1). Media pesata col decadimento delle stagioni in cui era in rosa. Percentile. | 0 minuti → quota 0 (è un dato osservato, non mancante). Nessuna riga → 0. |
| `minuti_per_presenza` | Titolare o subentrante | min/presenze nella finestra (decadimento), shrinkage verso la media del ruolo con k = 5 presenze. Percentile. | 0 presenze → media del ruolo (neutro). |
| `gol_90` | Produzione | Tasso equivalente D con shrinkage. Percentile. | 0 minuti → prior di ruolo (neutro). |
| `assist_90` | Rifinitura | Come sopra. Assist spesso mancanti nelle categorie minori: `NULL` con presenze = 0. | Come sopra. |
| `difesa_squadra` | Contributo alla solidità difensiva | Solo stagioni di D con classifica: `z = (GA_medi_girone − GA_squadra) / dev_std_girone` per partita, moltiplicato per la quota minuti del giocatore in quella squadra. Media pesata col decadimento. Percentile. | Nessuna stagione in D → 0 (neutro: né merito né demerito). |
| `attacco_squadra` | Contributo alla produzione della squadra | Come sopra, con i gol fatti. | Come sopra. |
| `punti_squadra` | Contributo ai risultati | Come sopra, con i punti per partita. | Come sopra. |
| `disciplina` | Affidabilità disciplinare | Cartellini pesati per 90' (giallo 1, doppio giallo 2, rosso 3), shrinkage, percentile **inverso**. | 0 minuti → prior (neutro). |
| `livello_carriera` | Pedigree e abitudine a giocare in alto | Σ decadimento × min(quota minuti, 1) × `level[tier]` sulla finestra. Percentile. | Nessuna riga → 0. |
| `por_gol_subiti` | Rendimento del portiere | Gol subiti per 90' **relativi al girone** (GA/90 del portiere − GA/partita medi del girone), shrinkage verso 0 con k = 6, percentile inverso. | 0 minuti → neutro. |
| `por_clean_sheet` | Partite senza subire gol | Clean sheet / presenze, shrinkage verso la media dei portieri, percentile. | 0 presenze → neutro. |
| `por_con_senza` | Il vero "con e senza di lui" per i portieri | Per squadra-stagione di D: GA/90 della squadra nei minuti **senza** di lui (gol subiti in classifica − suoi gol subiti, diviso i minuti restanti) meno il suo GA/90. Shrinkage verso 0 in base al minimo tra i suoi minuti e quelli degli altri. Percentile. | Nessun confronto disponibile → 0 (neutro). |

**Le tre metriche di squadra hanno un unico modulo** (`TeamContextMetric`) con
parametro `stat ∈ {gol_subiti, gol_fatti, punti}`: è anche la prova che una
nuova metrica può essere una riga di config.

**Perché la quota minuti pesa tanto.** In Serie D l'allenatore vede ogni
allenamento e ogni partita: la sua scelta riassume tutto quello che i dati non
contengono (posizionamento, letture, leadership). Per i difensori è il segnale
individuale più forte di cui disponiamo.

### 7.3 Come valutiamo i difensori (il punto debole noto)

Senza dati per partita non si può calcolare un vero "con e senza di lui" per i
giocatori di movimento. Il modello lo approssima con più segnali che si
rinforzano a vicenda:

1. **Titolarità** e **minuti per presenza**: fiducia dell'allenatore e ruolo da
   titolare fisso.
2. **Difesa di squadra pesata per coinvolgimento**: una difesa che subisce meno
   della media del girone dà merito proporzionale ai minuti giocati. Un
   difensore che gioca il 95% in una difesa top prende quasi tutto il merito
   disponibile, un panchinaro quasi niente.
3. **Punti di squadra pesati per coinvolgimento**.
4. **Livello di carriera**: minuti regolari in C o in Primavera 1 contano più
   che in D.
5. **Gol** (palle inattive) e **disciplina** (squalifiche = assenze).
6. **Traiettoria** e **affidabilità** (asse Mercato): quota minuti in crescita,
   continuità tra le stagioni.
7. **Altezza** per i centrali (asse Mercato), neutra se mancante.

Il vero "con e senza" è implementato solo per i **portieri**, gli unici con gol
subiti individuali. In MODEL.md: come estenderlo ai difensori se arrivassero
dati per partita.

### 7.4 Mercato

| Metrica | Cosa misura | Calcolo | Mancante |
|---|---|---|---|
| `eta` | Valore anagrafico per la stagione 26/27 | Età al 1/1/2027, curva a tratti per gruppo di ruolo (config). Default giocatori di movimento: 17→55, 19→75, 21→90, 24→100, 29→100, 32→75, 35→40, 38→15; portieri spostati di +2 anni. | Data di nascita mancante → campo `age` del DB; se manca anche quello, 50. |
| `fascia_under` | Obbligo dei giovani in campo in D | 100 se l'anno di nascita è tra gli anni "under" 26/27 in config, altrimenti 0. Default `[2006, 2007, 2008]` (vedi §12). | Anno mancante → 0. |
| `traiettoria` | Sta crescendo o calando? | Pendenza (regressione pesata) della quota minuti × `level[tier]` sulle ultime 3 stagioni, con shrinkage verso 0 se ne ha meno di 3. Percentile. | Una sola stagione → 0 (neutro). |
| `affidabilita` | Continuità e rischio (proxy infortuni) | Media sulle ultime 4 stagioni in cui era in rosa di `min(quota / 0.6, 1)`, con shrinkage verso la media del ruolo (k = 2 stagioni). Percentile. | Nessuna stagione → media del ruolo. |
| `contratto` | Facilità di prenderlo | Scadenza ≤ 30/06/2026 → 100; sconosciuta → 70; 2027 → 40; ≥ 2028 → 20 (config). | 70. |
| `altezza` | Fisicità per POR, DC, ATT | Percentile nel ruolo tra chi ha l'altezza. | 50 (neutro) + flag. |

*Perché `fascia_under` è separata da `eta`:* l'età misura il potenziale, la fascia
under misura una regola di mercato della Serie D. Un classe 2005 era prezioso
nel 25/26 e nel 26/27 diventa "fuori quota": il modello lo rileva da solo. È un
trattamento dei dati che un modello basato solo sul rendimento non vede.

## 8. Coefficienti di categoria (stimati dai dati)

Due famiglie, entrambe in config con un valore a priori:

- `coef[tier]` per i tassi (gol, assist): stimato da tutte le coppie
  "stesso giocatore, ≥ 450' in X nella stagione t e ≥ 450' in D nella stagione
  t+1", nella finestra fino ad `as_of`:
  `stima = (Σ eventi_D / Σ minuti_D) / (Σ eventi_X / Σ minuti_X)` con eventi =
  gol + assist, poi combinata col prior:
  `coef = (n · stima + m · prior) / (n + m)` con `m = 100` coppie. Categorie con
  meno di 30 coppie (B, A, estero) usano il prior.
  **Tetto per le giovanili (decisione dell'utente):** per P1, P2, P_OLD, U18 e
  U17 il coefficiente usato è `min(coef, tetto_giovanili)` con
  `tetto_giovanili = 0.85` in config. *Perché:* l'impatto del calcio "dei
  grandi" è maggiore, quindi una stagione in Primavera non deve mai valere quanto
  una in D, anche se la stima grezza (che contiene la crescita naturale dei
  ragazzi) uscisse ≥ 1. Il valore grezzo stimato resta salvato in output.
- `level[tier]` per titolarità e livello di carriera: **solo a priori**, in
  config (D 1.00, C 1.35, B 1.70, A 2.00, P1 0.85, P2 0.70, P_OLD 0.70,
  U18 0.45, U17 0.40, ESTERO_1 1.30, ESTERO_2 0.90). *Perché a priori:* stimarlo
  richiederebbe un esito (salire di categoria) che il DB non contiene. La verifica
  C dirà se il livello di carriera predice qualcosa.

Limite noto: la stima mescola il salto di categoria con la crescita dei giovani
(un 18enne di Primavera 2 migliora comunque l'anno dopo). È documentato in
MODEL.md. I coefficienti stimati sono salvati in output per confrontarli con i
tuoi.

## 9. Aggregazione e pesi

- Ogni gruppo di ruolo ha due liste di pesi (Rendimento, Mercato) in config,
  normalizzate a somma 1 dal codice. Una metrica senza peso per un ruolo non
  entra (nel CSV la cella resta vuota, non 0).
- Rendimento e Mercato = media pesata dei punteggi 0–100 delle componenti.
- Finale = 0.65 · Rendimento + 0.35 · Mercato.
- Colonna aggiuntiva `percentile_ruolo` = percentile del Finale nel gruppo di
  ruolo. *Perché due colonne:* la media di percentili si comprime verso il
  centro (raramente < 15 o > 85). Il Finale conserva il significato "posizione
  media sulle dimensioni"; il percentile serve per le classifiche.
- `confidenza` 0–1 = minuti equivalenti nella finestra / (34 × 90), troncata a 1.
  Non modifica il punteggio: dice al DS quanto fidarsi.

Pesi di default (Rendimento). Logica: la titolarità e il livello di carriera
sono la spina dorsale per tutti; la produzione offensiva cresce dalla difesa
all'attacco; le metriche di squadra pesano di più dove l'individuale manca
(POR, DC).

| Metrica | POR | DC | TER | CEN | EST | TRQ | ALA | ATT | GEN |
|---|---|---|---|---|---|---|---|---|---|
| titolarita | .25 | .25 | .25 | .25 | .20 | .20 | .20 | .20 | .35 |
| minuti_per_presenza | | .10 | .10 | .10 | .05 | .05 | .05 | .05 | .10 |
| gol_90 | | .05 | .05 | .10 | .15 | .20 | .25 | .35 | .10 |
| assist_90 | | | .10 | .10 | .20 | .20 | .20 | .10 | .10 |
| difesa_squadra | .10 | .20 | .15 | .05 | | | | | |
| attacco_squadra | | | | | .05 | .05 | .05 | .05 | |
| punti_squadra | .05 | .10 | .10 | .10 | .10 | .10 | .05 | .05 | .15 |
| disciplina | | .10 | .05 | .10 | .05 | | | | |
| livello_carriera | .15 | .20 | .20 | .20 | .20 | .20 | .20 | .20 | .20 |
| por_gol_subiti | .20 | | | | | | | | |
| por_con_senza | .15 | | | | | | | | |
| por_clean_sheet | .10 | | | | | | | | |

Pesi di default (Mercato):

| Metrica | POR | DC | ATT | altri ruoli e GEN |
|---|---|---|---|---|
| eta | .25 | .25 | .30 | .30 |
| fascia_under | .20 | .20 | .20 | .25 |
| traiettoria | .20 | .20 | .20 | .20 |
| affidabilita | .15 | .15 | .15 | .15 |
| contratto | .10 | .10 | .10 | .10 |
| altezza | .10 | .10 | .05 | |

## 10. Verifica empirica (approccio C)

- Si calcolano tutte le metriche con `as_of = 2025` (solo dati fino al 24/25).
- Target: quota minuti in campionato di D nel 25/26 (copertura 96%).
- Popolazione: giocatori con almeno una stagione nella finestra fino al 24/25.
- Output per metrica e per gruppo di ruolo: correlazione di Spearman col target,
  numero di giocatori, e i coefficienti di una regressione lineare (minimi
  quadrati, metriche standardizzate) come confronto con i pesi scelti.
- Anche Rendimento e Finale "al 24/25" vengono correlati col target.
- Limiti da riportare: il target misura la fiducia dell'allenatore, non la
  qualità; la popolazione è fatta solo di chi è ancora in D; le metriche di
  squadra al 24/25 si basano su rose coperte al 65%.
- La verifica **non** cambia i pesi da sola: produce una tabella e una sezione di
  MODEL.md con le correzioni suggerite.

## 11. Architettura e output

```
scoring/                      pacchetto Python
  config.yaml                 ruoli, pesi, parametri, categorie, curve
  sources/transfermarkt.py    lettura ro del DB → tables
  prepare.py                  pulizia e tabelle canoniche
  calibration.py              coefficienti di categoria
  normalize.py                shrinkage, percentile, curve a tratti
  metrics/base.py             interfaccia Metric + registro (@register)
  metrics/*.py                un file per famiglia di metriche
  model.py                    aggregazione per ruolo
  validation.py               verifica C
  output.py                   scores.db + CSV
  cli.py                      python -m scoring run | validate
tests/
output/                       scores.db, punteggi.csv (generati)
MODEL.md
```

**Interfaccia di una metrica.** Ogni modulo dichiara: `name`, le tabelle che gli
servono, `higher_is_better`, e `compute(ctx) -> DataFrame[player_id, raw, score]`
con una riga per **ogni** giocatore. Il registro carica le metriche citate nella
config; una metrica in config ma non registrata, o registrata ma che richiede una
tabella assente, è un errore esplicito, non un salto silenzioso.

**Aggiungere una fonte dati** = un modulo in `sources/` che aggiunge tabelle +
uno o più moduli in `metrics/` + righe di peso in config.

**`output/scores.db`** (separato dal DB originale):
- `player_scores`: una riga per giocatore, con `run_id`, tutte le colonne del CSV.
- `metric_scores`: formato lungo (`run_id, player_id, metric, raw, score`), per
  le analisi.
- `league_coefficients`: categoria, coppie, stima, prior, valore usato.
- `validation`: risultati della verifica C.
- `runs`: `run_id`, data/ora, hash della config.

**`output/punteggi.csv`** (UTF-8 con BOM, separatore `;`, decimali con il punto,
per aprirlo direttamente in Excel italiano): `player_id, nome, ruolo,
gruppo_ruolo, ruolo_generico, squadra_attuale, categoria, eta_2026_27,
punteggio_finale, percentile_ruolo, rendimento, mercato, confidenza`, poi una
colonna per ogni componente (vuota se non usata per quel ruolo).

**Dipendenze**: pandas, numpy, pyyaml, pytest, in un ambiente virtuale `.venv`
nel progetto.

## 12. Decisioni lasciate a chi costruisce / mie scelte da verificare

Scelte mie (tutte in config, da rivedere leggendo):
- `w = 0.65` tra Rendimento e Mercato.
- Anni under 26/27 = 2006, 2007, 2008 — **confermati dall'utente**.
- Primavere e giovanili sempre sotto la D: `level` P1 0.85, P2/P_OLD 0.70,
  U18 0.45, U17 0.40, e tetto 0.85 sui coefficienti stimati (§8) —
  **richiesto dall'utente**.
- Decadimento 0.55, finestra 4 stagioni, k dello shrinkage, `level[tier]`, prior
  dei coefficienti, curva età, valori contratto, tutti i pesi delle tabelle §9.
- Anni solari esteri assimilati alla stagione che si chiude in quell'anno.
- Squadra attuale = quella con più minuti nel 25/26.

Dettagli tecnici fissati da me dopo la rilettura "da costruttore":
- **Titolarità con più campionati nella stessa stagione** (trasferimento C → D a
  gennaio): valore stagionale = Σ quota_i × level_i, con Σ quota_i troncata a 1.
  Per la D, le giornate disponibili sono il massimo delle partite tra le squadre
  di D in cui era in rosa (non la somma: un giocatore ceduto a metà stagione non
  deve essere penalizzato).
- **Stagioni senza righe** non contano come zero: entrano solo le stagioni in cui
  era in rosa in un campionato.
- **Gruppi piccoli**: se un gruppo di ruolo ha meno di 30 giocatori, i suoi
  percentili si calcolano sull'intera popolazione. Il percentile è sempre
  calcolato su tutti i giocatori del gruppo, compresi quelli a 0 minuti.
- **Metriche di squadra**: se la deviazione standard del girone è 0, z = 0.
- **`por_con_senza`**: `diff × n / (n + 6)` con `n` = minimo tra i suoi minuti e
  i minuti degli altri portieri, in partite da 90'. Più stagioni: media pesata
  col decadimento.
- **Correlazione di Spearman** con pandas, senza scipy.

Lasciate a chi costruisce: nomi interni, struttura dei test, formato dei log,
come stampare top 20 e distribuzioni.

## 13. Test

Per **ogni** metrica e per Rendimento, Mercato, Finale:
- valori sempre in [0, 100] e mai `NaN`, su dati reali e su dati sintetici;
- un giocatore con 0 minuti, uno senza righe, uno con tutte le statistiche
  `NULL`, uno senza data di nascita, altezza o contratto: punteggio valido;
- monotonicità: a parità del resto, più gol (o assist, minuti, clean sheet; meno
  cartellini, meno gol subiti) non abbassa né la metrica né il finale;
- nessun giocatore escluso: le righe in uscita = i giocatori in `players`, anche
  con ruolo vuoto o sconosciuto (→ GEN);
- il DB originale non viene modificato (hash prima/dopo).

Controllo di sanità prima di chiudere: top 20 per gruppo di ruolo e
distribuzione dei punteggi (quantili e istogramma testuale) per ruolo.

## 14. MODEL.md

Descrizione del modello, ipotesi, limiti, risultati della verifica C,
coefficienti stimati, e idee per dati futuri: dati per partita (vero con/senza
per i difensori, minuti in campo con gol subiti), formazioni e minuti di
ingresso/uscita, dati GPS, valutazioni scout, piede (premio mancini nei ruoli di
sinistra), infortuni, valore di mercato e ingaggi.

# Scouting Serie D

Un punteggio da 0 a 100 per ogni giocatore delle rose di Serie D 2025/26, pensato per un direttore sportivo che deve preparare il mercato 2026/27. Insieme al modello c'è una piccola web app che si apre dal browser senza server e senza connessione.

Il progetto nasce come confronto con un mio modello precedente (ASI): volevo un secondo approccio costruito in modo indipendente, per vedere quali parametri o trattamenti dei dati mi erano sfuggiti.

## Cosa fa

Il voto finale unisce due giudizi:

- qualità in campo: quanto rende oggi il giocatore (minuti giocati, esperienza anche in categorie superiori, gol e assist, risultati della squadra quando gioca lui, disciplina, voci specifiche per i portieri);
- appetibilità di mercato: quanto conviene prenderlo (età, regola degli under 2006-2008, crescita nelle ultime stagioni, continuità, scadenza del contratto, altezza per i ruoli dove conta).

Il finale pesa per due terzi la qualità e per un terzo l'appetibilità. Ogni giocatore viene confrontato solo con quelli del suo ruolo, divisi in dieci gruppi (portieri, difensori centrali, terzini, mediani, centrocampisti, esterni, trequartisti, ali, seconde punte, punte centrali).

Alcune scelte sul trattamento dei dati:

- contano le ultime quattro stagioni, e la 2025/26 pesa circa la metà;
- coppe, playoff e playout sono esclusi;
- le stagioni giocate in altre categorie vengono convertite in "equivalente Serie D" con coefficienti stimati dai giocatori che sono passati da una categoria all'altra (un gol in C vale circa 1,8 gol in D, la Primavera vale sempre meno della D);
- chi ha giocato poco viene avvicinato alla media del suo ruolo, così 2 gol in 200 minuti non bastano per finire in cima;
- per i difensori, che non hanno statistiche individuali difensive, il modello usa il rendimento della squadra pesato per i minuti in campo, la titolarità e la carriera.

Una verifica empirica calcola tutto con i soli dati fino al 2024/25 e controlla quanto ogni voce anticipa i minuti giocati nel 2025/26. I dettagli, i limiti e i risultati della verifica sono in [MODEL.md](MODEL.md).

## Dati

Il modello legge un database SQLite di dati Transfermarkt (`seried.db`) con 4.343 giocatori e le loro carriere dal 2014/15. Il database non è incluso nel repository. Viene aperto in sola lettura e non viene mai modificato: i risultati finiscono in un database separato.

## Come si usa

Serve Python 3.10 o superiore.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

Con `seried.db` nella cartella del progetto:

```powershell
.venv\Scripts\python -m scoring run          # punteggi in output/punteggi.csv e output/scores.db
.venv\Scripts\python -m scoring validate     # verifica empirica in output/validazione.csv
.venv\Scripts\python -m scoring report       # top 20 e distribuzioni per ruolo
.venv\Scripts\python -m scoring web          # aggiorna i dati della web app
.venv\Scripts\python -m pytest               # test
```

Il file `output/punteggi.csv` usa il punto e virgola come separatore e si apre direttamente in Excel. Contiene il `player_id` originale, i tre voti e tutte le componenti.

## Web app

Si apre con un doppio clic su `webapp/index.html`. Permette di:

- filtrare per ruolo, girone, profilo (bravi, appetibili o entrambi), under e contratti in scadenza;
- vedere una mappa qualità/appetibilità e la scheda di ogni giocatore spiegata senza termini statistici;
- salvare preferiti con note personali, che restano nel browser di quel computer e si possono esportare in CSV.

La sezione "Come funziona" spiega il voto con una mappa concettuale, i pesi di ogni voce per ruolo e una scheda per ogni parametro.

## Configurazione

Tutti i parametri del modello stanno in `scoring/config.yaml`: gruppi di ruolo, pesi, annate under, coefficienti di categoria, curva dell'età, valori del contratto e soglie delle etichette. Dopo una modifica basta rilanciare `run` e `web`.

Il modello è diviso in moduli: ogni metrica è una classe registrata e i ruoli a cui si applica si decidono dai pesi. Per aggiungere una fonte dati nuova si scrive un modulo in `scoring/sources/` e le metriche che la usano, senza toccare il resto.

## Struttura

```
scoring/           modello: lettura dati, pulizia, metriche, aggregazione, verifica, export
scoring/metrics/   una famiglia di metriche per file
tests/             test automatici (pytest)
webapp/            interfaccia per i direttori sportivi
docs/superpowers/  design e piano di lavoro
MODEL.md           descrizione completa del modello
```

## Limiti

Mancano i dati partita per partita, quindi per i giocatori di movimento non si può misurare quanto subisce la squadra con e senza di loro (per i portieri sì). Il database contiene solo chi è in rosa in Serie D oggi, perciò le rose delle stagioni passate sono incomplete e non si vede chi è salito di categoria. Il voto serve a scegliere chi andare a vedere e non sostituisce l'osservazione dal vivo.

## Come è stato realizzato

Ho definito io l'obiettivo, i vincoli e il perimetro del progetto. Il modello doveva essere indipendente dal mio ASI, usare solo questo database aperto in sola lettura, avere una struttura a moduli e una serie di test precisi. Ho scelto l'approccio tra le alternative proposte e approvato il design e il piano di lavoro prima dell'implementazione. Durante il lavoro ho preso le decisioni sul modello: le annate under, la Primavera sempre sotto la Serie D, la separazione di mediani e seconde punte e la scelta di non cambiare i pesi dopo la verifica empirica.

Codice, test e buona parte della documentazione sono stati scritti con Claude (Anthropic) tramite Claude Code, seguendo le mie indicazioni: esplorazione dei dati, design, piano, sviluppo guidato dai test e una revisione finale indipendente. I commit in cui ha contribuito riportano la riga `Co-Authored-By: Claude`.

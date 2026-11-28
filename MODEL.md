# MODEL.md — Punteggio di appetibilità per un DS di Serie D

Questo modello assegna a ogni giocatore di `seried.db` un punteggio da 0 a 100 che misura quanto è
appetibile per un Direttore Sportivo di Serie D nel mercato dell'estate 2026 (stagione 2026/27).
È stato costruito senza conoscere il modello di riferimento dell'utente, per poterlo confrontare con
quello. Il design completo, con le motivazioni di ogni scelta, è in
`docs/superpowers/specs/2026-11-27-scoring-serie-d-design.md`.

## Come si usa

```powershell
.venv/Scripts/python -m scoring run --db seried.db --out output        # punteggi
.venv/Scripts/python -m scoring validate --db seried.db --out output   # verifica empirica
.venv/Scripts/python -m scoring report --csv output/punteggi.csv       # top 20 e distribuzioni
.venv/Scripts/python -m pytest                                         # test
```

Il database originale viene aperto in sola lettura. I risultati vanno in:
- `output/punteggi.csv`, con `;` come separatore, UTF-8, pronto per Excel;
- `output/scores.db`, un database separato. Ogni esecuzione aggiunge un `run_id` con l'impronta della
  configurazione. Contiene le tabelle `player_scores`, `metric_scores` (valore grezzo e punteggio di
  ogni metrica), `league_coefficients` e `validation`.

## Web app per i direttori sportivi

`webapp/index.html` si apre con un doppio clic e funziona senza connessione. Mostra:
- una mappa qualità/appetibilità;
- l'elenco con filtri per ruolo, profilo (bravi, appetibili, entrambi), girone, under, contratto in
  scadenza e ricerca per nome;
- la scheda di ogni giocatore spiegata in linguaggio da campo.

La sezione "Come funziona" contiene tre parti:
- la mappa concettuale del voto;
- i pesi di ogni voce per ruolo, in punti sul voto finale, letti da `config.yaml` al momento
  dell'esportazione;
- una scheda per ogni voce, che spiega a parole come viene trattato il dato.

I testi delle schede sono scritti a mano in `webapp/index.html`: se cambi un parametro citato nei
testi (per esempio i moltiplicatori di categoria o la curva dell'età), aggiorna anche lì.

I preferiti e le note restano nel browser di quel computer (localStorage) e si esportano in CSV
per Excel. Dopo aver ricalcolato i punteggi, rigenera i dati con:

```powershell
.venv/Scripts/python -m scoring web --db seried.db --out webapp/data.js
```

Le etichette "Bravo" e "Appetibile" indicano il 30% migliore del ruolo, rispettivamente per
Rendimento e per Mercato. Le soglie sono in `config.yaml` (`web`).

## Struttura del punteggio

- **Rendimento**: quanto vale in campo, per quello che i dati mostrano.
- **Mercato**: quanto conviene prenderlo (età, fascia under, traiettoria, affidabilità, contratto,
  fisico).
- **Finale** = 0,65 × Rendimento + 0,35 × Mercato.
- **percentile_ruolo**: il percentile del Finale all'interno del gruppo di ruolo. Va usato per le
  classifiche, perché la media di più percentili si comprime verso il centro.
- **confidenza** (0–1): minuti equivalenti nella finestra, divisi per una stagione intera di D. Non
  modifica il punteggio: dice al DS quanto fidarsi.

I gruppi di ruolo sono POR, DC, TER, MED (mediani), CEN (centrocampisti), EST, TRQ, ALA, SP (seconde
punte), ATT (punte centrali), più GEN come rete di sicurezza per le etichette sconosciute (vuoto nel
database attuale). Le etichette generiche (Difesa, Centrocampo, Attacco) finiscono nel gruppo più
plausibile con `ruolo_generico = 1`.

Un'etichetta ha un gruppo proprio quando i dati della stagione 25/26 (giocatori con almeno 900')
mostrano un profilo diverso:

| Separati | Perché |
|---|---|
| Mediano / Centrocampista | 0,07 contro 0,10 gol per 90'; 73 contro 67 minuti a partita; più anziani (27 contro 25 anni), meno under (16% contro 30%). MED pesa meno gol e assist e più la solidità della squadra. |
| Seconda punta / Punta centrale | +40% di assist (0,15 contro 0,11), 7 cm più basse; i gol sono simili. SP pesa di più gli assist e non usa l'altezza. |
| Esterno / Ala (già separati) | 0,08 contro 0,24 gol per 90'. |

Restano insieme destra e sinistra (terzini, esterni, ali), perché i loro numeri sono quasi identici.
Separare ha spostato in media i mediani di −3 punti e i centrocampisti di +1: prima i mediani
risultavano sopra la media dei centrocampisti su minuti e partite intere, un tratto del ruolo più
che un merito individuale. Le seconde punte guadagnano in media +1, e fino a +7.

## Trattamenti dei dati (quelli che potrebbero mancare al tuo modello)

1. **Valore vuoto = zero, ma non sempre.** Gol, assist e cartellini vuoti valgono 0. Una riga tutta
   vuota vuol dire "in rosa, mai impiegato", quindi quota minuti 0. Un giocatore senza righe non è
   uno a zero minuti.
2. **Quota minuti sulle giornate disponibili.** Per la D il denominatore sono le partite della
   squadra in classifica. Per un giocatore passato da una squadra di D a un'altra a metà stagione si
   prende il massimo delle giornate, non la somma: con la somma la sua quota risulterebbe dimezzata
   (634 casi reali). Per le altre categorie le giornate sono il massimo tra le presenze più alte
   osservate in quella competizione e stagione e un minimo per categoria fissato in config
   (C/B/A 38, P1 34, P2 30, U17 26, ecc.). Il minimo serve perché il DB contiene solo rose
   parziali: nel 25/26 le righe di C sono di chi è passato in D a gennaio, quindi le presenze
   osservate (16–18) sottostimano le 38 giornate.
   Se in una stagione la somma delle quote supera 1 (C e D nello stesso anno), il tetto si riempie
   partendo dalla categoria più alta. Così più minuti in qualunque categoria non abbassano mai il
   valore.
3. **Shrinkage (empirical Bayes).** I tassi per 90' di chi ha giocato poco vengono avvicinati alla
   media del ruolo, con una forza pari a 6 partite. Nessuno viene escluso con una soglia di minuti,
   e chi ha giocato 200' con 2 gol non va in cima.
4. **Decadimento** 0,55 a stagione su 4 stagioni. La stagione appena finita pesa circa quanto le tre
   precedenti messe insieme.
5. **Equivalente Serie D con coefficienti stimati dai dati.** I coefficienti nascono dai giocatori
   passati da una categoria X alla D l'anno dopo, con almeno 450' in entrambe le stagioni (risultato
   dell'esecuzione reale):

   | Categoria | Coppie | Stima grezza | Prior | Usato |
   |---|---|---|---|---|
   | C | 668 | 1,91 | 1,20 | **1,82** |
   | Primavera 2 | 411 | 0,76 | 0,60 | 0,73 |
   | U18 | 151 | 0,81 | 0,40 | 0,65 |
   | Primavera 1 | 104 | 0,89 | 0,75 | 0,82 |
   | Primavera (vecchia A/B/C) | 85 | 0,73 | 0,60 | 0,66 |
   | Estero minore | 82 | 1,26 | 0,80 | 1,01 |
   | U17 | 37 | 0,90 | 0,35 | 0,50 |
   | Estero top, B, A | < 30 | — | prior | 1,15 / 1,45 / 1,70 |

   Chi scende dalla C alla D produce quasi il doppio di gol e assist per 90'. Le categorie giovanili
   hanno un tetto di 0,85 (decisione dell'utente). Nessuna stima lo supera comunque, anche se la
   stima grezza contiene la crescita naturale dei ragazzi.
6. **Fattore di livello** per titolarità e carriera, fissato a priori: C 1,35, B 1,70, A 2,00, P1 0,85,
   P2 0,70, U18 0,45, U17 0,40, estero 1,30 o 0,90. Giocare titolare in C vale più che in D.
7. **Fascia under che scade.** Le annate under 2026/27 (2006, 2007, 2008) sono in config. Un 2005 era
   prezioso nel 25/26 e nel 26/27 diventa fuori quota: il modello lo vede.
8. **Altezze impossibili** (< 150 cm) trattate come mancanti, con punteggio neutro 50.

## Metriche

| Metrica | Asse | Calcolo | Mancante / 0 minuti |
|---|---|---|---|
| titolarita | R | Quota minuti × livello, media pesata per decadimento | 0 |
| minuti_per_presenza | R | Minuti per presenza, avvicinati alla media del ruolo (k = 5) | media del ruolo |
| gol_90, assist_90 | R | Tasso equivalente D con shrinkage | prior del ruolo |
| difesa/attacco/punti_squadra | R | z della squadra nel girone × quota minuti del giocatore | 0 (neutro) |
| disciplina | R | Cartellini pesati per 90', con shrinkage, scala inversa | prior del ruolo |
| livello_carriera | R | Σ decadimento × quota × livello | 0 |
| por_gol_subiti | R (POR) | GA/90 relativi al girone, con shrinkage, scala inversa | neutro |
| por_clean_sheet | R (POR) | Clean sheet per presenza, con shrinkage | neutro |
| por_con_senza | R (POR) | GA/90 della squadra senza di lui − GA/90 con lui | 0 |
| eta | M | Curva a tratti (picco 24–29 anni; portieri +2 anni) | 50 |
| fascia_under | M | 100 se l'annata è under, altrimenti 0 | 0 |
| traiettoria | M | Pendenza di quota × livello sulle ultime 3 stagioni, con shrinkage | 0 |
| affidabilita | M | Media di min(quota/0,6, 1), avvicinata alla media del ruolo | media del ruolo |
| contratto | M | Scadenza ≤ 30/06/2026 → 100, sconosciuta → 70, 2026–27 → 40, oltre → 20 | 70 |
| altezza | M (POR, DC, ATT) | Percentile nel ruolo | 50 |

La scala 0–100 è il percentile nel gruppo di ruolo. I gruppi con meno di 30 giocatori usano l'intera
popolazione. Età, fascia under e contratto usano invece funzioni esplicite. I pesi per ruolo sono in
`scoring/config.yaml` e sono spiegati nel design (§9).

### Difensori

Senza dati partita per partita non si può fare un vero "con e senza di lui" per i giocatori di
movimento. Il modello combina quindi: titolarità (il segnale più forte), minuti per presenza,
difesa e punti della squadra pesati per coinvolgimento, livello di carriera, gol, disciplina,
traiettoria, affidabilità e altezza. Il "con e senza" vero è implementato solo per i portieri, gli
unici con gol subiti individuali.

## Verifica empirica (approccio C)

Le metriche sono calcolate con i soli dati fino al 24/25, spostando di un anno le annate under, la
data dell'età e le soglie del contratto. `contratto` è escluso dalla verifica: le scadenze sono una
fotografia del 2026 e non si possono ricostruire al 24/25 (includono rinnovi firmati dopo). L'obiettivo da predire è la quota minuti in Serie D nel 25/26. La popolazione sono i
giocatori con almeno una stagione nella finestra. Correlazioni di Spearman (tutti i ruoli):

| Metrica | ρ | | Metrica | ρ |
|---|---|---|---|---|
| titolarita | +0,48 | | traiettoria | +0,08 |
| livello_carriera | +0,47 | | punti_squadra | +0,08 |
| affidabilita | +0,40 | | gol_90 | +0,08 (ATT +0,22, ALA +0,26) |
| minuti_per_presenza | +0,29 | | assist_90 | +0,07 (ALA +0,26) |
| eta | +0,19 | | disciplina, altezza | ≈ 0 |
| difesa_squadra | +0,13 (DC +0,20) | | **fascia_under** | **−0,31** |
| por_gol_subiti | +0,23 (POR) | | por_con_senza | +0,13 (POR) |

Aggregati: Rendimento +0,43, Finale +0,38, Mercato −0,09.

**Cosa emerge**
- **La fiducia dell'allenatore e il pedigree predicono più di gol e assist.** Nella regressione
  standardizzata per ruolo, titolarità e livello di carriera hanno i coefficienti maggiori in ogni
  gruppo. `gol_90` per le punte ha peso 0,35 in config ma coefficiente ≈ 0: a parità di titolarità e
  carriera, i gol in più non danno altri minuti. Attenzione: l'obiettivo misura i minuti, non la
  qualità, quindi questo non dimostra che i gol contino poco per un DS.
- **La fascia under da sola predice meno minuti (−0,31).** Di under in rosa ce ne sono molti, e le
  squadre ne fanno giocare solo quanti ne impone la regola. L'obbligo crea domanda per gli under
  bravi, non per gli under in quanto tali. L'eccezione sono i **portieri** (ρ ≈ 0, coefficiente
  +0,14): in D il portiere under titolare è una scelta tipica per coprire la quota. Infatti la top 20
  dei portieri è piena di classi 2005–2006 titolari.
- **Il Mercato è correlato negativamente con i minuti futuri.** È atteso, perché misura potenziale e
  convenienza, non impiego. Il peso 0,65/0,35 resta una scelta di valore, non un risultato.

**Correzioni suggerite (proposte, non applicate)**
1. Sostituire `fascia_under` (sì/no) con un'interazione "under × titolarità": un under che gioca vale
   molto più di un under qualsiasi. Per i portieri lascerei il peso attuale.
2. Spostare 0,05–0,10 di peso da `gol_90` a `titolarita` e `livello_carriera` per ATT e ALA, se
   l'obiettivo del DS è "chi giocherà". Lo terrei com'è se l'obiettivo è "chi segna".
3. Per i portieri, `por_con_senza` e `por_clean_sheet` aggiungono poco a `por_gol_subiti`: si possono
   ridurre di 0,05 ciascuno.
4. `minuti_per_presenza` ha coefficiente negativo quando la titolarità è già nel modello (sono
   ridondanti). Si può ridurre o togliere.

Il dettaglio per ruolo è in `output/validazione.csv` (scope `metric`, `aggregate`, `regression`,
con il peso attuale accanto al coefficiente).

## Monotonicità: cosa è garantito

- **Ogni metrica e il Finale** non scendono mai a parità del resto se aumentano gol, assist o
  clean sheet, o se diminuiscono cartellini e gol subiti. Ci sono test sul DB di prova e sui casi
  limite.
- **Più minuti** non abbassano mai le metriche di impiego (titolarità, livello di carriera,
  affidabilità, traiettoria, minuti per presenza), anche quando la stagione è divisa tra due
  categorie.
- **Più minuti non sono monotoni per il Finale, per scelta.** Più minuti con gli stessi gol
  abbassano i tassi per 90', e più minuti in una squadra sotto la media del girone aumentano il
  demerito di squadra. È il comportamento voluto dal design, non un errore.

## Ipotesi

- In Serie D il minutaggio deciso dall'allenatore riassume ciò che i dati non vedono.
- Il rendimento della squadra, pesato per i minuti, è un'approssimazione accettabile del contributo
  difensivo individuale.
- Una stagione in C vale di più, ma la relazione è lineare e uguale per tutti i ruoli.
- I contratti con scadenza 30/06/2026 sono liberi nel mercato estivo.

## Limiti

- **Bacino**: 4.343 giocatori, cioè le rose di D 2025/26. Chi è sceso dalla C o arriva da altre
  categorie e non è in queste rose non c'è.
- **Nessun dato per partita**: niente "con e senza" per i giocatori di movimento, niente ingressi e
  uscite dal campo.
- **Rose passate incomplete** (65% dei minuti nel 24/25, 6% nel 14/15): le metriche di squadra delle
  stagioni passate si basano su chi è rimasto in D.
- **I coefficienti di categoria mescolano** il salto di livello e la crescita dei giovani. Per B, A ed
  estero top restano i prior, perché ci sono meno di 30 coppie.
- **Selezione nella verifica**: tutti i giocatori sono in D oggi, quindi non si osserva chi è salito.
- **Il ruolo è uno solo** (quello principale su Transfermarkt), senza polivalenza.
- **Il piede non è usato** (28% mancante).

## Come integrare dati futuri

Ogni nuova fonte richiede un modulo in `scoring/sources/` (che aggiunge tabelle al contesto), uno o
più moduli in `scoring/metrics/` (classe con `@register("tipo")`) e alcune righe in `config.yaml`
(sezione `metrics` e pesi). Il resto non cambia.

| Dato futuro | Metrica da aggiungere |
|---|---|
| Partite e formazioni | Vero "con e senza" per i difensori (GA/90 della squadra con e senza di lui), titolare o subentrato, minuti di ingresso |
| Eventi (tiri, xG, contrasti, duelli aerei) | Metriche individuali difensive e offensive per ruolo |
| Dati GPS e atletici | Volume e intensità (km, sprint), utili per terzini ed esterni |
| Infortuni | Sostituisce l'affidabilità stimata dai minuti |
| Valutazioni scout | Metrica "qualitativa" con peso proprio e confidenza |
| Ingaggio e valore | Asse "costo" e rapporto qualità/prezzo |
| Piede, se completo | Premio per i mancini nei ruoli di sinistra (TER, EST, ALA) |
| Altri campionati | Nuove regole in `competition_rules`; i coefficienti si stimano da soli |

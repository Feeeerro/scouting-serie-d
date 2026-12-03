/* Mercato Serie D — logica dell'interfaccia. Nessuna dipendenza, nessuna rete.
   I preferiti e le note sono salvati nel localStorage del browser (solo su questo computer). */
(function () {
  "use strict";

  const DATA = window.SCOUTING_DATA;
  if (!DATA || !Array.isArray(DATA.giocatori)) {
    document.getElementById("rows").innerHTML =
      '<li class="empty"><strong>Dati non trovati.</strong> Rigenera il file con: python -m scoring web</li>';
    return;
  }
  const PLAYERS = DATA.giocatori;
  const BY_ID = new Map(PLAYERS.map((p) => [p.id, p]));
  const PAGE = 50;
  const STORAGE_KEY = "mercatoSerieD.preferiti.v1";

  // ------------------------------------------------------------------ vocabolario
  const ROLES = [
    ["ALL", "Tutti", "giocatori"],
    ["POR", "Portieri", "portieri"],
    ["DC", "Difensori centrali", "difensori centrali"],
    ["TER", "Terzini", "terzini"],
    ["MED", "Mediani", "mediani"],
    ["CEN", "Centrocampisti", "centrocampisti"],
    ["EST", "Esterni", "esterni"],
    ["TRQ", "Trequartisti", "trequartisti"],
    ["ALA", "Ali", "ali"],
    ["SP", "Seconde punte", "seconde punte"],
    ["ATT", "Punte centrali", "punte centrali"],
    ["GEN", "Altri", "giocatori senza ruolo"],
  ];
  const ROLE_SHORT = {
    POR: "POR",
    DC: "DC",
    TER: "TER",
    MED: "MED",
    CEN: "CEN",
    EST: "EST",
    TRQ: "TRQ",
    ALA: "ALA",
    SP: "SP",
    ATT: "ATT",
    GEN: "—",
  };
  const ROLE_PLURAL = Object.fromEntries(ROLES.map((r) => [r[0], r[2]]));
  const PROFILES = [
    ["all", "Tutti"],
    ["top", "Bravi e appetibili"],
    ["bravo", "Bravi"],
    ["appetibile", "Appetibili"],
  ];
  const PROFILE_BADGE = {
    top: ["badge--top", "i-star", "Bravo e appetibile"],
    bravo: ["badge--bravo", "i-trophy", "Bravo"],
    appetibile: ["badge--appetibile", "i-tag", "Appetibile"],
  };
  // Componenti del modello, spiegate senza gergo statistico.
  const COMP = {
    titolarita: [
      "Quanto gioca",
      "Quanto lo fa giocare l'allenatore (pesa di più se in categorie superiori).",
    ],
    minuti_per_presenza: [
      "Parte dall'inizio",
      "Gioca le partite intere o entra dalla panchina.",
    ],
    gol_90: ["Gol", "Gol segnati in rapporto ai minuti giocati."],
    assist_90: ["Assist", "Assist in rapporto ai minuti giocati."],
    difesa_squadra: [
      "Squadra solida con lui",
      "Quando gioca lui, la sua squadra subisce meno della media del girone.",
    ],
    attacco_squadra: [
      "Squadra che segna con lui",
      "Quando gioca lui, la sua squadra segna più della media del girone.",
    ],
    punti_squadra: [
      "Risultati con lui",
      "Quando gioca lui, la sua squadra fa più punti della media del girone.",
    ],
    disciplina: ["Disciplina", "Pochi cartellini, quindi poche squalifiche."],
    livello_carriera: [
      "Esperienza",
      "Ha giocato con continuità nelle ultime stagioni, anche in categorie superiori.",
    ],
    por_gol_subiti: [
      "Gol subiti",
      "Subisce meno gol della media del suo girone.",
    ],
    por_clean_sheet: ["Porta inviolata", "Partite chiuse senza subire gol."],
    por_con_senza: [
      "Fa la differenza",
      "La squadra subisce di più quando in porta c'è un altro.",
    ],
    eta: [
      "Età",
      "Età rispetto al momento migliore della carriera per il ruolo.",
    ],
    fascia_under: [
      "Regola under",
      "Nato in un'annata che conta come under nel 2026/27.",
    ],
    traiettoria: [
      "In crescita",
      "Il suo spazio in campo è aumentato nelle ultime stagioni.",
    ],
    affidabilita: [
      "Continuità",
      "Gioca con regolarità stagione dopo stagione.",
    ],
    contratto: ["Contratto", "Contratto in scadenza: più facile da prendere."],
    altezza: ["Fisicità", "Altezza rispetto ai pari ruolo."],
  };
  const FIELD_COMPS = [
    "titolarita",
    "minuti_per_presenza",
    "gol_90",
    "assist_90",
    "por_gol_subiti",
    "por_con_senza",
    "por_clean_sheet",
    "difesa_squadra",
    "attacco_squadra",
    "punti_squadra",
    "disciplina",
    "livello_carriera",
  ];
  const MARKET_COMPS = [
    "eta",
    "fascia_under",
    "traiettoria",
    "affidabilita",
    "contratto",
    "altezza",
  ];

  const level = (v) =>
    v >= 80
      ? [5, "Molto alto"]
      : v >= 60
        ? [4, "Alto"]
        : v >= 40
          ? [3, "Nella media"]
          : v >= 20
            ? [2, "Basso"]
            : [1, "Molto basso"];
  const contractText = (v) =>
    ({
      100: "In scadenza a giugno 2026",
      70: "Scadenza non indicata",
      40: "Contratto fino al 2027",
      20: "Contratto lungo",
    })[v] || "—";
  const qualityWord = (pct) =>
    pct >= 90
      ? "Tra i migliori del ruolo"
      : pct >= 70
        ? "Sopra la media del ruolo"
        : pct >= 40
          ? "Nella media del ruolo"
          : "Sotto la media del ruolo";
  const esc = (s) =>
    String(s ?? "").replace(
      /[&<>"']/g,
      (c) =>
        ({
          "&": "&amp;",
          "<": "&lt;",
          ">": "&gt;",
          '"': "&quot;",
          "'": "&#39;",
        })[c],
    );
  const icon = (id) =>
    `<svg class="icon" aria-hidden="true"><use href="#${id}"/></svg>`;
  const fmt = (n) => (n == null ? "—" : Math.round(n).toLocaleString("it-IT"));

  // ------------------------------------------------------------------ preferiti (localStorage)
  const favStore = {
    ok: true,
    data: {},
    load() {
      try {
        this.data = JSON.parse(localStorage.getItem(STORAGE_KEY) || "{}") || {};
      } catch (e) {
        this.ok = false;
        this.data = {};
      }
    },
    save() {
      try {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(this.data));
        return true;
      } catch (e) {
        this.ok = false;
        toast(
          "Impossibile salvare i preferiti: il browser blocca l'archivio locale.",
        );
        return false;
      }
    },
    has(id) {
      return Object.prototype.hasOwnProperty.call(this.data, id);
    },
    toggle(id) {
      if (this.has(id)) delete this.data[id];
      else this.data[id] = { note: "", aggiunto: new Date().toISOString() };
      this.save();
      return this.has(id);
    },
    note(id, text) {
      if (!this.has(id))
        this.data[id] = { note: "", aggiunto: new Date().toISOString() };
      this.data[id].note = text;
      this.save();
    },
    ids() {
      return Object.keys(this.data)
        .map(Number)
        .filter((id) => BY_ID.has(id));
    },
    clear() {
      this.data = {};
      this.save();
    },
  };

  // ------------------------------------------------------------------ stato e URL
  const DEFAULT = {
    view: "all",
    role: "ALL",
    profile: "all",
    q: "",
    girone: "",
    under: false,
    free: false,
    data: false,
    sort: "voto",
  };
  const state = { ...DEFAULT, limit: PAGE };

  function readHash() {
    const h = new URLSearchParams(location.hash.slice(1));
    state.view =
      { preferiti: "fav", "come-funziona": "info" }[h.get("vista")] || "all";
    state.role = ROLES.some((r) => r[0] === h.get("ruolo"))
      ? h.get("ruolo")
      : "ALL";
    state.profile = PROFILES.some((p) => p[0] === h.get("profilo"))
      ? h.get("profilo")
      : "all";
  }
  function writeHash() {
    const h = new URLSearchParams();
    if (state.view === "fav") h.set("vista", "preferiti");
    if (state.view === "info") h.set("vista", "come-funziona");
    if (state.role !== "ALL") h.set("ruolo", state.role);
    if (state.profile !== "all") h.set("profilo", state.profile);
    const s = h.toString();
    history.replaceState(
      null,
      "",
      s ? "#" + s : location.pathname + location.search,
    );
  }

  // ------------------------------------------------------------------ filtri
  function baseFilter(p, ignore) {
    if (state.view === "fav" && !favStore.has(p.id)) return false;
    if (ignore !== "role" && state.role !== "ALL" && p.gruppo !== state.role)
      return false;
    if (
      ignore !== "profile" &&
      state.profile !== "all" &&
      p.profilo !== state.profile
    )
      return false;
    if (state.girone && p.girone !== state.girone) return false;
    if (state.under && !p.under) return false;
    if (state.free && p.componenti.contratto !== 100) return false;
    if (state.data && p.dati === "scarsi") return false;
    if (state.q) {
      const hay = (p.nome + " " + p.squadra)
        .toLowerCase()
        .normalize("NFD")
        .replace(/[̀-ͯ]/g, "");
      if (!hay.includes(state.q)) return false;
    }
    return true;
  }
  const SORTS = {
    voto: (a, b) => b.voto - a.voto,
    qualita: (a, b) => b.qualita - a.qualita,
    appetibilita: (a, b) => b.appetibilita - a.appetibilita,
    giovani: (a, b) => (a.eta ?? 99) - (b.eta ?? 99) || b.voto - a.voto,
  };
  function filtered() {
    return PLAYERS.filter((p) => baseFilter(p)).sort(SORTS[state.sort]);
  }

  // ------------------------------------------------------------------ controlli
  const $ = (id) => document.getElementById(id);

  function buildControls() {
    const gironi = [...new Set(PLAYERS.map((p) => p.girone))]
      .filter((g) => g.startsWith("Girone"))
      .sort();
    $("girone").insertAdjacentHTML(
      "beforeend",
      gironi
        .map((g) => `<option value="${esc(g)}">${esc(g)}</option>`)
        .join(""),
    );
    if (DATA.meta && DATA.meta.under)
      $("under-years").textContent =
        "(classi " + DATA.meta.under.join(", ") + ")";
    if (DATA.meta && DATA.meta.stagione)
      $("brand-sub").textContent =
        `Stagione ${DATA.meta.stagione} · mercato ${DATA.meta.mercato}`;

    const present = new Set(PLAYERS.map((p) => p.gruppo));
    $("roles").insertAdjacentHTML(
      "beforeend",
      ROLES.filter((r) => r[0] === "ALL" || present.has(r[0]))
        .map(
          (r) =>
            `<button type="button" class="chip" data-role="${r[0]}" aria-pressed="false">${r[1]}<small></small></button>`,
        )
        .join(""),
    );
    $("profiles").insertAdjacentHTML(
      "beforeend",
      PROFILES.map(([k, label]) => {
        const ic = k === "all" ? "" : icon(PROFILE_BADGE[k][1]);
        return `<button type="button" class="profile" data-p="${k}" aria-pressed="false">${ic}${label}<span class="count">0</span></button>`;
      }).join(""),
    );

    $("roles").addEventListener("click", (e) => {
      const b = e.target.closest("[data-role]");
      if (!b) return;
      state.role = b.dataset.role;
      state.limit = PAGE;
      render();
    });
    $("profiles").addEventListener("click", (e) => {
      const b = e.target.closest("[data-p]");
      if (!b) return;
      state.profile = b.dataset.p;
      state.limit = PAGE;
      render();
    });
    let t;
    $("q").addEventListener("input", (e) => {
      clearTimeout(t);
      t = setTimeout(() => {
        state.q = e.target.value
          .trim()
          .toLowerCase()
          .normalize("NFD")
          .replace(/[̀-ͯ]/g, "");
        state.limit = PAGE;
        render();
      }, 150);
    });
    $("girone").addEventListener("change", (e) => {
      state.girone = e.target.value;
      state.limit = PAGE;
      render();
    });
    $("sort").addEventListener("change", (e) => {
      state.sort = e.target.value;
      state.limit = PAGE;
      render();
    });
    [
      ["f-under", "under"],
      ["f-free", "free"],
      ["f-data", "data"],
    ].forEach(([id, key]) =>
      $(id).addEventListener("change", (e) => {
        state[key] = e.target.checked;
        state.limit = PAGE;
        render();
      }),
    );
    $("reset").addEventListener("click", () => {
      Object.assign(state, { ...DEFAULT, view: state.view, limit: PAGE });
      $("q").value = "";
      $("girone").value = "";
      $("sort").value = "voto";
      ["f-under", "f-free", "f-data"].forEach((id) => {
        $(id).checked = false;
      });
      render();
    });
    document.querySelector(".views").addEventListener("click", (e) => {
      const b = e.target.closest("[data-view]");
      if (!b) return;
      state.view = b.dataset.view;
      state.limit = PAGE;
      render();
      window.scrollTo(0, 0);
      $(state.view === "info" ? "info" : "lista").focus({
        preventScroll: true,
      });
    });
    $("more").addEventListener("click", () => {
      state.limit += PAGE;
      render();
    });
    $("rows").addEventListener("click", onRowClick);
    $("fav-export").addEventListener("click", exportFavorites);
    $("fav-clear").addEventListener("click", () => {
      const n = favStore.ids().length;
      if (!n) return;
      if (
        confirm(
          `Togliere tutti i ${n} giocatori dai preferiti? Anche le note verranno cancellate.`,
        )
      ) {
        favStore.clear();
        render();
        toast("Preferiti svuotati.");
      }
    });
    window.addEventListener("storage", (e) => {
      if (e.key === STORAGE_KEY) {
        favStore.load();
        render();
      }
    });
  }

  function onRowClick(e) {
    const star = e.target.closest("[data-star]");
    if (star) {
      const id = Number(star.dataset.star);
      toggleFav(id);
      const again = document.querySelector(`[data-star="${id}"]`);
      (again || $("lista")).focus({ preventScroll: true });
      return;
    }
    const open = e.target.closest("[data-open]");
    if (open) openSheet(Number(open.dataset.open));
  }

  function toggleFav(id) {
    const on = favStore.toggle(id);
    const p = BY_ID.get(id);
    toast(
      on
        ? `${p.nome} aggiunto ai preferiti.`
        : `${p.nome} tolto dai preferiti.`,
    );
    render();
    return on;
  }

  // ------------------------------------------------------------------ rendering
  function render() {
    writeHash();
    document.querySelectorAll(".views__btn").forEach((b) => {
      if (b.dataset.view === state.view) b.setAttribute("aria-current", "page");
      else b.removeAttribute("aria-current");
    });
    $("fav-count").textContent = favStore.ids().length;
    $("fav-actions").hidden = state.view !== "fav";
    const info = state.view === "info";
    $("filters").hidden = info;
    $("board").hidden = info;
    $("info").hidden = !info;
    if (info) {
      renderWeights();
      return;
    }

    // conteggi per ruolo e profilo con gli altri filtri attivi
    const roleCounts = {};
    const profCounts = { all: 0, top: 0, bravo: 0, appetibile: 0 };
    for (const p of PLAYERS) {
      if (baseFilter(p, "role"))
        roleCounts[p.gruppo] = (roleCounts[p.gruppo] || 0) + 1;
      if (baseFilter(p, "profile")) {
        profCounts.all++;
        if (p.profilo) profCounts[p.profilo]++;
      }
    }
    roleCounts.ALL = Object.values(roleCounts).reduce((a, b) => a + b, 0);
    document.querySelectorAll("#roles [data-role]").forEach((b) => {
      b.setAttribute("aria-pressed", String(b.dataset.role === state.role));
      b.querySelector("small").textContent = roleCounts[b.dataset.role] || 0;
    });
    document.querySelectorAll("#profiles [data-p]").forEach((b) => {
      b.setAttribute("aria-pressed", String(b.dataset.p === state.profile));
      b.querySelector(".count").textContent = profCounts[b.dataset.p];
    });

    const list = filtered();
    renderList(list);
    renderMap(list);
  }

  function badgeHtml(p) {
    if (!p.profilo) return "";
    const [cls, ic, label] = PROFILE_BADGE[p.profilo];
    return `<span class="badge ${cls}">${icon(ic)}${label}</span>`;
  }
  function tagsHtml(p) {
    const t = [badgeHtml(p)];
    if (p.under)
      t.push(`<span class="badge badge--soft">Under (classe ${p.anno})</span>`);
    if (p.componenti.contratto === 100)
      t.push('<span class="badge badge--soft">In scadenza</span>');
    if (
      p.categoria_top &&
      !["Serie D", "Estero", "Under 17", "Under 18/19"].includes(
        p.categoria_top,
      )
    )
      t.push(
        `<span class="badge badge--soft">Ha giocato in ${esc(p.categoria_top)}</span>`,
      );
    if (p.dati === "scarsi")
      t.push(
        `<span class="badge badge--warn">${icon("i-alert")}Pochi dati</span>`,
      );
    return t.join("");
  }
  function meter(kind, label, value) {
    return `<div class="meter meter--${kind}"><div class="meter__top"><span>${label}</span><b>${Math.round(value)}</b></div>
      <div class="meter__bar"><div class="meter__fill" style="width:${Math.max(2, value)}%"></div></div></div>`;
  }

  function renderList(list) {
    const roleLabel = ROLES.find((r) => r[0] === state.role)[1];
    $("list-title").textContent =
      state.view === "fav"
        ? "I tuoi preferiti"
        : state.role === "ALL"
          ? "Tutti i giocatori"
          : roleLabel;
    $("list-count").textContent =
      list.length === 1
        ? "1 giocatore"
        : `${list.length.toLocaleString("it-IT")} giocatori`;
    const shown = list.slice(0, state.limit);
    $("rows").innerHTML = shown
      .map((p) => {
        const fav = favStore.has(p.id);
        const note =
          fav && favStore.data[p.id].note
            ? `<div class="row__note">${esc(favStore.data[p.id].note)}</div>`
            : "";
        const meta = [
          p.eta != null ? `${Math.floor(p.eta)} anni` : null,
          esc(p.ruolo),
          esc(p.squadra),
          esc(p.girone),
        ]
          .filter(Boolean)
          .join(" · ");
        return `<li class="row">
        <div class="rank" title="Posizione nel ruolo"><b>${p.rank_ruolo}°</b><span>${ROLE_SHORT[p.gruppo] || ""}</span></div>
        <div class="who">
          <button type="button" class="who__name" data-open="${p.id}">${esc(p.nome)}</button>
          <div class="who__meta">${meta}</div>
          <div class="who__tags">${tagsHtml(p)}</div>
        </div>
        <div class="scores">
          <div class="vote"><b>${Math.round(p.voto)}</b><span>VOTO</span></div>
          ${meter("q", "Qualità", p.qualita)}
          ${meter("m", "Appetibilità", p.appetibilita)}
        </div>
        <button type="button" class="star" data-star="${p.id}" aria-pressed="${fav}" aria-label="${fav ? "Togli" : "Aggiungi"} ${esc(p.nome)} ${fav ? "dai" : "ai"} preferiti">${icon("i-star")}</button>
        ${note}
      </li>`;
      })
      .join("");
    $("more").hidden = list.length <= state.limit;
    $("more").textContent =
      `Mostra altri ${Math.min(PAGE, list.length - state.limit)} (di ${list.length - state.limit} rimanenti)`;

    const empty = $("empty");
    if (list.length) {
      empty.hidden = true;
      return;
    }
    empty.hidden = false;
    empty.innerHTML =
      state.view === "fav" && !favStore.ids().length
        ? `${icon("i-star")}<strong>Nessun preferito ancora.</strong><span>Tocca la stella accanto a un giocatore per salvarlo qui, con le tue note.</span>
         <button type="button" class="btn btn--primary" data-goto="all">Vai ai giocatori</button>`
        : `${icon("i-search")}<strong>Nessun giocatore con questi filtri.</strong><span>Prova a togliere qualche filtro.</span>
         <button type="button" class="btn" data-reset>Azzera filtri</button>`;
    const go = empty.querySelector("[data-goto]");
    if (go)
      go.onclick = () => {
        state.view = "all";
        render();
      };
    const rs = empty.querySelector("[data-reset]");
    if (rs) rs.onclick = () => $("reset").click();
  }

  // Mappa: asse verticale = qualità (percentile nel ruolo), orizzontale = appetibilità.
  function renderMap(list) {
    const svg = $("map");
    const P = 34,
      S = 400 - P - 10,
      thrQ = (DATA.meta && DATA.meta.soglia_bravo) || 70,
      thrM = (DATA.meta && DATA.meta.soglia_appetibile) || 70;
    const x = (v) => P + (v / 100) * S,
      y = (v) => 10 + (1 - v / 100) * S;
    const quad = (x0, y0, x1, y1, fill) =>
      `<rect x="${x(x0)}" y="${y(y1)}" width="${x(x1) - x(x0)}" height="${y(y0) - y(y1)}" fill="${fill}"/>`;
    const COLORS = {
      top: "var(--top-dot)",
      bravo: "var(--bravo-dot)",
      appetibile: "var(--app-dot)",
      "": "var(--none-dot)",
    };
    const order = { "": 0, appetibile: 1, bravo: 2, top: 3 };
    const pts = list
      .slice()
      .sort(
        (a, b) =>
          order[a.profilo] - order[b.profilo] ||
          favStore.has(a.id) - favStore.has(b.id),
      );
    const r = pts.length > 1500 ? 2.6 : pts.length > 400 ? 3.4 : 4.5;
    svg.innerHTML = `
      ${quad(0, 0, 100, 100, "#fafbfc")}
      ${quad(thrM, thrQ, 100, 100, "var(--top-tint)")}
      ${quad(0, thrQ, thrM, 100, "var(--bravo-tint)")}
      ${quad(thrM, 0, 100, thrQ, "var(--app-tint)")}
      <line x1="${x(thrM)}" x2="${x(thrM)}" y1="${y(0)}" y2="${y(100)}" stroke="var(--line-strong)" stroke-dasharray="4 4"/>
      <line x1="${x(0)}" x2="${x(100)}" y1="${y(thrQ)}" y2="${y(thrQ)}" stroke="var(--line-strong)" stroke-dasharray="4 4"/>
      <text class="axis" x="${x(50)}" y="398" text-anchor="middle">Appetibilità di mercato →</text>
      <text class="axis" transform="translate(12 ${y(50)}) rotate(-90)" text-anchor="middle">Qualità in campo →</text>
      ${pts
        .map((p) => {
          const fav = favStore.has(p.id);
          return `<circle class="pt" data-open="${p.id}" cx="${x(p.appetibilita_pct).toFixed(1)}" cy="${y(p.qualita_pct).toFixed(1)}" r="${fav ? r + 2 : r}"
          fill="${COLORS[p.profilo]}" fill-opacity="${p.profilo ? 0.85 : 0.55}" ${fav ? 'stroke="var(--ink)" stroke-width="2.5"' : ""}><title>${esc(p.nome)} — ${esc(p.squadra)} (voto ${Math.round(p.voto)})</title></circle>`;
        })
        .join("")}
      <g class="q-labels" aria-hidden="true">
        <text class="q-label" x="${x(99)}" y="${y(97)}" text-anchor="end" fill="var(--top)">BRAVI E APPETIBILI</text>
        <text class="q-label" x="${x(1.5)}" y="${y(97)}" fill="var(--bravo)">BRAVI</text>
        <text class="q-label" x="${x(99)}" y="${y(2)}" text-anchor="end" fill="var(--app)">APPETIBILI</text>
      </g>`;
  }

  // ------------------------------------------------------------------ pagina "Come funziona"
  const PESI = (DATA.meta && DATA.meta.pesi) || {};
  const W_ROLES = ROLES.filter((r) => PESI[r[0]]);
  let wRole = W_ROLES.some((r) => r[0] === "ATT")
    ? "ATT"
    : (W_ROLES[0] || [""])[0];
  const fmtPt = (v) => (Math.round(v * 10) / 10).toLocaleString("it-IT");
  let weightsBuilt = false;

  function buildWeights() {
    $("w-roles").insertAdjacentHTML(
      "beforeend",
      W_ROLES.map(
        (r) =>
          `<button type="button" class="chip" data-wrole="${r[0]}" aria-pressed="false">${r[1]}</button>`,
      ).join(""),
    );
    $("w-roles").addEventListener("click", (e) => {
      const b = e.target.closest("[data-wrole]");
      if (!b) return;
      wRole = b.dataset.wrole;
      renderWeights();
    });
    const all = Object.values(PESI).flatMap((p) => Object.values(p));
    const max = Math.max(...all, 1);
    const cell = (v, kind) =>
      v == null
        ? '<td class="none">–</td>'
        : `<td style="background:${kind === "q" ? "rgba(22,163,74," : "rgba(217,119,6,"}${(0.1 + (0.6 * v) / max).toFixed(2)})">${fmtPt(v)}</td>`;
    const rows = (keys, kind) =>
      keys
        .filter((k) => W_ROLES.some((r) => PESI[r[0]][k] != null))
        .map(
          (k) =>
            `<tr><th scope="row">${COMP[k][0]}</th>${W_ROLES.map((r) => cell(PESI[r[0]][k], kind)).join("")}</tr>`,
        )
        .join("");
    const q = Math.round(((DATA.meta && DATA.meta.peso_qualita) || 0.65) * 100);
    $("w-table").innerHTML =
      `<thead><tr><th scope="col">Voce</th>${W_ROLES.map((r) => `<th scope="col" data-col="${r[0]}" title="${r[1]}">${ROLE_SHORT[r[0]]}</th>`).join("")}</tr></thead>
      <tbody><tr class="sec sec--q"><td colspan="${W_ROLES.length + 1}">Qualità in campo (${q} punti)</td></tr>${rows(FIELD_COMPS, "q")}
      <tr class="sec sec--m"><td colspan="${W_ROLES.length + 1}">Appetibilità di mercato (${100 - q} punti)</td></tr>${rows(MARKET_COMPS, "m")}</tbody>`;
    $("w-qpts").textContent = q;
    $("w-mpts").textContent = 100 - q;
    weightsBuilt = true;
  }

  function renderWeights() {
    if (!W_ROLES.length) return;
    if (!weightsBuilt) buildWeights();
    const P = PESI[wRole];
    document
      .querySelectorAll("#w-roles [data-wrole]")
      .forEach((b) =>
        b.setAttribute("aria-pressed", String(b.dataset.wrole === wRole)),
      );
    document
      .querySelectorAll("#w-table th[data-col]")
      .forEach((th) => th.classList.toggle("is-sel", th.dataset.col === wRole));
    const items = (keys) =>
      keys.filter((k) => P[k] != null).sort((a, b) => P[b] - P[a]);
    const qk = items(FIELD_COMPS),
      mk = items(MARKET_COMPS);
    const tot = (ks) => ks.reduce((a, k) => a + P[k], 0);
    const max = Math.max(...Object.values(P));
    $("w-stack").innerHTML = [
      ...qk.map((k) => [k, "q"]),
      ...mk.map((k) => [k, "m"]),
    ]
      .map(
        ([k, c]) =>
          `<div class="w-seg w-seg--${c}" style="flex:${P[k]}" title="${COMP[k][0]}: ${fmtPt(P[k])} punti">${P[k] >= 9 ? COMP[k][0] : ""}</div>`,
      )
      .join("");
    const rowsHtml = (ks, color, total) =>
      ks
        .map(
          (k) => `<div class="w-row">
        <span class="w-row__name">${COMP[k][0]}</span><span class="w-row__pts">${fmtPt(P[k])} punti</span>
        <div class="w-row__bar"><div class="w-row__fill" style="width:${((P[k] / max) * 100).toFixed(1)}%;background:${color}"></div></div>
        <span class="w-row__desc">${COMP[k][1]} · ${Math.round((P[k] / total) * 100)}% del ramo</span></div>`,
        )
        .join("");
    $("w-q").innerHTML = rowsHtml(qk, "var(--bravo-dot)", tot(qk));
    $("w-m").innerHTML = rowsHtml(mk, "var(--app-dot)", tot(mk));
    const top = [...qk, ...mk].sort((a, b) => P[b] - P[a])[0];
    const role = ROLES.find((r) => r[0] === wRole)[1].toLowerCase();
    const art = { ALA: "le", SP: "le", ATT: "le", EST: "gli" }[wRole] || "i";
    $("w-ex").innerHTML =
      `<strong>Esempio.</strong> Per ${art} ${esc(role)} la voce che pesa di più è "${COMP[top][0]}", che vale fino a ${fmtPt(P[top])} punti.
      Un giocatore che in quella voce è meglio dell'80% dei pari ruolo prende 0,8 × ${fmtPt(P[top])} = ${fmtPt(P[top] * 0.8)} punti.
      Il voto finale è la somma dei punti di tutte le voci.`;
  }

  // ------------------------------------------------------------------ scheda giocatore
  let lastFocus = null,
    lastOpenId = null;
  function compRows(p, keys) {
    return keys
      .filter((k) => k in p.componenti)
      .map((k) => {
        const v = p.componenti[k];
        const [lv, word] = level(v);
        let shown = word;
        if (k === "fascia_under") shown = v === 100 ? "Sì" : "No";
        if (k === "contratto") shown = contractText(v);
        if (k === "eta" && p.eta != null)
          shown = `${Math.floor(p.eta)} anni · ${word.toLowerCase()}`;
        return `<div class="comp">
        <div class="comp__name">${COMP[k][0]}</div>
        <div class="comp__bar" aria-hidden="true"><div class="comp__fill" style="width:${Math.max(2, v)}%"></div></div>
        <div class="comp__word lvl-${k === "fascia_under" ? (v === 100 ? 5 : 3) : lv}">${esc(shown)}</div>
        <div class="comp__desc">${COMP[k][1]}</div>
      </div>`;
      })
      .join("");
  }
  function strengths(p) {
    const skip = new Set(["fascia_under", "contratto", "eta"]);
    const items = Object.entries(p.componenti).filter(
      ([k]) => !skip.has(k) && COMP[k],
    );
    const plus = items
      .filter(([, v]) => v >= 75)
      .sort((a, b) => b[1] - a[1])
      .slice(0, 4)
      .map(([k]) => COMP[k][0]);
    const minus = items
      .filter(([, v]) => v <= 25)
      .sort((a, b) => a[1] - b[1])
      .slice(0, 4)
      .map(([k]) => COMP[k][0]);
    if (p.under) plus.push("Conta come under nel 2026/27");
    if (p.componenti.contratto === 100)
      plus.push("Contratto in scadenza a giugno 2026");
    if (p.dati === "scarsi") minus.unshift("Ha giocato poco: voto incerto");
    return { plus, minus };
  }
  function factsHtml(p) {
    const s = p.stagione;
    if (!s)
      return '<p class="card__sub">Nessuna presenza in campionato di Serie D nel 2025/26.</p>';
    const items = [
      ["Presenze", s.presenze],
      ["Minuti", s.minuti],
    ];
    if ("gol_subiti" in s)
      items.push(
        ["Gol subiti", s.gol_subiti],
        ["Porta inviolata", s.porta_inviolata],
      );
    else items.push(["Gol", s.gol], ["Assist", s.assist]);
    return `<div class="facts">${items.map(([l, v]) => `<div class="fact"><b>${fmt(v)}</b><span>${l}</span></div>`).join("")}</div>`;
  }
  function historyHtml(p) {
    const righe = p.storico || [];
    if (righe.length < 2) return "";
    const corpo = righe
      .map((s, i) => {
        let diff = "";
        if (i > 0) {
          const d = Math.round(s.voto - righe[i - 1].voto);
          diff = d > 0 ? `+${d}` : d < 0 ? `${d}` : "=";
        }
        return `<tr>
        <th scope="row">${esc(s.stagione)}</th>
        <td class="hist__barcell"><div class="hist__bar"><div class="hist__fill" style="width:${Math.max(2, s.voto)}%"></div></div></td>
        <td class="hist__vote">${Math.round(s.voto)}</td>
        <td class="hist__diff">${diff}</td>
        <td class="hist__sub">Qualità ${Math.round(s.qualita)} · Appetibilità ${Math.round(s.appetibilita)}</td>
      </tr>`;
      })
      .join("");
    return `<section class="sh-section"><h3>Voto stagione per stagione</h3>
      <table class="hist"><tbody>${corpo}</tbody></table>
      <p class="card__sub">Il voto che avrebbe avuto alla fine di ogni stagione, con i dati disponibili fino a quel momento. Per le stagioni passate il confronto è solo con i giocatori che oggi sono in Serie D.</p>
    </section>`;
  }
  function openSheet(id) {
    const p = BY_ID.get(id);
    if (!p) return;
    lastFocus = document.activeElement;
    lastOpenId = id;
    const fav = favStore.has(id);
    const { plus, minus } = strengths(p);
    const roleN = `${p.rank_ruolo}° di ${p.n_ruolo} ${ROLE_PLURAL[p.gruppo] || "giocatori"}`;
    const career =
      p.categoria_top && p.categoria_top !== "Serie D"
        ? `Categoria più alta con minutaggio importante: <strong>${esc(p.categoria_top)}</strong> (${esc(p.categoria_top_stagione)}).`
        : "";
    $("sheet-body").innerHTML = `
      <div class="sh-head">
        <div>
          <h2 id="sheet-name">${esc(p.nome)}</h2>
          <p>${esc(p.ruolo)} · ${p.eta != null ? Math.floor(p.eta) + " anni" : "età non indicata"}${p.anno ? " (classe " + p.anno + ")" : ""} · ${esc(p.squadra)} · ${esc(p.girone)}</p>
        </div>
        <button type="button" class="sh-close" data-close aria-label="Chiudi la scheda">${icon("i-x")}</button>
        <div class="tags">${tagsHtml(p)}</div>
      </div>
      <div class="sh-body">
        <div class="sh-kpis">
          <div class="kpi kpi--v"><div class="kpi__label">Voto complessivo</div><div class="kpi__value">${Math.round(p.voto)}<small>/100</small></div><div class="kpi__note">${roleN}</div></div>
          <div class="kpi kpi--q"><div class="kpi__label">Qualità in campo</div><div class="kpi__value">${Math.round(p.qualita)}<small>/100</small></div><div class="kpi__note">${qualityWord(p.qualita_pct)}</div></div>
          <div class="kpi kpi--m"><div class="kpi__label">Appetibilità di mercato</div><div class="kpi__value">${Math.round(p.appetibilita)}<small>/100</small></div><div class="kpi__note">${qualityWord(p.appetibilita_pct)}</div></div>
        </div>

        <section class="sh-section"><h3>Stagione 2025/26 in Serie D</h3>${factsHtml(p)}${career ? `<p class="card__sub" style="margin-top:8px">${career}</p>` : ""}</section>
        ${historyHtml(p)}
        <div class="lists2">
          <section class="sh-section"><h3>Punti di forza</h3>${plus.length ? `<ul class="plist plist--plus">${plus.map((t) => `<li>${esc(t)}</li>`).join("")}</ul>` : '<p class="card__sub">Nessun punto che spicca.</p>'}</section>
          <section class="sh-section"><h3>Da valutare</h3>${minus.length ? `<ul class="plist plist--minus">${minus.map((t) => `<li>${esc(t)}</li>`).join("")}</ul>` : '<p class="card__sub">Nessun punto debole evidente.</p>'}</section>
        </div>

        <section class="sh-section"><h3>In campo</h3><div class="comps">${compRows(p, FIELD_COMPS)}</div></section>
        <section class="sh-section"><h3>Mercato</h3><div class="comps">${compRows(p, MARKET_COMPS)}</div></section>

        <section class="sh-section sh-note">
          <h3><label for="note">Le tue note</label></h3>
          <textarea id="note" placeholder="Es. visto dal vivo il 12/10, ottimo nel gioco aereo…">${esc(fav ? favStore.data[id].note : "")}</textarea>
          <p class="help" id="note-help">${fav ? "Salvate automaticamente su questo computer." : "Scrivere una nota aggiunge il giocatore ai preferiti."}</p>
        </section>

        <div class="sh-actions">
          <button type="button" class="btn ${fav ? "" : "btn--primary"}" data-sheet-star aria-pressed="${fav}">${icon("i-star")} ${fav ? "Togli dai preferiti" : "Aggiungi ai preferiti"}</button>
          <button type="button" class="btn btn--ghost" data-close>Chiudi</button>
        </div>
      </div>`;
    const dlg = $("sheet");
    if (!dlg.open) dlg.showModal();
    dlg.querySelector(".sh-close").focus();

    let t;
    $("note").addEventListener("input", (e) => {
      clearTimeout(t);
      t = setTimeout(() => {
        const text = e.target.value;
        const wasFav = favStore.has(id);
        if (!wasFav && !text.trim()) return;
        favStore.note(id, text);
        $("note-help").textContent = "Salvata su questo computer.";
        if (!wasFav) {
          toast(`${p.nome} aggiunto ai preferiti.`);
          refreshSheetStar(id);
        }
        render();
      }, 400);
    });
    dlg.querySelector("[data-sheet-star]").addEventListener("click", () => {
      toggleFav(id);
      refreshSheetStar(id);
    });
    dlg
      .querySelectorAll("[data-close]")
      .forEach((b) => b.addEventListener("click", () => dlg.close()));
  }
  function refreshSheetStar(id) {
    const b = $("sheet").querySelector("[data-sheet-star]");
    if (!b) return;
    const fav = favStore.has(id);
    b.setAttribute("aria-pressed", String(fav));
    b.className = "btn " + (fav ? "" : "btn--primary");
    b.innerHTML = `${icon("i-star")} ${fav ? "Togli dai preferiti" : "Aggiungi ai preferiti"}`;
    $("note-help").textContent = fav
      ? "Salvate automaticamente su questo computer."
      : "Scrivere una nota aggiunge il giocatore ai preferiti.";
    if (!fav) $("note").value = "";
  }

  // ------------------------------------------------------------------ esportazione preferiti
  function exportFavorites() {
    const ids = favStore.ids();
    if (!ids.length) {
      toast("Nessun preferito da esportare.");
      return;
    }
    const cols = [
      "player_id",
      "Nome",
      "Ruolo",
      "Squadra",
      "Girone",
      "Età",
      "Classe",
      "Voto",
      "Qualità",
      "Appetibilità",
      "Profilo",
      "Posizione nel ruolo",
      "Contratto",
      "Under 2026/27",
      "Note",
      "Aggiunto il",
    ];
    const label = {
      top: "Bravo e appetibile",
      bravo: "Bravo",
      appetibile: "Appetibile",
      "": "",
    };
    const q = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
    const lines = ids
      .map((id) => BY_ID.get(id))
      .sort((a, b) => b.voto - a.voto)
      .map((p) =>
        [
          p.id,
          p.nome,
          p.ruolo,
          p.squadra,
          p.girone,
          p.eta != null ? Math.floor(p.eta) : "",
          p.anno ?? "",
          Math.round(p.voto),
          Math.round(p.qualita),
          Math.round(p.appetibilita),
          label[p.profilo],
          `${p.rank_ruolo}/${p.n_ruolo}`,
          contractText(p.componenti.contratto),
          p.under ? "Sì" : "No",
          favStore.data[p.id].note,
          (favStore.data[p.id].aggiunto || "").slice(0, 10),
        ]
          .map(q)
          .join(";"),
      );
    const blob = new Blob(
      ["﻿" + [cols.map(q).join(";"), ...lines].join("\r\n")],
      { type: "text/csv;charset=utf-8" },
    );
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `preferiti-serie-d-${new Date().toISOString().slice(0, 10)}.csv`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    toast(`Esportati ${ids.length} preferiti.`);
  }

  // ------------------------------------------------------------------ toast
  let toastTimer;
  function toast(msg) {
    const el = $("toast");
    el.textContent = msg;
    el.classList.add("is-on");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove("is-on"), 3200);
  }

  // ------------------------------------------------------------------ avvio
  favStore.load();
  readHash();
  buildControls();
  $("map").addEventListener("click", (e) => {
    const c = e.target.closest("[data-open]");
    if (c) openSheet(Number(c.dataset.open));
  });
  $("sheet").addEventListener("close", () => {
    const target =
      lastFocus && document.contains(lastFocus)
        ? lastFocus
        : document.querySelector(`#rows [data-open="${lastOpenId}"]`) ||
          $("lista");
    target.focus({ preventScroll: true });
  });
  $("sheet").addEventListener("click", (e) => {
    if (e.target === $("sheet")) $("sheet").close();
  });
  $("dt-toggle").addEventListener("click", (e) => {
    const all = [...document.querySelectorAll("#info details.dt")];
    const open = !all.every((d) => d.open);
    all.forEach((d) => {
      d.open = open;
    });
    e.currentTarget.textContent = open
      ? "Chiudi tutte le schede"
      : "Apri tutte le schede";
  });
  window.addEventListener("hashchange", () => {
    readHash();
    state.limit = PAGE;
    render();
  });
  render();
  if (!favStore.ok)
    toast("Attenzione: questo browser non permette di salvare i preferiti.");
})();

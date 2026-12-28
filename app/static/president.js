// Président : seul le serveur connaît les mains adverses et valide les coups.
window.President = (() => {
  let selected = new Set(), dealKey = "", hidden = false, busy = false, hint = new Set(), splashKey = "";
  const crown = `<svg viewBox="0 0 48 48" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m7 16 9 7 8-14 8 14 9-7-5 22H12z"/><path d="M14 43h20"/><circle cx="24" cy="6" r="2"/></svg>`;
  const rulesBack = "reviens avec le même navigateur"; // <store-cut/>
  // <store> const rulesBack = "reviens dans l’app, sur le même téléphone";
  const rules = `<h3>Le premier sans cartes devient Président</h3>
    <p>De <b>3 à 6 joueurs</b>, chacun sur son téléphone. Les 54 cartes sont distribuées, avec deux jokers. Tes cartes restent privées, même pour l'animateur.</p>
    <h3>Jouer plus fort</h3><p>Pose une carte, une paire, un brelan ou un carré. Le suivant doit poser <b>le même nombre de cartes, d'une valeur égale ou supérieure</b>, ou passer.</p>
    <h3>On ne joue pas sur le Président</h3><p>Quand le premier joueur pose ses dernières cartes (il devient Président), le pli est ramassé aussitôt : personne ne joue dessus, et le joueur suivant commence par ce qu'il veut. Sur ceux qui terminent ensuite, on peut encore jouer pareil ou au-dessus.</p>
    <h3>Le 2 ferme le pli</h3><p>Un <b>2</b>, seul, en paire, en brelan ou en carré (jokers compris), ferme le pli aussitôt : celui qui l'a posé rouvre. S'il vient de poser ses dernières cartes, c'est le joueur suivant qui ouvre.</p>
    <h3>Compléter la famille</h3><p>Tu peux poser <b>la même valeur</b> (un valet sur un valet, deux valets sur deux valets). Le joueur suivant doit alors poser un valet : c'est « <b>valet ou rien</b> ». S'il n'en a pas, il le dit (« Pas de valet » : ce n'est pas un vrai passe, il reste dans le pli) et la contrainte tombe : le joueur d'après pose ce qu'il veut, un valet ou plus fort. Quand les <b>quatre cartes</b> de la valeur sont sur le pli (jokers joués comme elle compris), la famille est complète : le pli est ramassé et celui qui l'a complétée rouvre. En double (paire sur paire), celui qui a la paire qui manque peut compléter la famille <b>même si ce n'est pas son tour</b> ; en simple, il faut attendre son tour.</p>
    <p>Du plus faible au plus fort : <b>3, 4, 5, 6, 7, 8, 9, 10, Valet, Dame, Roi, As, 2</b>. Les couleurs ne départagent pas les cartes.</p>
    <h3>Vos jokers</h3><p>Un joker seul vaut un <b>3</b>. Avec d'autres cartes de même valeur, il les duplique : deux Rois et un joker font un brelan de Rois. Deux jokers seuls font une paire de 3. Pas de combinaison de plus de quatre cartes.</p>
    <h3>Conseil et tour sauté</h3><p>À ton tour, le coup conseillé est <b>encadré</b> : la famille complétée, sinon la plus petite valeur qui passe (les 2 et les jokers en dernier). Si rien ne passe, c'est « Passer » qui est encadré. L'animateur peut <b>sauter le tour</b> d'un joueur trop long : il passe pour lui, ou le suivant ouvre le pli à sa place.</p>
    <h3>Passer</h3><p>Si tu passes, tu es <b>hors du pli</b> jusqu'à ce qu'il soit ramassé : ton tour est sauté et tu ne peux plus rien poser, même pour compléter une famille. Quand tous les autres ont passé, le pli est ramassé et tout le monde peut rejouer : la dernière personne à avoir joué ouvre le nouveau pli, ou le joueur suivant si elle a terminé. On ne peut pas passer pour ouvrir un pli.</p>
    <p>La première manche commence chez la personne qui possède le 3 de trèfle. Après les échanges, le Dernier commence. <b>Interdit de finir sur un 2</b> : si ta dernière carte est un 2, tu sors aussitôt et tu seras Dernier. Si quelqu'un avait déjà fini sur un 2, il remonte d'un rang. Finir sur un joker est permis. Pas de révolution.</p>
    <h3>Les places et les échanges</h3><p>Le premier devient Président, le dernier Dernier. À partir de quatre joueurs, il y a aussi un Vice-président et un Vice-dernier.</p>
    <p>À la donne suivante, le Dernier donne ses <b>deux meilleures cartes</b> au Président, qui en choisit deux à lui rendre. Les vice échangent une carte. <b>Les jokers comptent comme des 3</b> pour choisir les meilleures cartes. Les choix restent secrets et tous les échanges se font ensemble.</p>
    <p>Le premier marque autant de points qu'il a d'adversaires, puis un point de moins par place, jusqu'à zéro pour le dernier. Les points s'ajoutent au tableau de la salle.</p>
    <h3>Arrivées et départs</h3><p>Un retardataire attend la prochaine donne. Un joueur qui quitte la manche est classé en dernier et ses cartes sont écartées. Après un changement de joueurs, la prochaine donne commence sans échange. Une simple déconnexion conserve la main : ${rulesBack}.</p>`;

  function card(c, interactive = false, effective = "") {
    const picked = selected.has(c.id), hinted = interactive && hint.has(c.id), tag = interactive ? "button" : "span", isNew = interactive && !!window.PresidentFx?.isFresh(c.id);
    const attr = interactive ? ` type="button" data-pr-card="${esc(c.id)}" aria-pressed="${picked}"` : ` role="img"`;
    const name = c.label + (effective && c.joker ? `, joué comme ${effective}` : "") + (hinted ? ", conseillée" : "");
    return `<${tag}${attr} class="pr-card ${c.red ? "pr-red" : ""} ${c.joker ? "pr-joker" : ""} ${interactive && picked ? "pr-selected" : ""} ${hinted ? "pr-hint" : ""} ${isNew ? "pr-new" : ""}" aria-label="${esc(name)}">
      <span class="pr-card-corner" aria-hidden="true">${c.joker ? "Jkr" : esc(c.rank)}<small>${c.suit || "✦"}</small></span>
      <span class="pr-card-center" aria-hidden="true">${c.joker ? "✦" : c.suit}</span>
      ${interactive && picked ? `<span class="pr-card-check" aria-hidden="true">✓</span>` : ""}
      ${isNew ? `<span class="pr-card-new">Nouvelle</span>` : ""}
      ${c.joker ? `<span class="pr-card-joker" aria-hidden="true">${effective ? "Vaut " + esc(effective) : "Joker"}</span>` : ""}
    </${tag}>`;
  }

  // Coups précédents du pli en cours (4 au plus, du plus récent au plus ancien), sous le dernier coup affiché
  // en grand et en surbrillance. Un nouveau pli repart de zéro.
  function mini(c) {
    return `<span class="pr-mini ${c.red ? "pr-red" : ""}">${c.joker ? "Jkr" : esc(c.rank) + c.suit}</span>`;
  }

  // Table façon poker : moi toujours en bas, les autres répartis autour de l'ovale dans l'ordre du jeu (3 à 6 places).
  function seatSpot(list, p) {
    const meAt = Math.max(0, list.findIndex(s => s.me)), n = list.length;
    const k = (list.indexOf(p) - meAt + n) % n, angle = Math.PI / 2 + (k * 2 * Math.PI) / n;
    return {left: 50 + 41 * Math.cos(angle), top: 50 + 37 * Math.sin(angle)};
  }

  function seatHtml(p, spot) {
    const backs = Math.min(p.count, 5);
    const state = p.departed ? "Parti" : p.dunce ? "Dernier · fini sur un 2" : p.place ? `${p.place}${p.place === 1 ? "er" : "e"}${p.place === 1 ? " · Président" : ""}`
      : p.passed ? "A passé" : p.turn ? "Joue" : (p.role || "");
    return `<div class="pr-seat ${p.turn ? "pr-turn" : ""} ${p.me ? "pr-is-me" : ""} ${p.passed ? "pr-has-passed" : ""} ${p.place || p.dunce ? "pr-is-out" : ""}"
        data-key="seat-${esc(p.pid)}" style="left:${spot.left.toFixed(1)}%;top:${spot.top.toFixed(1)}%">
      <span class="pr-avatar" aria-hidden="true">${p.place === 1 ? "👑" : esc((p.name || "?").replace(/^[^\p{L}\p{N}]+/u, "").slice(0, 1).toUpperCase() || "?")}</span>
      <span class="pr-seat-name">${esc(p.name)}${p.me ? " · toi" : ""}</span>
      ${p.count && !p.place && !p.dunce ? `<span class="pr-backs" aria-label="${p.count} cartes">${"<i></i>".repeat(backs)}<b>${p.count}</b></span>` : ""}
      ${state ? `<small>${esc(state)}</small>` : ""}</div>`;
  }

  function trailHtml(v) {
    const list = v.pile ? v.trail.slice(0, -1).reverse() : [];
    if (!list.length) return "";
    return `<ol class="pr-trail" aria-label="Coups précédents de ce pli">${list.map((t) => `<li class="pr-trail-item">
        <b>${esc(t.name)}</b><span class="pr-minis">${t.cards.map(mini).join("")}</span></li>`).join("")}</ol>`;
  }

  function decision(g) {
    const v = g.president, cards = v.hand.filter(c => selected.has(c.id)), x = v.exchange;
    if (g.phase === "exchange") {
      if (!x.count || x.sent) return {ok: false, text: "En attente des autres échanges…"};
      return {ok: cards.length === x.count, text: `Choisis ${x.count} carte${x.count > 1 ? "s" : ""} à donner à ${x.to}.`};
    }
    if (v.seats.some(p => p.me && p.passed)) return {ok: false, text: "Tu as passé : tu rejoueras au prochain pli."};
    if (!cards.length && v.hint?.pass) return {ok: false, text: `Aucune carte ne passe : ${v.pile.locked ? `dis « Pas de ${v.pile.rank} »` : "passe ton tour"}.`};
    if (!cards.length && v.hint?.cards) return {ok: false, text: `Conseil : les cartes encadrées. À battre : ${v.pile.cards.length} carte${v.pile.cards.length > 1 ? "s" : ""} de valeur ${v.pile.rank}.`};
    if (!cards.length) return {ok: false, text: v.pile ? `À battre : ${v.pile.cards.length} carte${v.pile.cards.length > 1 ? "s" : ""} de valeur ${v.pile.rank}.` : "Choisis une carte ou plusieurs cartes de même valeur."};
    const values = [...new Set(cards.filter(c => !c.joker).map(c => c.value))], value = values[0] ?? 0;
    if (values.length > 1) return {ok: false, text: "Choisis une seule valeur ; les jokers peuvent la compléter."};
    if (v.pile && cards.length !== v.pile.cards.length) return {ok: false, text: `Il faut exactement ${v.pile.cards.length} carte${v.pile.cards.length > 1 ? "s" : ""}.`};
    const same = !!v.pile && value === v.pile.value, completes = same && v.pile.family + cards.length >= 4;
    if (v.pile?.locked && !same) return {ok: false, text: `${v.pile.rank} ou rien : pose la même valeur, ou passe.`};
    if (v.pile && !same && value < v.pile.value) return {ok: false, text: `Choisis une valeur égale ou supérieure à ${v.pile.rank}, ou passe.`};
    if (!v.my_turn && !(completes && cards.length === 2)) return {ok: false, text: same && cards.length === 2 ? `Hors tour, tu ne peux poser que si ça complète la famille de ${v.pile.rank}.` : "Attends ton tour."};
    if (completes) return {ok: true, out: !v.my_turn, text: `Tu complètes la famille de ${v.pile.rank} : le pli est pour toi !`};
    if (value === 12 && cards.length === v.hand.length) return {ok: true, text: "Attention : finir sur un 2 est interdit, tu seras Dernier."};
    if (value === 12) return {ok: true, text: `${cards.length > 1 ? `${cards.length} × 2` : "Un 2"} : tu fermes le pli et tu rouvres.`};
    return {ok: true, text: `${["", "Une carte", "Une paire", "Un brelan", "Un carré"][cards.length]} de ${["3", "4", "5", "6", "7", "8", "9", "10", "Valets", "Dames", "Rois", "As", "2"][value]}.`};
  }

  function html(g) {
    window.PresidentFx?.snapshot();
    const v = g.president, key = `${g.id}:${g.round}`;
    if (dealKey !== key) { dealKey = key; selected.clear(); hidden = false; }
    selected = new Set([...selected].filter(id => v.hand.some(c => c.id === id)));
    hint = new Set(v.hint?.cards || []);
    const join = !g.me && g.players.length < 6 ? `<button type="button" class="secondary" data-gact="join">${g.phase === "lobby" || g.phase === "end" ? "Prendre place" : "Rejoindre à la prochaine donne"}</button>` : "";
    if (g.phase === "lobby") return `<section class="pr-lobby">
      <h2>La présidence se joue aux cartes.</h2><p>Vide ta main avant les autres. À la prochaine donne, les places changent les cartes.</p>
      <div class="pr-rule-note"><b>Votre variante</b><span>54 cartes. Un joker seul vaut un 3 ; accompagné, il duplique une carte.</span></div>
      ${v.notice ? `<p class="pr-note" role="status">${esc(v.notice)}</p>` : ""}
      <p class="pr-ready">${g.players.length < 3 ? `Encore ${3 - g.players.length} joueur${g.players.length < 2 ? "s" : ""} pour distribuer.` : `${g.players.length} joueurs prêts. Chacun garde sa main sur son téléphone.`}</p>
      ${g.is_host ? `<button type="button" class="pr-primary" data-gact="start" ${g.players.length < 3 ? "disabled" : ""}>Distribuer les 54 cartes</button>` : `<p class="pr-note">${esc(g.host_name)} distribuera les cartes.</p>`}${join}</section>`;

    if (g.phase === "end") return `<section class="pr-finish">
      <div class="pr-crown" aria-hidden="true">${crown}</div><h2>${esc(v.ranking[0]?.name || "Manche terminée")}</h2>
      <p class="pr-winner-label">Président de la manche ${g.round}</p>
      <ol class="pr-ranking">${v.ranking.map(r => `<li class="${r.me ? "pr-is-me" : ""}"><span class="pr-place">${r.place}</span><span><b>${esc(r.name)}${r.me ? " (toi)" : ""}</b><small>${esc(r.role)}${r.departed ? " · abandon" : ""}</small></span><strong>${r.points}<small>pts</small></strong></li>`).join("")}</ol>
      <p class="pr-note">Points cumulés. Les échanges commencent à la prochaine distribution si les joueurs restent les mêmes.</p>
      ${g.is_host ? `<button type="button" class="pr-primary" data-gact="next" ${g.players.length < 3 ? "disabled" : ""}>${g.players.length < 3 ? "En attente de 3 joueurs" : "Distribuer la manche suivante"}</button>` : `<p class="pr-note">${esc(g.host_name)} peut lancer la prochaine manche.</p>`}${join}</section>`;

    const x = v.exchange, canChoose = g.phase === "play" || (x?.count && !x.sent);
    const turn = v.seats.find(p => p.pid === v.turn);
    const title = x ? "Les cartes changent de mains" : v.my_turn ? "À toi de jouer" : `Au tour de ${turn?.name || "…"}`;
    const mine = v.seats.find(p => p.me), d = decision(g);
    const skip = g.is_host && g.phase === "play" && turn && !v.my_turn ? `<button type="button" class="pr-skip" data-pr="skip" data-name="${esc(turn.name)}" ${busy ? "disabled" : ""}>⏭ Sauter le tour de ${esc(turn.name)}</button>` : "";
    const waiting = !!g.me?.waiting;
    const status = waiting ? "Tu prendras place à la prochaine donne." : mine?.dunce ? "Tu as fini sur un 2 : tu seras Dernier." : mine?.place ? `Tu as terminé à la place ${mine.place}.` : !g.me ? "Tu regardes la partie. Les mains restent privées." : "";
    const seats = v.seats.map((p, i) => seatHtml(p, seatSpot(v.seats, p))).join("");
    const table = x ? `<div class="pr-exchange">
      <p>${x.count ? x.sent ? `${x.automatic ? "Tes meilleures cartes sont réservées" : "Ton choix est enregistré"} pour <b>${esc(x.to)}</b>.` : `Tu donnes <b>${x.count} carte${x.count > 1 ? "s" : ""}</b> à <b>${esc(x.to)}</b>. Choisis avant de recevoir.` : "Ta place ne demande aucun échange."}</p>
      ${x.cards.length ? `<div class="pr-pile">${x.cards.map(c => card(c)).join("")}</div>` : ""}
      <p class="pr-note" role="status">En attente de ${x.pending.map(esc).join(", ")}.</p></div>`
      : `<div class="pr-table" data-key="pile-${g.round}-${v.trick}">
          <p class="pr-table-caption">${v.pile ? `<span class="pr-last-tag">Dernier coup</span> ${esc(v.pile.name)} a posé` : `Pli ${v.trick} · table libre`}</p>
          <div class="pr-pile ${v.pile ? "pr-latest" : ""}">${v.pile ? v.pile.cards.map(c => card(c, false, v.pile.rank)).join("") : `<span class="pr-empty-pile" aria-hidden="true">♣</span>`}</div>
          <p class="pr-note">${v.pile ? `${v.pile.cards.length} carte${v.pile.cards.length > 1 ? "s" : ""} de valeur ${esc(v.pile.rank)}` : "Une nouvelle combinaison peut ouvrir le pli."}</p>
          ${v.pile?.locked ? `<p class="pr-family" role="status"><b>${esc(v.pile.rank)} ou rien</b> · famille ${v.pile.family}/4</p>` : ""}</div>`;
    const hand = v.hand.length && !waiting && !mine?.place ? `<section class="pr-hand-section">
      <div class="pr-hand-heading"><h3>Ta main <span>${v.hand.length}</span></h3><button type="button" class="pr-privacy" data-pr="privacy" aria-pressed="${hidden}">${hidden ? "Voir mes cartes" : "Masquer"}</button></div>
      ${hidden ? `<div class="pr-hidden-hand"><span aria-hidden="true">${crown}</span><p>Tes cartes sont masquées.</p><button type="button" class="secondary" data-pr="privacy">Voir mes cartes</button></div>` : `<div class="pr-hand" role="group" aria-label="Cartes de ta main">${v.hand.map(c => card(c, !!canChoose)).join("")}</div>`}
    </section>` : "";
    const controls = !status && g.me && canChoose ? `<div class="pr-controls ${v.my_turn ? "pr-controls-turn" : ""}">
      ${x ? "" : `<div class="pr-turn-banner"><span aria-hidden="true">${v.my_turn ? "🔔 À toi de jouer !" : `Au tour de ${esc(turn?.name || "…")}`}</span>${skip}</div>`}
      <p class="pr-selection-note" role="status">${hidden ? "Affiche tes cartes pour choisir." : esc(d.text)}</p>
      <div class="pr-action-row"><button type="button" class="pr-primary" data-pr="${x ? "exchange" : "play"}" ${busy || hidden || !d.ok || (!x && !v.my_turn && !d.out) ? "disabled" : ""}>${busy ? "Envoi…" : x ? `Donner ${x.count} carte${x.count > 1 ? "s" : ""}` : selected.size ? `Jouer ${selected.size} carte${selected.size > 1 ? "s" : ""}` : "Jouer"}</button>
      ${!x ? `<button type="button" class="secondary ${v.hint?.pass && !selected.size ? "pr-hint" : ""}" data-pr="pass" ${busy || !v.my_turn || !v.pile || selected.size ? "disabled" : ""}>${v.pile?.locked ? `Pas de ${esc(v.pile.rank)}` : "Passer"}</button>` : ""}
      ${selected.size ? `<button type="button" class="pr-reset" data-pr="clear" aria-label="Annuler la sélection">Effacer</button>` : ""}</div>
    </div>` : "";
    return `<section class="pr-game"><h2 class="pr-turn-title ${v.my_turn ? "pr-your-turn" : ""}" aria-live="polite">${esc(title)}</h2>
      <div class="pr-felt" aria-label="Autour de la table">${seats}<div class="pr-felt-center">${table}</div></div>${x ? "" : trailHtml(v)}
      ${status ? `<p class="pr-status" role="status">${esc(status)}</p>` : ""}${hand}${controls}
      ${controls ? "" : skip}${!x && v.notice ? `<p class="pr-notice">${esc(v.notice)}</p>` : ""}${join}</section>`;
  }

  document.addEventListener("click", async ev => {
    const b = ev.target.closest("[data-pr], [data-pr-card]");
    if (!b || game?.type !== "president" || busy) return;
    if (b.dataset.prCard) {
      const id = b.dataset.prCard, limit = game.phase === "exchange" ? game.president.exchange.count : 4;
      if (selected.has(id)) selected.delete(id);
      else if (selected.size < limit) selected.add(id);
      else { toast(`Choisis au maximum ${limit} cartes`, "err"); return; }
      haptic(20); renderGame(game); return;
    }
    const action = b.dataset.pr;
    if (action === "privacy") { hidden = !hidden; renderGame(game); return; }
    if (action === "clear") { selected.clear(); renderGame(game); return; }
    const code = myGame, v = game.president;
    if (action === "skip" && !confirm(`Sauter le tour de ${b.dataset.name} ? Il passe pour ce pli (ou le suivant ouvre à sa place).`)) return;
    if (action === "pass") selected.clear();
    if (action === "play") window.PresidentFx?.launch([...selected]);
    busy = true; renderGame(game);
    try {
      await gameAction({play: "prplay", pass: "prpass", exchange: "prexchange", skip: "prskip"}[action],
        {values: [...selected], guess: action === "exchange" ? v.exchange.token : v.token});
    } finally {
      busy = false;
      if (myGame === code && game?.type === "president") renderGame(game);
    }
  });
  // Animations : app/static/president-fx.js (chargé après ce fichier).
  // « À toi ! » en plein écran, une fois par tour (le rendu se refait chaque seconde).
  function splash(g) {
    const v = g.president, k = v?.my_turn ? `${g.id}:${v.token}` : "";
    if (k && k !== splashKey && !document.querySelector(".pr-splash")) {
      const el = document.createElement("div");
      el.className = "pr-splash"; el.setAttribute("role", "status"); el.textContent = "À toi de jouer !";
      el.addEventListener("animationend", () => el.remove()); setTimeout(() => el.remove(), 2000);
      document.body.append(el);
    }
    splashKey = k;
  }
  return {html, rules, crown, cardHtml: (c) => card(c), after: (g) => { splash(g); window.PresidentFx?.after(g); }};
})();

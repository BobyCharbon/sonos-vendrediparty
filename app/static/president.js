// Président : seul le serveur connaît les mains adverses et valide les coups.
window.President = (() => {
  let selected = new Set(), dealKey = "", hidden = false, busy = false, hint = new Set(), wake = null, waking = false, aheadWant = null, aheadSending = false, outKey = "", autoPick = false;
  const NAMES = ["3", "4", "5", "6", "7", "8", "9", "10", "Valet", "Dame", "Roi", "As", "2"];
  const de = (w) => (/^[AEIOUYÉÈÊÀÂÎ]/i.test(w) ? "d'" : "de ") + w, cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
  // « un Valet », « une Dame », « une paire de Rois », « un brelan d'As » (même texte que president.py › _combo).
  const combo = (value, n) => n === 1 ? (value === 9 ? "une " : "un ") + NAMES[value]
    : `${["", "", "une paire", "un brelan", "un carré"][n]} ${de(NAMES[value] + (value >= 8 && value <= 10 ? "s" : ""))}`;
  const FR = {J: "V", Q: "D", K: "R"}, face = (r) => FR[r] || r;
  // Au centre du tapis, en court : « un Roi », « deux Rois », « trois 3 ».
  // Le coup en toutes lettres, pour le bouton et « Prêt pour ton tour » : « une paire de 2 », « un As », « deux jokers »
  // (jamais « 2 2 ») ; null si les cartes ne vont pas ensemble.
  const playName = (picks) => {
    const values = [...new Set(picks.filter(c => !c.joker).map(c => c.value))];
    if (!picks.length || values.length > 1 || picks.length > 4) return null;
    return values.length ? combo(values[0], picks.length) : picks.length > 1 ? "deux jokers" : "un joker";
  };
  const short = (value, n) => n === 1 ? combo(value, 1) : `${["", "", "deux", "trois", "quatre"][n]} ${NAMES[value]}${value >= 8 && value <= 10 ? "s" : ""}`;
  const crown = `<svg viewBox="0 0 48 48" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m7 16 9 7 8-14 8 14 9-7-5 22H12z"/><path d="M14 43h20"/><circle cx="24" cy="6" r="2"/></svg>`;
  const rulesBack = "reviens avec le même navigateur"; // <store-cut/>
  // <store> const rulesBack = "reviens dans l’app, sur le même téléphone";
  const rules = `<h3>Le premier sans cartes devient Président</h3>
    <p>De <b>3 à 6 joueurs</b>, chacun sur son téléphone. Les 54 cartes sont distribuées, avec deux jokers. Tes cartes restent privées, même pour l'animateur.</p>
    <h3>Jouer plus fort</h3><p>Pose une carte, une paire, un brelan ou un carré. Le suivant doit poser <b>le même nombre de cartes, d'une valeur égale ou supérieure</b>, ou passer. Un <b>carré</b> posé d'un coup ferme le pli aussitôt : personne ne joue dessus, et celui qui l'a posé rouvre (le suivant, s'il vient de finir).</p>
    <h3>On ne joue pas sur le Président</h3><p>Quand le premier joueur pose ses dernières cartes (il devient Président), le pli est ramassé aussitôt : personne ne joue dessus, et le joueur suivant commence par ce qu'il veut. Sur ceux qui terminent ensuite, on peut encore jouer pareil ou au-dessus.</p>
    <h3>Le 2 ferme le pli</h3><p>Un <b>2</b>, seul, en paire, en brelan ou en carré (jokers compris), ferme le pli aussitôt : celui qui l'a posé rouvre. S'il vient de poser ses dernières cartes, c'est le joueur suivant qui ouvre.</p>
    <h3>Compléter la famille</h3><p>Tu peux poser <b>la même valeur</b> (un valet sur un valet, deux valets sur deux valets). Le joueur suivant doit alors poser un valet : c'est « <b>valet ou rien</b> ». S'il n'en a pas (ou ne veut pas en poser), il dit « Pas de valet » : ce n'est pas un vrai passe, il reste dans le pli, et la contrainte tombe : le joueur d'après pose ce qu'il veut, un valet ou plus fort. Même un 2 ne coupe pas un « … ou rien ». Si plus personne ne peut jouer derrière, celui qui a posé le dernier valet ramasse le pli (on ne joue jamais sur son propre coup). Quand les <b>quatre cartes</b> de la valeur sont sur le pli (jokers joués comme elle compris), la famille est complète : le pli est ramassé et celui qui l'a complétée rouvre (le suivant, s'il vient de finir). En double (paire sur paire), celui qui a la paire qui manque peut compléter la famille <b>même si ce n'est pas son tour</b> (elle est encadrée chez lui) ; en simple, il faut attendre son tour.</p>
    <p>Du plus faible au plus fort : <b>3, 4, 5, 6, 7, 8, 9, 10, Valet, Dame, Roi, As, 2</b>. Les couleurs ne départagent pas les cartes.</p>
    <h3>Vos jokers</h3><p>Un joker seul vaut un <b>3</b>. Avec d'autres cartes de même valeur, il les duplique : deux Rois et un joker font un brelan de Rois. Deux jokers seuls font une paire de 3. Pas de combinaison de plus de quatre cartes.</p>
    <h3>Conseil et tour sauté</h3><p>À ton tour, le coup conseillé est <b>encadré</b> (★) : la famille complétée, sinon la plus petite valeur qui passe sans casser une paire (les 2 et les jokers en dernier, jamais un coup qui ne te laisserait que des 2). Si rien ne passe, c'est « Passer » qui est encadré. Quand tu ouvres un pli, tout est permis : le conseil propose tes plus petites cartes, ou <b>tes 2 d'abord</b> s'il ne te resterait sinon que des 2. À l'échange, il propose tes plus petites cartes (garde tes jokers et tes 2). L'animateur peut <b>sauter le tour</b> d'un joueur trop long : il passe pour lui (ou dit « Pas de … » sous un « … ou rien », sans quitter le pli) ; s'il devait ouvrir, le suivant ouvre à sa place.</p>
    <h3>Passer</h3><p>Si tu passes, tu es <b>hors du pli</b> jusqu'à ce qu'il soit ramassé : ton tour est sauté et tu ne peux plus rien poser, même pour compléter une famille. Quand tous les autres ont passé, le pli est ramassé et tout le monde peut rejouer : la dernière personne à avoir joué ouvre le nouveau pli, ou le joueur suivant si elle a terminé. On ne peut pas passer pour ouvrir un pli.</p>
    <h3>Passer en avance</h3><p>Ce n'est pas ton tour et tu ne joueras pas sur ce pli ? Coche « <b>Passer en avance</b> » : la case devient verte, « Je passe dès que c'est à moi », et tu passes tout seul quand la main t'arrive (sous un « … ou rien », « Pas de … » est dit pour toi et la case reste cochée : tu passes au tour suivant du pli). « Annuler » te fait changer d'avis. Ça ne vaut que pour le pli en cours ; toucher une carte le décoche, et il tombe quand la paire qui complète une famille t'arrive (pour que tu la voies).</p>
    <h3>Préparer ses cartes</h3><p>Tu peux toucher tes cartes avant ton tour : « <b>Prêt pour ton tour</b> » les garde choisies jusqu'à ce que la main t'arrive, il ne reste qu'à poser (« Effacer » pour recommencer). Hors tour, seule la paire qui complète une famille se pose tout de suite (jamais sur ton propre coup) : un bandeau vert te prévient et elle est déjà choisie.</p>
    <p>La première manche commence chez la personne qui possède le 3 de trèfle. Après les échanges, le Dernier commence. <b>Interdit de finir sur un 2</b> : si ta dernière carte est un 2, tu sors aussitôt et tu seras classé en bas (Dernier, ou juste au-dessus des abandons). Si quelqu'un avait déjà fini sur un 2, il remonte d'un rang. Un joker posé avec des 2 compte comme un 2 ; finir sur un joker seul est permis. Pas de révolution.</p>
    <h3>Les places et les échanges</h3><p>Le premier devient Président, le dernier Dernier. À partir de quatre joueurs, il y a aussi un Vice-président et un Vice-dernier.</p>
    <p>À la donne suivante, le Dernier donne ses <b>deux meilleures cartes</b> au Président, qui choisit, sans les voir, deux de ses cartes à lui donner. Le Vice-dernier donne sa meilleure carte, le Vice-président en choisit une. <b>Les jokers comptent comme des 3</b> pour choisir les meilleures cartes. Les choix restent secrets et tous les échanges se font ensemble.</p>
    <p>Le premier marque autant de points qu'il a d'adversaires, puis un point de moins par place, jusqu'à zéro pour le dernier. Les points s'ajoutent au tableau de la salle.</p>
    <h3>Arrivées et départs</h3><p>Besoin de t'absenter ? ☰ › « <b>Je me lève</b> » : tu gardes ta place et tes cartes, le jeu passe pour toi (et donne tes plus petites cartes à l'échange) jusqu'à « Je reviens » ; l'animateur peut aussi lever un joueur parti en laissant son téléphone. Un retardataire attend la prochaine donne. Un joueur qui quitte la manche avant d'avoir fini est classé en dernier, sans points, et ses cartes sont écartées. Après un changement de joueurs, la prochaine donne commence sans échange. Une simple déconnexion conserve la main : ${rulesBack}.</p>`;

  // Sur le pli, les points sont dessinés à droite de l'index. Le coin reste visible
  // quand plusieurs cartes se recouvrent. La main compacte conserve un seul symbole.
  const suits = {
    "♥": "M0 5C-11-3-3-8 0-3 3-8 11-3 0 5Z",
    "♦": "M0-6 4.5 0 0 6-4.5 0Z",
    "♣": "M-1 0C-8-7 8-7 1 0 8-4 6 6 1 3L2 6H-2L-1 3C-6 6-8-4-1 0Z",
    "♠": "M0-6C11 2 3 6 .8 3L2 6H-2L-.8 3C-3 6-11 2 0-6Z",
  };
  function points(c) {
    const n = Number(c.rank), path = suits[c.suit];
    if (!path || !(n >= 2 && n <= 10)) return "";
    const marks = [], pair = y => { marks.push([7,y], [25,y]); };
    if (n <= 3) marks.push([16,8], [16,64]);
    else {
      pair(8); pair(64);
      if (n >= 9) { pair(27); pair(45); }
      else if (n >= 6) pair(36);
    }
    if ([3,5,9].includes(n)) marks.push([16,36]);
    if (n === 7 || n === 8) marks.push([16,22]);
    if (n === 8) marks.push([16,50]);
    if (n === 10) marks.push([16,17], [16,55]);
    return `<svg class="pr-pips" data-count="${n}" aria-hidden="true" fill="currentColor" viewBox="0 0 32 72">${marks.map(([x,y]) =>
      `<path transform="translate(${x} ${y}) rotate(${y > 36 ? 180 : 0})" d="${path}"/>`).join("")}</svg>`;
  }

  function card(c, interactive = false, effective = "", given = "", lastRow = false, extra = "") {
    const picked = selected.has(c.id), hinted = interactive && hint.has(c.id), tag = interactive ? "button" : "span", isNew = interactive && !!window.PresidentFx?.isFresh(c.id);
    const attr = interactive ? ` type="button" data-pr-card="${esc(c.id)}" aria-pressed="${picked}"` : ` role="img"`;
    const art = effective && !c.joker ? points(c) : "";
    const name = c.label + (effective && c.joker ? `, joué comme ${effective}` : "") + (hinted ? ", conseillée" : "") + (isNew ? ", nouvelle" : "");
    return `<${tag}${attr} class="pr-card ${["J","Q","K"].includes(c.rank) ? "pr-court" : ""} ${c.red ? "pr-red" : ""} ${c.joker ? "pr-joker" : ""} ${interactive && picked ? "pr-selected" : ""} ${hinted ? "pr-hint" : ""} ${isNew ? "pr-new" : ""} ${given ? "pr-given" : ""} ${lastRow ? "pr-last-row" : ""} ${extra}" aria-label="${esc(name + (given ? `, donnée à ${given}` : ""))}">
      <span class="pr-card-corner" aria-hidden="true">${c.joker ? "Jkr" : esc(face(c.rank))}<small>${c.suit || "✦"}</small></span>
      ${art || `<span class="pr-card-center" aria-hidden="true">${c.joker ? "✦" : c.suit}</span>`}
      ${interactive && picked ? `<span class="pr-card-check" aria-hidden="true">✓</span>` : ""}
      ${isNew ? `<span class="pr-card-new" aria-hidden="true"></span>` : ""}${given ? `<span class="pr-card-given" aria-hidden="true">→</span>` : ""}
      ${c.joker ? `<span class="pr-card-joker" aria-hidden="true">${effective ? "Vaut " + esc(effective) : "Joker"}</span>` : ""}
    </${tag}>`;
  }

  // Table façon poker : moi toujours en bas, les autres répartis autour de l'ovale dans l'ordre du jeu (3 à 6 places).
  function seatSpot(list, p) {
    const meAt = list.findIndex(s => s.me), n = list.length;
    if (p.me) return {left: 50, top: 100};
    const others = meAt < 0 ? n : n - 1, k = (list.indexOf(p) - Math.max(0, meAt) + n) % n - (meAt < 0 ? 0 : 1);
    const [from, span] = others >= 4 ? [180, 180] : [192, 156];  // table pleine : jusqu'aux bords, places plus espacées
    const a = (others === 1 ? 270 : from + span * k / (others - 1)) * Math.PI / 180;
    // 6 joueurs : les places des deux côtés descendent, pour laisser de l'air sous leurs voisins du haut.
    return {left: 50 + 40 * Math.cos(a), top: 54 + 40 * Math.sin(a) + (others >= 5 && Math.abs(Math.sin(a)) < .1 ? 18 : 0)};
  }

  // Ce que chacun a fait dans le pli en cours (seats[].did) : ses cartes en miniature, « Passe » ou « Pas de … ».
  // Jamais le contenu d'une main : seulement ce qui est déjà sur la table.
  function didHtml(p, last) {
    const d = p.did;
    if (!d) return "";
    if (d.kind === "pass") return `<span class="pr-did pr-did-pass" data-key="did-${esc(p.pid)}-pass">Passe</span>`;
    if (d.kind === "lack") return `<span class="pr-did pr-did-lack" data-key="did-${esc(p.pid)}-lack">Pas ${esc(de(d.label))}</span>`;
    const sig = d.cards.map(c => c.id).join("_");
    return `<span class="pr-did pr-did-play ${last ? "pr-did-last" : ""} ${d.cards.length > 2 ? "pr-did-tight" : ""}" data-key="did-${esc(p.pid)}-${esc(sig)}"
      role="img" aria-label="a posé ${esc(d.cards.map(c => c.label).join(", "))}">${d.cards.map(c => `<i class="${c.red ? "pr-red" : ""}">${c.joker ? "★" : esc(face(c.rank))}<b>${c.joker ? "" : c.suit}</b></i>`).join("")}</span>`;
  }

  // Temps de réflexion (demande du 30.12) : doux, jamais punitif. Rien les 10 premières secondes, puis un anneau doré
  // qui se remplit en 10 s autour de l'avatar et les secondes sur l'avatar ; jamais de rouge. Ce qu'il a déjà posé reste.
  const THINK_FROM = 10, THINK_FULL = 10;
  // La page n'est redessinée qu'à un changement de la table : l'horloge part du turn_secs du serveur (recalée à chaque
  // réponse, jamais en arrière pour le même joueur) et la page se redessine chaque seconde passé 14 s.
  let thinkPid = "", thinkT0 = 0, thinkSeen = null;
  function thinkSecs(g) {
    const v = g.president;
    if (g !== thinkSeen) {
      thinkSeen = g;
      const t0 = Date.now() - (v.turn_secs || 0) * 1000;
      const k = `${v.turn}:${v.trick}`;  // le même joueur qui rouvre un pli repart de zéro
      // Même joueur : jamais en arrière à 2 s près (lectures décalées), sinon la valeur du serveur (pause reprise,
      // même joueur qui retrouve la main dans le pli).
      thinkT0 = k === thinkPid && Math.abs(t0 - thinkT0) < 2000 ? Math.min(thinkT0, t0) : t0;
      thinkPid = k;
    }
    if (g.paused) return v.turn_secs || 0;  // en pause, le compteur s'arrête
    return g.phase === "play" && v.turn ? Math.max(0, Math.floor((Date.now() - thinkT0) / 1000)) : 0;
  }
  setInterval(() => {
    if (game?.type === "president" && game.phase === "play" && !game.paused && shown() && !document.hidden && thinkSecs(game) >= THINK_FROM - 1) renderGame(game);
  }, 1000);
  function seatHtml(p, spot, skip = "", secs = 0, last = "") {
    const backs = Math.min(p.count, 5), think = p.turn && !p.place && secs >= THINK_FROM;
    const ring = think ? ` data-think style="--think:${Math.min(100, Math.round((secs - THINK_FROM) / THINK_FULL * 100))}"` : "";
    const done = p.departed ? "Parti" : p.dunce ? "Fini sur un 2" : p.place ? `${p.place}${p.place === 1 ? "er" : "e"}${p.place === 1 ? " · Président" : ""}` : "";
    const line = done ? `<small>${esc(done)}</small>` : p.away ? `<small>Absent ☕</small>`
      : p.did ? didHtml(p, last === p.pid) : p.turn ? `<small class="pr-thinking">${think ? `Réfléchit · ${secs} s` : "Réfléchit…"}</small>` : p.role ? `<small>${esc(p.role)}</small>` : "";
    return `<div class="pr-seat ${p.turn ? "pr-turn" : ""} ${p.me ? "pr-is-me" : ""} ${p.passed ? "pr-has-passed" : ""} ${p.place || p.dunce ? "pr-is-out" : ""} ${p.away ? "pr-has-passed" : ""}"
        data-key="seat-${esc(p.pid)}" style="left:${spot.left.toFixed(1)}%;top:${spot.top.toFixed(1)}%">
      <span class="pr-avatar${p.bot && p.place !== 1 ? " pr-avatar-bot" : ""}" aria-hidden="true"${ring}>${p.place === 1 ? "👑" : p.bot ? BOT_ICON : esc((p.name || "?").replace(/^[^\p{L}\p{N}]+/u, "").slice(0, 1).toUpperCase() || "?")}</span>${skip}
      ${think ? `<span class="pr-sr">Réfléchit depuis ${secs} secondes</span>` : ""}
      <span class="pr-seat-name">${esc(p.name)}${p.me ? " · toi" : ""}</span>
      ${p.count && !p.place && !p.dunce ? `<span class="pr-backs" aria-label="${p.count} cartes" title="${p.count} cartes en main">${"<i></i>".repeat(backs)}<b>${p.count}</b></span>` : ""}
      ${line}</div>`;
  }

  function decision(g) {
    const v = g.president, cards = v.hand.filter(c => selected.has(c.id)), x = v.exchange;
    if (g.phase === "exchange") {
      if (!x.count || x.sent) return {ok: false, text: "En attente des autres échanges…"};
      if (cards.some(c => c.joker || c.value === 12) && cards.length === x.count) return {ok: true, text: "Tu donnes un joker ou un 2 : ce sont tes cartes les plus fortes, garde-les plutôt."};
      return {ok: cards.length === x.count, text: cards.length ? `Choisis ${x.count} carte${x.count > 1 ? "s" : ""} à donner à ${x.to}.` : `Choisis ${x.count} carte${x.count > 1 ? "s" : ""} à donner à ${x.to}. Conseil ★ : tes plus petites, garde tes jokers et tes 2.`};
    }
    if (v.seats.some(p => p.me && p.passed)) return {ok: false, text: "Tu as passé : tu rejoueras au prochain pli."};
    const turnName = v.seats.find(p => p.pid === v.turn)?.name || "…";
    if (!cards.length && v.hint?.out) return {ok: false, text: ""};  // le bandeau vert le dit
    if (!cards.length && !v.my_turn) return {ok: false, text: `Au tour ${de(turnName)}.` + (v.pile ? ` À battre : ${v.pile.combo}.` : "")};
    const lack = v.pile?.locked ? `dis « Pas ${de(v.pile.label)} »` : "passe ton tour";
    if (!cards.length && v.hint?.pass) return {ok: false, text: v.hint.last_two ? `Jouer te laisserait finir sur un 2 (Dernier) : ${lack}.` : v.hint.joker ? `Garde ton joker pour plus tard : ${lack}.` : `Aucune carte ne passe : ${lack}.`};
    if (!cards.length && v.hint?.stuck) return {ok: false, text: "Il ne te reste que des 2 : quoi que tu joues, tu seras classé en bas."};
    if (!cards.length && v.hint?.open) return {ok: false, text: v.hint.twos ? "Conseil ★ : joue tes 2 d'abord. Ils ferment le pli, tu rouvres, et tu ne finis pas sur un 2." : "Tu ouvres le pli. Conseil ★ : tes plus petites cartes."};
    if (!cards.length && v.hint?.cards) return {ok: false, text: ""};  // le bandeau dit déjà « Conseil : la carte ★ »
    if (!cards.length) return {ok: false, text: v.pile ? `À battre : ${v.pile.combo}.` : "Ouvre le pli : une carte ou plusieurs de même valeur."};
    const values = [...new Set(cards.filter(c => !c.joker).map(c => c.value))], value = values[0] ?? 0;
    if (values.length > 1) return {ok: false, text: "Choisis une seule valeur ; les jokers peuvent la compléter."};
    if (v.pile && cards.length !== v.pile.cards.length) return {ok: false, text: `Il faut exactement ${v.pile.cards.length} carte${v.pile.cards.length > 1 ? "s" : ""}.`};
    const same = !!v.pile && value === v.pile.value, completes = (same ? v.pile.family : 0) + cards.length >= 4;
    if (v.pile?.locked && !same) return {ok: false, text: `${v.pile.label} ou rien : pose ${combo(v.pile.value, cards.length)}, ou dis « Pas ${de(v.pile.label)} ».`};
    if (v.pile && !same && value < v.pile.value) return {ok: false, text: `Pose au moins ${v.pile.combo}${v.my_turn ? " (ou Effacer, puis Passer)" : ""}.`};
    if (!v.my_turn && v.pile && v.trail.at(-1)?.pid === v.seats.find(p => p.me)?.pid) return {ok: false, text: "On ne joue jamais sur son propre coup : attends ton tour."};
    if (!v.my_turn && !(completes && cards.length === 2)) return {ok: false, text: same && cards.length === 2 ? `Hors tour, tu ne peux poser que la paire qui complète la famille.` : `Attends ton tour : au tour ${de(turnName)}.`};
    if (completes && !same) return {ok: true, text: `${cap(combo(value, 4))} : tu fermes le pli et tu rouvres.`};
    if (completes) return {ok: true, out: !v.my_turn, text: v.my_turn ? "Tu complètes la famille : le pli est pour toi !" : ""};  // hors tour, le bandeau vert le dit
    if (value === 12 && cards.length === v.hand.length) return {ok: true, text: "Attention : finir sur un 2 est interdit, tu seras classé en bas."};
    const rest = v.hand.filter(c => !selected.has(c.id));
    if (value !== 12 && rest.length && rest.every(c => !c.joker && c.value === 12)) return {ok: true, text: "Attention : il ne te resterait que des 2, et on ne finit pas sur un 2. Joue tes 2 d'abord."};
    if (value === 12) return {ok: true, text: `${cap(combo(12, cards.length))} : tu fermes le pli et tu rouvres.`};
    return {ok: true, text: ""};  // le bouton dit déjà le coup (« Poser une paire de Dames »)
  }

  // J'ai fini (repris d'Éventail, 30.12) : le classement en direct à la place de ma main. Ceux qui ont fini dans
  // l'ordre, puis ceux qui jouent encore, du moins de cartes au plus : leur NOMBRE de cartes seulement, jamais lesquelles.
  const ord = (n) => `${n}${n === 1 ? "er" : "e"}`;
  function standings(v, mine) {
    const done = v.seats.filter(p => p.place).sort((a, b) => a.place - b.place);
    const live = v.seats.filter(p => !p.place && !p.dunce && !p.departed).sort((a, b) => a.count - b.count);
    const out = v.seats.filter(p => !p.place && (p.dunce || p.departed));
    const head = mine.place ? `Tu as fini ${ord(mine.place)}${mine.place === 1 ? " · Président !" : ""}` : mine.dunce ? "Fini sur un 2 : tu seras classé en bas" : "Tu as quitté la manche";
    const row = (p, pos, what, cls = "") => `<li class="${cls} ${p.me ? "pr-is-me" : ""}" data-key="live-${esc(p.pid)}"><span class="pr-live-pos">${pos}</span>
      <b>${esc(p.name)}${p.me ? " (toi)" : ""}</b><span class="pr-live-what">${what}</span></li>`;
    const cards = (p) => `<span class="pr-live-backs" aria-hidden="true">${"<i></i>".repeat(Math.min(p.count, 3))}</span>${p.count} carte${p.count > 1 ? "s" : ""}`;
    return `<section class="pr-live" aria-label="Classement en direct"><h3>${mine.place === 1 ? `<span aria-hidden="true">👑</span> ` : ""}${esc(head)}</h3>
      <ol>${done.map(p => row(p, ord(p.place), p.place === 1 ? "Président" : "a fini", "pr-live-done")).join("")}
      ${live.map(p => row(p, "", `${cards(p)}${p.turn ? " · <em>joue</em>" : p.passed ? " · a passé" : ""}`, p.turn ? "pr-live-turn" : "")).join("")}
      ${out.map(p => row(p, "", p.departed ? "parti" : "fini sur un 2", "pr-live-out")).join("")}</ol>
      <p class="pr-note">La manche continue : le classement se complète en direct.</p></section>`;
  }

  // Fin de manche : ce qui m'attend à la prochaine donne (si les joueurs restent les mêmes).
  function nextSwap(ranking) {
    const n = ranking.length, i = ranking.findIndex(r => r.me);
    if (i < 0 || ranking.some(r => r.departed) || n < 3) return "";
    const count = i === 0 || i === n - 1 ? 2 : n >= 4 && (i === 1 || i === n - 2) ? 1 : 0, other = ranking[n - 1 - i];
    if (!count) return `<p class="pr-next">À la prochaine donne, tu gardes tes cartes.</p>`;
    const [his, mine, back] = count === 2 ? ["ses 2 meilleures cartes", "tes 2 meilleures cartes", "deux"] : ["sa meilleure carte", "ta meilleure carte", "une"];
    return `<p class="pr-next">À la prochaine donne, ${i < n / 2 ? `${esc(other.name)} te donne ${his} et tu lui en rends ${back} de ton choix.`
      : `tu donnes ${mine} à ${esc(other.name)}, qui t'en rend ${back}.`}</p>`;
  }

  function html(g) {
    window.PresidentFx?.snapshot();
    const v = g.president, key = `${g.id}:${g.round}`;
    if (dealKey !== key) { dealKey = key; selected.clear(); hidden = false; }
    selected = new Set([...selected].filter(id => v.hand.some(c => c.id === id)));
    hint = new Set(v.hint?.cards || v.exchange?.hint || []);
    const ok = v.hint?.out && v.pile ? `${g.round}:${v.trick}:${v.pile.value}:${v.pile.family}` : "";
    // L'occasion passée (quelqu'un a joué dessus) : une paire choisie par la page, jamais touchée, est relâchée.
    if (autoPick && ok !== outKey) { selected.clear(); autoPick = false; }
    if (ok && ok !== outKey && !selected.size) { selected = new Set(hint); autoPick = true; }
    outKey = ok;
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
      <ol class="pr-ranking">${v.ranking.map(r => `<li class="${r.me ? "pr-is-me" : ""}"><span class="pr-place">${r.place}</span><span><b>${esc(r.name)}${r.me ? " (toi)" : ""}</b><small>${esc(r.role)}${r.dunce ? " · fini sur un 2" : ""}${r.departed ? " · abandon" : ""}</small></span><strong>${r.points}<small> pt${r.points === 1 ? "" : "s"}</small><small class="pr-gain ${r.gain ? "" : "pr-gain-zero"}">+${r.gain} cette manche</small></strong></li>`).join("")}</ol>
      ${nextSwap(v.ranking)}<p class="pr-note">${v.ranking.some(r => r.departed) ? "Points cumulés. Pas d'échange à la prochaine donne : un joueur a quitté la manche." : "Points cumulés. Les échanges commencent à la prochaine distribution si les joueurs restent les mêmes."}</p>
      ${g.is_host ? `<button type="button" class="pr-primary" data-gact="next" ${g.players.length < 3 ? "disabled" : ""}>${g.players.length < 3 ? "En attente de 3 joueurs" : "Distribuer la manche suivante"}</button>` : `<p class="pr-note">${esc(g.host_name)} peut lancer la prochaine manche.</p>`}${join}</section>`;

    const x = v.exchange, canChoose = g.phase === "play" || (x?.count && !x.sent);
    const turn = v.seats.find(p => p.pid === v.turn);
    const secs = thinkSecs(g), slow = !x && !v.my_turn && turn && !turn.place && secs >= THINK_FROM;
    const title = x ? "Les cartes changent de mains" : v.my_turn ? "À toi de jouer" : `Au tour ${de(turn?.name || "…")}`;
    const mine = v.seats.find(p => p.me), d = decision(g);
    const botOf = (pid) => (g.players || []).find(q => q.pid === pid && q.bot), turnBot = turn && botOf(turn.pid);
    // Un bot joue tout seul : pas de ⏭ pendant son tour (sauf bot en panne), le serveur le refuse aussi.
    const skip = g.is_host && g.phase === "play" && turn && !v.my_turn && !g.paused && (!turnBot || turnBot.bot_stuck) ? `<button type="button" class="pr-skip" data-pr="skip" data-name="${esc(turn.name)}"
      data-how="${v.pile?.locked ? `Le jeu dit « Pas ${esc(de(v.pile.label))} » pour ce joueur, qui reste dans le pli.` : v.pile ? "Le jeu passe pour ce joueur, pour ce pli." : "Le joueur suivant ouvre le pli à sa place."}" ${busy ? "disabled" : ""} aria-label="Sauter le tour ${esc(de(turn.name))}" title="Sauter le tour ${esc(de(turn.name))}"><span aria-hidden="true">⏭\u{FE0E}</span></button>` : "";
    const waiting = !!g.me?.waiting;
    const done = !x && g.phase === "play" && !waiting && !!mine && !!(mine.place || mine.dunce || mine.departed);
    const status = waiting ? "Tu prendras place à la prochaine donne." : done ? "" : !g.me ? "Tu regardes la partie. Les mains restent privées." : "";
    const lastPid = v.pile ? v.trail.at(-1)?.pid || "" : "";
    const seats = v.seats.map(p => seatHtml({...p, bot: !!botOf(p.pid)}, seatSpot(v.seats, p), p.pid === v.turn ? skip : "", secs, lastPid)).join("");
    const pending = x?.pending.map(n => n === "toi" ? "de toi" : de(esc(n))).join(", ");
    const table = x ? `<div class="pr-exchange">
      <p>${x.count ? x.sent ? `${x.count > 1 ? (x.automatic ? "Tes meilleures cartes partent" : "Tes cartes partent") : (x.automatic ? "Ta meilleure carte part" : "Ta carte part")} chez <b>${esc(x.to)}</b>.` : `Tu donnes <b>${x.count} carte${x.count > 1 ? "s" : ""}</b> à <b>${esc(x.to)}</b>, qui t'en donne autant.` : "Ta place ne demande aucun échange : tu gardes tes cartes."}</p>
      ${x.cards.length ? `<div class="pr-pile">${x.cards.map(c => card(c)).join("")}</div>` : ""}
      ${pending ? `<p class="pr-note" role="status">En attente ${pending}.</p>` : ""}</div>`
      : `<div class="pr-table" data-key="pile-${g.round}-${v.trick}">
          <p class="pr-table-caption">${v.pile ? `<span class="pr-last-tag">Dernier coup</span> ${v.trail.at(-1)?.pid === mine?.pid ? "Tu as posé" : `${esc(v.pile.name)} a posé`}` : ""}</p>
          <div class="pr-pile ${v.pile ? "pr-latest" : ""}">${v.pile ? v.pile.cards.map(c => card(c, false, v.pile.rank)).join("") : `<span class="pr-empty-pile" aria-hidden="true"></span>`}</div>
          <p class="pr-note">${v.pile ? `À battre : <b>${esc(short(v.pile.value, v.pile.cards.length))}</b>` : v.closed && v.trick > 1 ? `Pli pour <b>${v.closed.pid === mine?.pid ? "toi" : esc(v.closed.name)}</b>` : "Table libre"}</p></div>`;
    const family = !x && v.pile && v.pile.family > 1 && v.pile.family < 4 ? `<p class="pr-family" role="status">${v.pile.locked ? `<b>${esc(v.pile.label)} ou rien</b> <span>· plus que ${4 - v.pile.family}</span>` : `Famille : plus que ${4 - v.pile.family}`}</p>` : "";
    const rows = Math.ceil(v.hand.length / (innerWidth < 360 ? 6 : 7)), cols = Math.max(1, Math.ceil(v.hand.length / rows));
    // Carte choisie dans une rangée du haut (demande du 30.12) : elle passe au premier plan, entière ; la carte juste
    // dessous descend d'autant, son coin reste lisible.
    const lift = (i) => !!canChoose && i < (rows - 1) * cols && selected.has(v.hand[i]?.id);
    const hand = v.hand.length && !waiting && !mine?.place ? `<section class="pr-hand-section">
      <div class="pr-hand-heading"><h3>Ta main <span>${v.hand.length}</span>${mine?.away ? `<em>Absent ☕</em>` : mine?.passed ? "" : mine?.did?.kind === "lack" ? `<em>Tu as dit « Pas ${esc(de(mine.did.label))} »</em>`
        : mine?.did?.kind === "play" ? `<em class="pr-my-did">Tu as posé ${didHtml(mine, lastPid === mine.pid)}</em>` : mine?.role ? `<em>${esc(mine.role)}</em>` : ""}</h3>${hidden ? "" : `<button type="button" class="pr-privacy" data-pr="privacy" aria-pressed="false">Masquer</button>`}</div>
      ${hidden ? `<div class="pr-hidden-hand"><span aria-hidden="true">${crown}</span><p>Tes cartes sont masquées.</p><button type="button" class="secondary" data-pr="privacy">Voir mes cartes</button></div>` : `<div class="pr-hand pr-rows-${rows}" role="group" aria-label="Cartes de ta main" style="--cols:${cols}">${v.hand.map((c, i) => card(c, !!canChoose, "", x && x.cards.some(o => o.id === c.id) ? x.to : "", i + cols >= v.hand.length, lift(i) ? (i < cols ? "pr-lift pr-top" : "pr-lift") : i >= cols && lift(i - cols) && !selected.has(c.id) ? "pr-room" : "")).join("")}</div>`}
    </section>` : "";
    // Hors de mon tour, une carte touchée ne fait jamais revenir la barre (sauf la paire qui complète la famille).
    const act = x ? x.count && !x.sent : v.my_turn || !!v.hint?.out || (selected.size > 0 && !!d.out);
    const picks = v.hand.filter(c => selected.has(c.id));
    const controls = !status && g.me && canChoose && act ? `<div class="pr-controls ${v.my_turn ? "pr-controls-turn" : ""}">
      <p class="pr-selection-note" role="status">${hidden ? "Affiche tes cartes pour choisir." : esc(d.text)}</p>
      <div class="pr-action-row"><button type="button" class="pr-primary ${(playName(picks) || "").length > 12 ? "pr-long" : ""}" data-pr="${x ? "exchange" : "play"}" ${busy || hidden || !d.ok || (!x && !v.my_turn && !d.out) ? "disabled" : ""}>${busy ? "Envoi…" : x ? `Donner ${x.count} carte${x.count > 1 ? "s" : ""}` : selected.size && d.ok && playName(picks) ? `Poser ${playName(picks)}` : "Jouer"}</button>
      ${!x && v.my_turn ? `<button type="button" class="secondary ${v.hint?.pass && !selected.size ? "pr-hint" : ""}" data-pr="pass" ${busy || !v.my_turn || !v.pile || selected.size ? "disabled" : ""}>${v.pile?.locked ? `Pas ${esc(de(v.pile.label))}` : "Passer"}</button>` : ""}
      ${selected.size ? `<button type="button" class="secondary pr-reset" data-pr="clear" aria-label="Annuler la sélection">Effacer</button>` : ""}</div>
    </div>` : "";
    // « Passer en avance », comme au poker (demande du 30.12) : hors de mon tour, sur un pli entamé, je coche ; le serveur
    // passe pour moi dès que la main m'arrive (« Pas de … » sous un « … ou rien »). Coché = doré, ✓, « Annuler ».
    const canAhead = !x && !status && !!g.me && !!mine && !mine.passed && !mine.away && !v.my_turn && !!v.pile && v.hand.length > 0
      && (!!v.ahead || !!v.hint?.out || (!act && !selected.size));
    const prepick = !x && !status && g.me && !v.my_turn && !act && selected.size && !hidden && !canAhead;
    // La table a changé depuis (un 7 préparé, puis une paire de Rois) : on le dit avant que la main arrive.
    const pv = Math.max(0, ...picks.filter(c => !c.joker).map(c => c.value));
    const prepickOk = !!playName(picks) && (!v.pile || (picks.length === v.pile.cards.length && pv >= v.pile.value));
    // Pendant un envoi, une lecture plus ancienne ne fait jamais oublier ce que le joueur a choisi (syncAhead décide).
    if (!aheadSending && (!canAhead || aheadWant === !!v.ahead)) aheadWant = null;
    const on = aheadWant ?? !!v.ahead;
    const ahead = canAhead ? `<div class="pr-ahead-slot ${v.hint?.out && !on ? "pr-ahead-compact" : ""}"><button type="button" class="pr-ahead ${on ? "pr-ahead-on" : ""}" data-pr="ahead" aria-pressed="${on}">
        <span class="pr-ahead-box" aria-hidden="true">${on ? "✓" : ""}</span>
        <span class="pr-ahead-text">${on ? `<b>Je passe dès que c'est à moi</b><small>Choisi d'avance · <u>Annuler</u></small>` : `<b>Passer en avance</b><small>${v.hint?.out ? "Ta paire attend : tu peux aussi la poser" : lastPid === mine.pid ? "Si quelqu'un te bat, tu passeras ce pli" : "Tu passeras ce pli dès que ce sera à toi"}</small>`}</span>
</button></div>`
      : prepick ? `<div class="pr-ahead-slot pr-prepick ${prepickOk ? "" : "pr-prepick-bad"}" role="status"><span>${!playName(picks) ? "Ces cartes ne vont pas ensemble"
          : prepickOk ? `Prêt pour ton tour : <b>${esc(playName(picks))}</b>` : `Ne passe pas sur <b>${esc(short(v.pile.value, v.pile.cards.length))}</b>`}</span>
        <button type="button" class="secondary pr-reset" data-pr="clear" aria-label="Effacer les cartes choisies">Effacer</button></div>`
      : !x && !status && g.me && mine?.passed && !mine.away && v.hand.length ? `<p class="pr-ahead-slot pr-mystate" role="status"><span aria-hidden="true">✓</span> Tu as passé · tu rejoues au prochain pli</p>` : "";
    // Retour du 29.12 : « À toi de jouer » = bandeau doré qui brille en haut, collé sous la barre, chez ce joueur seulement.
    // Cartes reçues à l'échange quand la main m'arrive : dites dans le bandeau, pas par un message posé dessus.
    const received = window.PresidentFx?.received?.() || "";
    const yourTurn = !x && v.my_turn ? `<div class="pr-yourturn" role="status" aria-live="assertive">
        <span class="pr-yt-bell" aria-hidden="true">${crown}</span><span class="pr-yt-text"><strong>À toi de jouer</strong>
        <small>${received ? esc(received) : !v.pile ? (v.hint?.stuck ? "Il ne te reste que des 2" : v.hint?.twos ? "Joue tes 2 d'abord ★" : "Tu ouvres le pli") : v.hint?.pass ? (v.pile.locked ? `« Pas ${esc(de(v.pile.label))} » ★` : "Conseil : Passer ★") : v.hint?.cards ? "Conseil : la carte ★" : "Choisis tes cartes"}</small></span></div>` : "";
    const outTurn = !x && !v.my_turn && v.hint?.out && !mine?.passed ? `<div class="pr-yourturn pr-out" role="status" aria-live="assertive">
        <span class="pr-yt-bell" aria-hidden="true">★</span><span class="pr-yt-text"><strong>Ta paire complète !</strong>
        <small>Pose-la, même hors tour</small></span></div>` : "";
    // L'annonce ne répète pas la case « Tu as passé » juste en dessous.
    const notice = mine?.passed && /^Tu passes\b/.test(v.notice || "") ? "" : v.notice || "";
    return `<section class="pr-game">${yourTurn || outTurn || `<h2 class="pr-turn-title ${slow ? "pr-slow" : ""}" aria-live="${slow ? "off" : "polite"}">${esc(title)}</h2>`}
      <div class="pr-felt ${x ? "pr-swapping" : ""} ${v.seats.length >= 5 ? "pr-crowded" : v.seats.length <= 3 ? "pr-few" : "pr-four"}" aria-label="Autour de la table">${seats}<div class="pr-felt-center">${x ? "" : table}</div>${family}</div>
      ${x ? table : ""}${!x ? `<p class="pr-notice" role="status">${esc(notice)}</p>` : ""}
      ${status ? `<p class="pr-status" role="status">${esc(status)}</p>` : ""}${done ? standings(v, mine) : hand}${controls}${ahead}
      ${join}</section>`;
  }

  // « Passer en avance » (relecture n°2 du 30.12) : une seule demande en route ; à chaque réponse, si la case affichée
  // diffère encore du serveur (touchée trois fois sur un réseau lent), on renvoie. Refus ou réseau coupé : la case
  // revient à ce que le serveur sait (le message d'erreur le dit), jamais « cochée » sans y être, ni vide en passant.
  async function syncAhead() {
    if (aheadSending) return;
    aheadSending = true;
    try {
      for (let n = 0; n < 4 && game?.type === "president" && aheadWant !== null && aheadWant !== !!game.president.ahead; n++) {
        const want = aheadWant;
        if (await gameAction("prahead", {guess: want ? "on" : "off"}) !== true) { if (aheadWant === want) aheadWant = null; break; }
      }
    } finally {
      aheadSending = false;
      if (game?.type === "president") renderGame(game);
    }
  }

  document.addEventListener("click", async ev => {
    const b = ev.target.closest("[data-pr], [data-pr-card]");
    if (!b || game?.type !== "president" || busy) return;
    if (b.dataset.pr === "ahead") {
      aheadWant = !(aheadWant ?? !!game.president.ahead);
      GameAudio.sfx(aheadWant ? "lift" : "lower");
      haptic(15); renderGame(game); syncAhead();
      return;
    }
    if (b.dataset.prCard) {
      autoPick = false;  // la main est à moi : ce que je choisis reste choisi
      if (game.phase === "play" && (aheadWant ?? !!game.president.ahead)) { aheadWant = false; syncAhead(); }  // choisir une carte décoche
      const id = b.dataset.prCard, limit = game.phase === "exchange" ? game.president.exchange.count : 4;
      if (selected.has(id)) selected.delete(id);
      else if (!selected.size && hint.has(id)) selected = new Set(hint); // la carte conseillée prend toute la combinaison
      else if (selected.size < limit) selected.add(id);
      else { toast(`Choisis au maximum ${limit} cartes`, "err"); return; }
      GameAudio.sfx(!selected.has(id) ? "lower" : selected.size > 1 ? "fan" : "lift");
      haptic(20); renderGame(game); return;
    }
    const action = b.dataset.pr;
    if (action === "privacy") { hidden = !hidden; renderGame(game); return; }
    if (action === "clear") { GameAudio.sfx("gather"); selected.clear(); autoPick = false; renderGame(game); return; }
    const code = myGame, v = game.president;
    if (action === "skip" && !confirm(`Sauter le tour ${de(b.dataset.name)} ? ${b.dataset.how}`)) return;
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
  // Animations : app/static/president-fx.js (chargé après ce fichier). Plus de grand « À toi de jouer ! » par-dessus la
  // table (relecture du 30.12) : le bandeau doré, la cloche et une vibration suffisent.
  // La partie se redessine aussi quand un autre onglet est affiché : rien en plein écran ni écran allumé alors.
  const shown = () => !!document.querySelector(".pr-game")?.offsetParent;
  // Écran allumé pendant la manche : un téléphone posé sur la table se met en veille et ne voit plus son tour.
  async function keepAwake(on) {
    if (on && !wake && !waking && navigator.wakeLock && document.visibilityState === "visible") {
      waking = true;
      try { wake = await navigator.wakeLock.request("screen"); wake.addEventListener("release", () => { wake = null; }); } catch {}
      waking = false;
    } else if (!on && wake) { wake.release().catch(() => {}); wake = null; }
  }
  setInterval(() => { if (wake && (game?.type !== "president" || !shown())) keepAwake(false); }, 5000);
  return {html, rules, crown, cardHtml: (c) => card(c),
    after: (g) => { keepAwake(["play", "exchange"].includes(g.phase) && !!g.me && shown()); window.PresidentFx?.after(g); }};
})();

// Président : animations de la table. Purement décoratives (l'état vient toujours du serveur) :
// carte qui vole jusqu'au pli, pli balayé vers son gagnant, annonce (2, famille, Président), tour, passe, place,
// distribution et échanges. « Réduire les animations » coupe les mouvements (les annonces restent dans la notice).
window.PresidentFx = (() => {
  let prev = null, oldPile = [], launched = new Map(), seenSwap = "", fresh = new Set(), freshTimer = 0;
  const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
  const all = (sel) => [...document.querySelectorAll(sel)];
  const mid = (r) => [r.left + r.width / 2, r.top + r.height / 2];
  const seatOf = (pid) => document.querySelector(`#game .pr-seat[data-key="seat-${CSS.escape(pid || "")}"]`);
  const gone = (anim, el) => anim.finished.then(() => el.remove(), () => el.remove());
  const BURST = {two: "2 ! Pli fermé", family: "Famille complète !", square: "Carré ! Pli fermé", president: "👑 Président !"};

  // Avant chaque rendu : les cartes encore sur la table, pour les balayer si le pli est ramassé.
  function snapshot() {
    oldPile = all("#game .pr-pile .pr-card").map((el) => ({html: el.outerHTML, rect: el.getBoundingClientRect()}));
  }

  // Au moment de jouer : la place de mes cartes dans ma main, d'où elles partiront.
  function launch(ids) {
    launched = new Map(ids.map((id) => [id, document.querySelector(`#game [data-pr-card="${CSS.escape(id)}"]`)?.getBoundingClientRect()])
      .filter(([, r]) => r));
  }

  const isFresh = (id) => fresh.has(id);
  let receivedText = "";
  const received = () => (fresh.size ? receivedText : "");

  function ghost(html, r) {
    const el = document.createElement("div");
    el.className = "pr-ghost";
    el.innerHTML = html;
    Object.assign(el.style, {left: `${r.left}px`, top: `${r.top}px`, width: `${r.width}px`, height: `${r.height}px`});
    document.body.append(el);
    return el;
  }

  function origin(pid, cardId, mine) {
    const r = mine && launched.get(cardId);
    const seat = seatOf(pid);
    return r ? mid(r) : seat ? mid(seat.getBoundingClientRect()) : null;
  }

  // Une carte posée traverse l'écran jusqu'au pli, grossit un peu à l'arrivée et se pose.
  function playFx(last, mine) {
    all("#game .pr-pile.pr-latest .pr-card").forEach((el, i) => {
      const from = origin(last.pid, last.cards[i]?.id, mine);
      if (!from) return;
      const [tx, ty] = mid(el.getBoundingClientRect()), dx = from[0] - tx, dy = from[1] - ty, tilt = i % 2 ? 18 : -18;
      el.animate([
        {transform: `translate(${dx}px, ${dy}px) scale(.8) rotate(${tilt}deg)`},
        {transform: `translate(${dx * .5}px, ${dy * .5 - 40}px) scale(1.05) rotate(${tilt / 2}deg)`, offset: .45},
        {transform: `translate(0, -14px) scale(1.12) rotate(${-tilt / 4}deg)`, offset: .82},
        {transform: "none"}],
        {duration: 820, delay: i * 110, easing: "cubic-bezier(.45, .05, .35, 1)", fill: "backwards"});
    });
    launched = new Map();
    document.querySelector("#game .pr-trail-item")?.animate(
      [{transform: "translateY(-16px) scale(.92)", opacity: 0}, {transform: "none", opacity: 1}],
      {duration: 380, delay: 220, easing: "ease-out", fill: "backwards"});
  }

  // Pli ramassé : le coup qui l'a fermé arrive d'abord sur la table, puis tout le pli file vers son gagnant.
  function closeFx(closed, mine, celebrating) {
    const table = document.querySelector("#game .pr-table .pr-pile");
    if (!table) return;
    const t = table.getBoundingClientRect(), seat = seatOf(closed.pid);
    const dest = seat ? mid(seat.getBoundingClientRect()) : [t.left + t.width / 2, t.top - 240];
    const sweep = (el, delay, hold) => {
      const [x, y] = mid(el.getBoundingClientRect());
      gone(el.animate([{transform: "none", opacity: 1}, {transform: "none", opacity: 1, offset: hold},
        {transform: `translate(${dest[0] - x}px, ${dest[1] - y}px) scale(.25) rotate(25deg)`, opacity: 0}],
        {duration: 1150, delay, easing: "cubic-bezier(.5, 0, .75, 0)", fill: "forwards"}), el);
    };
    oldPile.forEach(({html, rect}, i) => sweep(ghost(html, rect), i * 30, .55));
    const w = 56, h = 80, cy = t.top + t.height / 2, start = t.left + t.width / 2 - closed.cards.length * (w + 8) / 2;
    closed.cards.forEach((c, i) => {
      const left = start + i * (w + 8), el = ghost(window.President.cardHtml(c), {left, top: cy - h / 2, width: w, height: h});
      const from = origin(closed.pid, c.id, mine) || [left + w / 2, cy - 240];
      gone(el.animate([
        {transform: `translate(${from[0] - left - w / 2}px, ${from[1] - cy}px) scale(.8) rotate(-16deg)`, opacity: 1},
        {transform: "scale(1.14)", opacity: 1, offset: .3}, {transform: "none", opacity: 1, offset: .38},
        {transform: "none", opacity: 1, offset: .62},
        {transform: `translate(${dest[0] - left - w / 2}px, ${dest[1] - cy}px) scale(.25) rotate(25deg)`, opacity: 0}],
        {duration: 1250, delay: i * 50, easing: "ease-in-out", fill: "forwards"}), el);
    });
    launched = new Map();
    // L'annonce attend que la carte qui ferme le pli ait été vue, posée sur la table (jusqu'à 62 % de l'envol) : elle ne la cache jamais.
    if (BURST[closed.reason] && !celebrating) setTimeout(() => burst(BURST[closed.reason]), 760);
  }

  // Annonces l'une après l'autre (jamais deux au centre en même temps) : chacune attend la fin de la précédente.
  let lineUntil = 0, lineGen = 0;
  function inLine(ms, fn) {
    const now = performance.now(), wait = Math.max(0, lineUntil - now), gen = lineGen;
    lineUntil = now + wait + ms;
    if (wait < 16) return fn();
    setTimeout(() => { if (gen === lineGen) fn(); }, wait);
  }

  const burst = (text) => inLine(1300, () => burstNow(text));
  function burstNow(text) {
    const el = document.createElement("div");
    el.className = "pr-burst";
    el.textContent = text;
    document.body.append(el);
    // Mouvement réduit : la même annonce, en fondu sur place (avant : rien du tout).
    if (calm()) return gone(el.animate([{transform: "translate(-50%, -50%)", opacity: 0}, {transform: "translate(-50%, -50%)", opacity: 1, offset: .15},
      {transform: "translate(-50%, -50%)", opacity: 1, offset: .8}, {transform: "translate(-50%, -50%)", opacity: 0}], {duration: 1300, fill: "forwards"}), el);
    gone(el.animate([
      {transform: "translate(-50%, -50%) scale(.4)", opacity: 0},
      {transform: "translate(-50%, -50%) scale(1.12)", opacity: 1, offset: .2},
      {transform: "translate(-50%, -50%) scale(1)", opacity: 1, offset: .75},
      {transform: "translate(-50%, -62%) scale(.96)", opacity: 0}], {duration: 1300, easing: "ease-out", fill: "forwards"}), el);
  }

  function float(pid, emoji) {
    const seat = seatOf(pid);
    if (!seat) return;
    const [x, y] = mid(seat.getBoundingClientRect()), el = document.createElement("div");
    el.className = "pr-pop";
    el.textContent = emoji;
    Object.assign(el.style, {left: `${x}px`, top: `${y}px`});
    document.body.append(el);
    gone(el.animate([{transform: "translate(-50%, -50%) scale(.3)", opacity: 0},
      {transform: "translate(-50%, -110%) scale(1.3)", opacity: 1, offset: .35},
      {transform: "translate(-50%, -190%) scale(1)", opacity: 0}], {duration: 1200, easing: "ease-out", fill: "forwards"}), el);
  }

  // Le premier à finir devient Président : célébration courte — voile doré, rayons, couronne qui tombe, nom qui
  // s'impose et confettis : 1,3 s chez les autres, 1,8 s chez le Président lui-même. Un toucher la ferme plus tôt ;
  // « réduire les animations » : fondu seul. Jamais par-dessus mon tour : alors une simple annonce.
  const CONFETTI = 46, CONFETTI_COLORS = ["#ffd27a", "#ff9f43", "#ffffff", "#3fcf8e", "#ff6b6b", "#7aa8ff"];
  // Mise en file : si c'est devenu mon tour entre-temps, une simple annonce (jamais de voile par-dessus mon tour).
  const myTurnNow = () => typeof game !== "undefined" && game?.type === "president" && !!game.president?.my_turn;
  const celebrate = (name, mine) => { const ms = mine ? 1800 : 1300;
    inLine(ms, () => !mine && myTurnNow() ? burstNow(`👑 ${name} Président !`) : celebrateNow(name, mine, ms)); };
  function celebrateNow(name, mine, CELEBRATE) {
    document.querySelector(".pr-celebrate")?.remove();
    const el = document.createElement("div");
    el.className = "pr-celebrate";
    el.setAttribute("role", "status");
    el.innerHTML = `<div class="pr-rays" aria-hidden="true"></div>
      <div class="pr-cel-crown" aria-hidden="true">${window.President.crown}</div>
      <div class="pr-cel-name">${esc(name)}</div>
      <div class="pr-cel-sub">${mine ? "Tu es Président !" : "est Président !"}</div>`;
    document.body.append(el);
    const close = () => { el.style.pointerEvents = "none"; gone(el.animate([{opacity: 1}, {opacity: 0}], {duration: 300, fill: "forwards"}), el); };
    el.addEventListener("click", close, {once: true});
    setTimeout(() => { el.style.pointerEvents = "none"; }, CELEBRATE * .9);  // fondu final : les touchers passent
    if (calm()) {
      el.animate([{opacity: 0}, {opacity: 1, offset: .1}, {opacity: 1, offset: .9}, {opacity: 0}], {duration: CELEBRATE, fill: "forwards"})
        .finished.then(() => el.remove(), () => el.remove());
      return;
    }
    el.animate([{opacity: 0}, {opacity: 1, offset: .08}, {opacity: 1, offset: .9}, {opacity: 0}], {duration: CELEBRATE, fill: "forwards"})
      .finished.then(() => el.remove(), () => el.remove());
    el.querySelector(".pr-rays").animate([{transform: "translate(-50%, -50%) rotate(0) scale(.6)"}, {transform: "translate(-50%, -50%) rotate(140deg) scale(1.15)"}],
      {duration: CELEBRATE, easing: "ease-out", fill: "forwards"});
    el.querySelector(".pr-cel-crown").animate([
      {transform: "translateY(-50vh) rotate(-25deg) scale(.6)", opacity: 0},
      {transform: "translateY(0) rotate(6deg) scale(1.15)", opacity: 1, offset: .55},
      {transform: "translateY(-14px) rotate(-3deg) scale(.96)", offset: .75},
      {transform: "none", opacity: 1}], {duration: 520, easing: "cubic-bezier(.3, 1.3, .5, 1)", fill: "backwards"});
    el.querySelector(".pr-cel-name").animate([{transform: "scale(.3)", opacity: 0}, {transform: "scale(1.12)", opacity: 1, offset: .6},
      {transform: "none", opacity: 1}], {duration: 420, delay: 220, easing: "cubic-bezier(.2, 1.3, .4, 1)", fill: "backwards"});
    el.querySelector(".pr-cel-sub").animate([{transform: "translateY(16px)", opacity: 0}, {transform: "none", opacity: 1}],
      {duration: 300, delay: 420, easing: "ease-out", fill: "backwards"});
    for (let i = 0; i < CONFETTI; i++) {
      const bit = document.createElement("i");
      bit.className = "pr-confetti";
      bit.style.left = `${Math.random() * 100}%`;
      bit.style.background = CONFETTI_COLORS[i % CONFETTI_COLORS.length];
      el.append(bit);
      const drift = (Math.random() - .5) * 160, spin = 360 + Math.random() * 720;
      bit.animate([{transform: "translate(0, -10vh) rotate(0)", opacity: 1},
        {transform: `translate(${drift}px, 105vh) rotate(${spin}deg)`, opacity: .9}],
        {duration: 650 + Math.random() * 250, delay: 150 + i * 6, easing: "cubic-bezier(.3, .2, .6, 1)", fill: "backwards"});
    }
    if (typeof haptic === "function") haptic([60, 40, 60, 40, 120]);
  }

  // Le siège garde son translate(-50%, -50%) : c'est l'avatar qui hoche la tête (avant, le siège sautait au bord).
  // Président : la célébration, sauf si c'est à moi de jouer (alors une annonce courte, la table reste visible).
  function crown(s, v) {
    if (v.my_turn && !s.me) burst(`👑 ${s.name} Président !`);
    else celebrate(s.name, s.me);
  }

  function shake(pid) {
    seatOf(pid)?.querySelector(".pr-avatar")?.animate([{transform: "none"}, {transform: "translateX(-6px) rotate(-2deg)"}, {transform: "translateX(6px) rotate(2deg)"},
      {transform: "translateX(-3px)"}, {transform: "none"}], {duration: 420, easing: "ease-out"});
  }

  function turnFx(mePid) {
    document.querySelector("#game .pr-yourturn, #game .pr-turn-title")?.animate([{transform: "scale(.8)", opacity: .3}, {transform: "scale(1.12)", opacity: 1, offset: .6},
      {transform: "none"}], {duration: 520, easing: "cubic-bezier(.2, 1.4, .4, 1)"});
    // Ma place n'est plus sur le tapis (29.12) : la main s'allume ; la vibration vient de turnSignal (une seule).
    document.querySelector("#game .pr-hand")?.animate([{filter: "brightness(1)"}, {filter: "brightness(1.18)"}, {filter: "brightness(1)"}],
      {duration: 700, easing: "ease-out"});
  }

  // Distribution : des dos de cartes filent du centre du tapis vers chaque adversaire, tour à tour, pendant que mes
  // cartes arrivent du même point dans ma main, une à une (1,3 s en tout).
  function dealFx() {
    const felt = document.querySelector("#game .pr-felt");
    if (!felt) return;
    const [cx, cy] = mid(felt.getBoundingClientRect());
    all("#game .pr-seat:not(.pr-is-me)").forEach((seat, k, list) => {
      const [sx, sy] = mid(seat.querySelector(".pr-avatar").getBoundingClientRect());
      for (let i = 0; i < 3; i++) {
        const el = document.createElement("div");
        el.className = "pr-fly pr-fly-deal";
        Object.assign(el.style, {left: `${cx}px`, top: `${cy}px`});
        document.body.append(el);
        const to = `translate(calc(-50% + ${sx - cx}px), calc(-50% + ${sy - cy}px))`;
        gone(el.animate([{transform: "translate(-50%, -50%) scale(.7) rotate(0)", opacity: 0},
          {transform: "translate(-50%, -50%) scale(.9) rotate(-8deg)", opacity: 1, offset: .12},
          {transform: `${to} scale(.6) rotate(${180 + k * 30}deg)`, opacity: 1, offset: .9}, {transform: `${to} scale(.5)`, opacity: 0}],
          {duration: 520, delay: (i * list.length + k) * 55, easing: "cubic-bezier(.3, .7, .3, 1)", fill: "both"}), el);
      }
    });
    all("#game .pr-hand .pr-card").forEach((el, i, list) => {
      const [x, y] = mid(el.getBoundingClientRect());
      el.animate([{transform: `translate(${cx - x}px, ${cy - y}px) rotate(-20deg) scale(.45)`, opacity: 0},
        {transform: `translate(${(cx - x) * .3}px, ${(cy - y) * .3}px) rotate(-6deg) scale(.9)`, opacity: 1, offset: .55}, {transform: "none", opacity: 1}],
        {duration: 480, delay: 120 + i * Math.min(45, 700 / list.length), easing: "cubic-bezier(.2, .9, .3, 1.05)", fill: "backwards"});
    });
  }

  // « Passer en avance » parti tout seul : le serveur a passé pour moi dans la même réponse que le coup d'avant. Une fois
  // la carte de l'autre posée, une pastille « ✓ Passé pour toi » monte de ma main.
  function aheadFx(did) {
    const at = document.querySelector("#game .pr-ahead-slot") || document.querySelector("#game .pr-hand-heading");
    if (!at) return;
    const r = at.getBoundingClientRect(), el = document.createElement("div");
    el.className = "pr-ahead-pop";
    el.setAttribute("role", "status");
    el.textContent = did.kind === "lack" ? `✓ « Pas ${/^[AEIOUYÉÈÊÀÂÎ]/i.test(did.label) ? "d'" : "de "}${did.label} » dit pour toi` : "✓ Passé pour toi, comme prévu";
    Object.assign(el.style, {left: `${r.left + r.width / 2}px`, top: `${r.top + r.height / 2}px`});
    document.body.append(el);
    const still = calm();
    gone(el.animate(still ? [{opacity: 0, transform: "translate(-50%, -50%)"}, {opacity: 1, transform: "translate(-50%, -50%)", offset: .15},
      {opacity: 1, transform: "translate(-50%, -50%)", offset: .8}, {opacity: 0, transform: "translate(-50%, -50%)"}]
      : [{opacity: 0, transform: "translate(-50%, -20%) scale(.6)"}, {opacity: 1, transform: "translate(-50%, -60%) scale(1.06)", offset: .2},
        {opacity: 1, transform: "translate(-50%, -70%) scale(1)", offset: .8}, {opacity: 0, transform: "translate(-50%, -110%) scale(.96)"}],
      {duration: 1300, delay: 650, easing: "ease-out", fill: "both"}), el);
    if (typeof haptic === "function") setTimeout(() => haptic(25), 650);
  }

  // Échanges (premier pli) : des dos de cartes volent d'un siège à l'autre ; ce que je reçois est marqué « Nouvelle ».
  function flyBack(fromPid, toPid, delay) {
    const a = seatOf(fromPid), b = seatOf(toPid);
    if (!a || !b) return;
    const [ax, ay] = mid(a.getBoundingClientRect()), [bx, by] = mid(b.getBoundingClientRect()), el = document.createElement("div");
    el.className = "pr-fly";
    Object.assign(el.style, {left: `${ax}px`, top: `${ay}px`});
    document.body.append(el);
    const to = `translate(calc(-50% + ${bx - ax}px), calc(-50% + ${by - ay}px))`;
    gone(el.animate([
      {transform: "translate(-50%, -50%) scale(.6) rotate(-10deg)", opacity: 0},
      {transform: "translate(-50%, -50%) scale(1.1) rotate(-6deg)", opacity: 1, offset: .15},
      {transform: `${to} scale(1) rotate(8deg)`, opacity: 1, offset: .85},
      {transform: `${to} scale(.7)`, opacity: 0}], {duration: 1100, delay, easing: "cubic-bezier(.4, 0, .2, 1)", fill: "both"}), el);
  }

  function swapFx(g) {
    const sw = g.president.swap;
    if (!sw || seenSwap === sw.key) return;
    seenSwap = sw.key;
    if (!calm()) {
      let delay = 0;
      sw.moves.forEach((m) => { for (let i = 0; i < m.count; i++) { flyBack(m.from, m.to, delay); delay += 200; } });
    }
    if (!sw.got.length) return;
    const text = `Reçu ${/^[AEIOUYÉÈÊÀÂÎ]/i.test(sw.from) ? "d'" : "de "}${sw.from} : ${sw.got.map(c => c.joker ? "Joker" : ({J: "V", Q: "D", K: "R"}[c.rank] || c.rank) + c.suit).join(", ")}`;
    // À mon tour (le Dernier ouvre la manche) : dans le bandeau « À toi de jouer », jamais un message posé dessus.
    if (g.president.my_turn) receivedText = text; else toast(text);
    fresh = new Set(sw.got.map(c => c.id));
    clearTimeout(freshTimer);
    freshTimer = setTimeout(() => { fresh.clear(); receivedText = ""; if (game?.type === "president") renderGame(game); }, 6000);
    renderGame(game);
  }

  // Après chaque rendu : compare avec l'état précédent et joue ce qui vient de se passer.
  // Tout ce qui vole ou s'annonce s'arrête au classement et à l'échange (cartes en vol par-dessus le classement, 30.12).
  function stopAll() {
    lineGen++; lineUntil = 0;
    all(".pr-ghost, .pr-fly:not(.pr-fly-deal), .pr-burst, .pr-pop, .pr-ahead-pop, .pr-ripple").forEach(el => {
      el.getAnimations().forEach(a => a.cancel()); el.remove(); });
  }

  function after(g) {
    const v = g.president;
    if (g.phase !== "play") stopAll();
    if (!v || !v.seats) { prev = {round: "lobby", seats: {}}; return; }  // salle d'attente : la donne qui suit est animée
    const me = v.seats.find(s => s.me), last = v.trail?.at(-1);
    const now = {round: `${g.id}:${g.round}`, myTurn: !!v.my_turn, closed: v.closed?.key || "", ahead: !!v.ahead,
      did: `${v.trick}:${me?.did?.kind || ""}`,
      play: v.pile && last ? `${g.id}:${g.round}:${v.trick}:${last.pid}:${last.cards.map(c => c.id).join()}` : "",
      seats: Object.fromEntries(v.seats.map(s => [s.pid, {passed: s.passed, out: !!(s.place || s.dunce)}]))};
    const was = prev;
    prev = now;
    // Seulement quand MON coup vient de changer dans cette réponse (un « Pas de … » d'avant, puis « Annuler » : rien).
    if (was && now.round === was.round && was.ahead && now.did !== was.did && now.closed === was.closed && ["pass", "lack"].includes(me?.did?.kind)) aheadFx(me.did);
    if (was && calm() && now.round === was.round) {  // annonces gardées, en fondu, sans envols
      const top = v.seats.find(s => s.place === 1 && !was.seats[s.pid]?.out);
      if (now.closed && now.closed !== was.closed && BURST[v.closed.reason] && !top) burst(BURST[v.closed.reason]);
      if (top) crown(top, v);
    }
    if (was && !calm()) {
      if (now.round !== was.round) {
        if (v.hand.length) dealFx();
      } else {
        const top = v.seats.find(s => s.place === 1 && !was.seats[s.pid]?.out);
        if (now.closed && now.closed !== was.closed) closeFx(v.closed, v.closed.pid === me?.pid, !!top);
        if (now.play && now.play !== was.play) playFx(last, last.pid === me?.pid);
        v.seats.forEach((s) => {
          const o = was.seats[s.pid];
          if (!o) return;
          if (s.passed && !o.passed) shake(s.pid);
          if ((s.place || s.dunce) && !o.out) {
            if (s.place === 1) crown(s, v);
            else float(s.pid, s.dunce ? "🫠" : "🎉");
          }
        });
      }
      if (now.myTurn && !was.myTurn) turnFx(me?.pid);
    }
    // La bulle « ☕ Besoin de t'absenter ? » ne couvre jamais la table à mon tour.
    if (now.myTurn && document.getElementById("toast")?.textContent.includes("Je me lève") && typeof hideToast === "function") hideToast();
    if (g.phase === "play") swapFx(g);
  }

  return {snapshot, launch, after, isFresh, received, celebrate};
})();

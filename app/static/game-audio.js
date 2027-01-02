// Effets de table et ambiances originales à la demande. Les autres jeux gardent leurs annonces synthétisées.
const GameAudio = (() => {
  const key = "vp-game-sounds";
  let enabled = true;
  try { enabled = localStorage.getItem(key) !== "off"; } catch {}
  let ctx, active = false, previous = null, lastTick = "";
  const voices = new Set();
  const tunes = {
    start: [392, 523, 659], turn: [659, 880], card: [260, 390],
    reveal: [440, 554, 659], win: [523, 659, 784, 1047],
    lose: [330, 277, 220], tick: [880], spin: [220, 294, 392, 523],
  };
  function stop() {
    for (const voice of voices) { try { voice.stop(); } catch {} }
    voices.clear();
  }
  function unlock() {
    if (!enabled || !active) return;
    try {
      const Audio = window.AudioContext || window.webkitAudioContext;
      if (!Audio) return;
      ctx ||= new Audio();
      if (ctx.state !== "running") ctx.resume().then(syncMusic).catch(() => {});
      if (audible()) { load("cards"); syncMusic(); }
    } catch {} // Le jeu reste utilisable si le navigateur refuse l'audio.
  }
  function play(kind) {
    if (!enabled || !active || document.hidden || ctx?.state !== "running") return;
    stop(); // Une seule annonce à la fois, même lors d'un rafraîchissement groupé.
    const notes = tunes[kind] || tunes.reveal;
    notes.forEach((frequency, i) => {
      const oscillator = ctx.createOscillator(), gain = ctx.createGain();
      const t = ctx.currentTime + i * 0.11, duration = kind === "tick" ? 0.055 : 0.16;
      oscillator.type = kind === "card" ? "triangle" : "sine";
      oscillator.frequency.setValueAtTime(frequency, t);
      gain.gain.setValueAtTime(0, t);
      gain.gain.linearRampToValueAtTime(0.075, t + 0.008);
      gain.gain.exponentialRampToValueAtTime(0.001, t + duration);
      oscillator.connect(gain); gain.connect(ctx.destination);
      voices.add(oscillator);
      oscillator.onended = () => { voices.delete(oscillator); oscillator.disconnect(); gain.disconnect(); };
      oscillator.start(t); oscillator.stop(t + duration + 0.01);
    });
  }
  function observe(g, turn) {
    active = !!g && !g.kicked && !g.excluded;
    if (!active) { stopTable(); previous = null; lastTick = ""; stop(); return; }
    const next = { id: g.id, type: g.type, phase: g.phase, round: g.round,
      turn, card: JSON.stringify([g.divan?.n, g.bk?.drawn, g.pyr?.step]) };
    const old = previous;
    previous = next;
    if (g.type === "president") next.state = presidentState(g.president);
    if (g.type === "blackjack") next.state = blackjackState(g.bj); // <store-cut/>
    const wasPaused = paused;
    paused = !!g.paused;
    // Une arrivée ou une reprise ne doit pas rejouer le dernier coup.
    if (!old || old.id !== next.id || old.type !== next.type) {
      stop(); stopTable(); lastTick = ""; return;
    }
    if (tables[g.type]) {
      if (!audible() || wasPaused) return;
      if (g.type === "president") president(g, old, next);
      if (g.type === "blackjack") blackjack(g, old, next); // <store-cut/>
      if (g.type === "poker" && old.phase === "lobby" && next.phase === "play") sample("deal", .32); // <store-cut/>
      // Au poker la vue du serveur précède parfois la distribution animée.
      if (g.type === "poker") next.prompt = !!next.turn && (old.prompt || old.turn !== next.turn); // <store-cut/>
      if (!next.prompt && next.turn && old.turn !== next.turn) sample(tables[g.type].turn, .34, .12);
      return;
    }
    if (old.phase !== next.phase && next.phase === "end") play("win");
    else if (old.phase === "lobby" && next.phase !== "lobby") play("start");
    else if (next.turn && old.turn !== next.turn) play("turn");
    else if (old.card !== next.card) play("card");
    else if (old.round !== next.round || old.phase !== next.phase) {
      // Les roues et résultats de quiz ont leurs annonces synchronisées propres.
      if (!["roulette", "casino", "quiz"].includes(g.type)) play("reveal"); // <store-cut/>
      // <store> if (!["quiz"].includes(g.type)) play("reveal");
    }
  }
  // Un fichier pour les bruitages. Repères en secondes [début, durée] après décodage.
  const clips = {
    card: [0.0, 0.1715],
    flip: [0.2715, 0.176],
    check: [0.5474, 0.3788],
    stand: [1.0263, 0.1151],
    slide: [1.2414, 0.95],
    slap: [2.2914, 0.1751],
    blind: [2.5665, 0.1053],
    call: [2.7718, 0.3058],
    raise: [3.1775, 0.4288],
    collect: [3.7063, 0.5996],
    push: [4.4059, 0.8249],
    payout: [5.3308, 0.87],
    bet: [6.3008, 0.215],
    shuffle: [6.6158, 1.4531],
    deal: [8.1689, 0.658],
    discard: [8.9269, 0.66],
    pTurn: [9.6869, 1.4244],
    allin: [11.2114, 2.4561],
    swell: [13.7674, 2.11],
    brass: [15.9774, 0.88],
    chime: [16.9574, 1.8965],
    royal: [18.9539, 3.0014],
    rTurn: [22.0553, 0.746],
    pass: [22.9013, 0.7329],
    out: [23.7342, 0.764],
    swap: [24.5982, 1.6161],
    two: [26.3143, 0.6161],
    square: [27.0304, 1.5652],
    family: [28.6956, 0.73],
    crown: [29.5256, 3.5199],
    bTurn: [33.1455, 0.82],
    tie: [34.0655, 2.4476],
    bust: [36.613, 0.8683],
    twentyOne: [37.5814, 2.0491],
    spark: [39.7305, 1.63],
    jack: [41.4605, 2.871],
    lift: [44.440, 0.185],
    lower: [44.730, 0.232],
    fan: [45.070, 0.295],
    gather: [45.470, 0.264],
    chip: [45.840, 0.217],
    stack: [46.160, 0.380],
    knock: [46.640, 0.274],
    draw: [47.020, 0.217],
    rake: [47.340, 0.517],
  };
  const tables = {
    president: { turn: "rTurn", title: "Cour royale", preload: true },
    poker: { turn: "pTurn", title: "Jazz de minuit" }, // <store-cut/>
    blackjack: { turn: "bTurn", title: "Néons", preload: true }, // <store-cut/>
  };
  const musicKey = "vp-table-music";
  const script = document.currentScript?.src;
  const buffers = new Map(), pending = new Set(), recent = new Map(), effects = new Set();
  let music = false, loop = null, full = false, paused = false;
  try { music = localStorage.getItem(musicKey) === "on"; } catch {}
  const audible = () => enabled && active && full && !paused && !document.hidden && !!tables[previous?.type];
  function load(name) {
    if (!script || buffers.has(name) || pending.has(name)) return;
    // En entrant par QR, décoder avant le premier toucher sans ouvrir de sortie audio.
    const preload = name === "cards" && tables[previous?.type]?.preload;
    if (!ctx && !(preload && window.OfflineAudioContext)) return;
    pending.add(name);
    const url = new URL(script);
    url.pathname = url.pathname.replace(/game-audio\.js$/, "game-audio." + name + ".mp3");
    fetch(url).then(res => {
      if (!res.ok) throw Error();
      return res.arrayBuffer();
    }).then(data => {
      const decoder = ctx || new OfflineAudioContext(1, 1, 32000);
      return decoder.decodeAudioData(data);
    }).then(buffer => {
      pending.delete(name);
      buffers.set(name, buffer);
      if (name !== "cards") syncMusic();
    }).catch(() => {
      // Pas de nouvelle tentative à chaque rafraîchissement si le réseau est indisponible.
      setTimeout(() => pending.delete(name), 30000);
    });
  }
  function stopTable() {
    if (previous) previous.prompt = false;
    if (loop) { loop.stop(); loop = null; }
    for (const src of effects) src.stop();
    effects.clear();
    recent.clear();
  }
  function syncMusic() {
    const name = previous?.type;
    if (!music || !audible() || ctx?.state !== "running" || previous.phase === "end") {
      if (loop) { loop.stop(); loop = null; }
      return;
    }
    if (loop) return;
    if (!buffers.has(name)) { load(name); return; }
    const src = ctx.createBufferSource(), gain = ctx.createGain();
    src.buffer = buffers.get(name);
    src.loop = true;
    gain.gain.setValueAtTime(0, ctx.currentTime);
    gain.gain.linearRampToValueAtTime(.17, ctx.currentTime + .45);
    src.connect(gain); gain.connect(ctx.destination);
    src.onended = () => { src.disconnect(); gain.disconnect(); };
    src.start();
    loop = src;
  }
  function display(on) {
    full = on;
    if (!audible()) { stopTable(); if (tables[previous?.type]) stop(); return; }
    load("cards");
    syncMusic();
  }
  function musicButton() {
    const table = tables[previous?.type];
    if (!table) return "";
    return `<button type="button" class="secondary g-exit" data-table-music aria-pressed="${music}">
      ♫ Musique de table · ${music ? "Activée" : "Désactivée"}<small>${table.title}${music && !enabled ? " · Sons coupés" : ""}</small></button>`;
  }
  // Les sons brefs se superposent sans couper une annonce. Aucun son en retard après un chargement.
  function sample(kind, volume = .46, delay = 0, rate = 1) {
    if (!audible() || !ctx) return;
    // Sur WebKit, le clic peut précéder de quelques ms la fin de resume().
    // La source attend sur l'horloge audio suspendue et expire si le son reste bloqué.
    const starting = ctx.state === "suspended";
    if (!starting && ctx.state !== "running") return;
    const buffer = buffers.get("cards");
    if (!buffer) {
      if (kind === tables[previous.type].turn) play("turn");
      else if (["chime", "royal", "jack", "crown", "twentyOne"].includes(kind)) play("win");
      else if (kind === "bust") play("lose");
      return;
    }
    const now = ctx.currentTime;
    if (!clips[kind] || now - (recent.get(kind) ?? -1) < .068 || effects.size >= 7) return;
    recent.set(kind, now);
    const src = ctx.createBufferSource(), gain = ctx.createGain();
    src.buffer = buffer;
    src.playbackRate.value = rate;
    gain.gain.value = volume;
    src.connect(gain); gain.connect(ctx.destination);
    effects.add(src);
    src.onended = () => { effects.delete(src); src.disconnect(); gain.disconnect(); };
    src.start(now + delay, ...clips[kind]);
    if (starting) setTimeout(() => {
      if (ctx.state !== "running" && effects.has(src)) src.stop();
    }, 220);
  }
  function sfx(kind, level) {
    if (previous?.type === "president") {
      if (["lift", "lower", "fan", "gather"].includes(kind)) sample(kind, .42, 0, .97 + Math.random() * .06);
      return;
    }
    if (previous?.type !== "poker") return; // <store-cut/>
    if (kind === "ready") {
      if (previous.prompt) { previous.prompt = false; sample("pTurn", .34); }
    } else if (kind === "victory") {
      if (level >= 7) sample("royal", .39, 0, 1 + (9 - level) * .06);
      else if (level >= 2) sample("chime", .34, 0, .88 + level * .05);
      else sample("brass", .27);
      if (level >= 5) sample("spark", .23, .28);
    } else if (kind === "level") sample("pTurn", .28, 0, .75);
    else if (kind === "allin") {
      sample("push"); sample("allin", .38);
    } else if (kind === "card" || kind === "flip") sample(kind, .31, 0, .94 + Math.random() * .12);
    else sample(kind, kind === "swell" ? .22 : .44);
  }
  function presidentState(v) {
    const last = v?.trail?.at(-1);
    return {
      play: v?.pile && last ? [v.trick, last.pid, ...last.cards.map(c => c.id)].join() : "",
      closed: v?.closed?.key, swap: v?.swap?.key,
      seats: new Map((v?.seats || []).map(s => [s.pid, {passed:s.passed, out:!!(s.place || s.dunce)}])),
    };
  }
  function president(g, old, next) {
    const v = g.president;
    if (!v?.seats || g.phase === "lobby") return;
    if (next.round !== old.round || old.phase === "lobby") {
      sample("shuffle", .31);
      sample("deal", .39, .62);
      return;
    }
    const before = old.state, after = next.state;
    const newlyOut = v.seats.filter(s => (s.place || s.dunce) && !before.seats.get(s.pid)?.out);
    const finished = newlyOut.find(s => s.place === 1) || newlyOut[0];
    if (after.swap && after.swap !== before.swap) sample("swap", .31);
    else if (after.closed && after.closed !== before.closed) {
      if (v.closed.cards?.length) sample("slap", .42);
      sample("slide", .31, .12);
      if (["two", "family", "square"].includes(v.closed.reason) && finished?.place !== 1) sample(v.closed.reason, .36);
    } else if (after.play && after.play !== before.play) {
      const n = v.trail.at(-1).cards.length;
      sample(n > 1 ? "slap" : "card", .46, 0, 1.1 - n * .05);
      if (n > 1) sample("fan", .27, .04, 1.18 - n * .09);
    } else if (v.seats.some(s => s.passed && !before.seats.get(s.pid)?.passed)) sample("pass", .26);
    if (finished) sample(finished.place === 1 ? "crown" : finished.dunce ? "bust" : "out", .32, .1);
    else if (g.phase === "end" && old.phase !== "end") sample("chime", .32);
  }
  // <store-cut>
  function blackjackState(v) {
    return new Map((v?.seats || []).map(s => [s.pid, {
      count: s.hand?.cards.length || 0, bet: s.hand?.bet, status: s.hand?.status,
      doubled: s.hand?.doubled, result: s.hand?.result, rebuys: s.rebuys,
    }]));
  }
  function blackjack(g, old, next) {
    const v = g.bj;
    if (!v || (g.phase === "results" && v.finished_age > 3)) return;
    if (next.round !== old.round || old.phase === "lobby") sample("shuffle", .32);
    const deal = old.phase === "bet" && ["play", "results"].includes(g.phase);
    const reveal = old.phase !== "results" && g.phase === "results";
    if (deal) sample("deal", .44, .08);
    // Le dernier geste, les cartes du croupier et le paiement arrivent parfois dans la même réponse.
    const extra = (v.dealer?.length || 0) - 2;
    const flipAt = deal ? .55 : .22;
    if (reveal) {
      sample("flip", .48, flipAt);
      if (extra > 0) sample(extra === 1 ? "card" : "discard", .36, flipAt + .13);
    }
    for (const seat of v.seats) {
      const h = seat.hand, before = old.state.get(seat.pid);
      if (seat.rebuys > before?.rebuys) sample("payout");
      if (!h || !before || next.round !== old.round) continue;
      if (h.doubled && !before.doubled) sample("stack", .61);
      else if (h.bet && h.bet !== before.bet) sample("chip", .46, 0, h.bet > v.min_bet ? .89 : 1);
      if (!deal && h.cards.length > before.count) sample("draw", .64, h.doubled ? .09 : 0);
      else if (h.status === "stand" && before.status === "playing") sample("knock", .47, 0, .82);
      if (seat.pid !== g.me?.pid || before.status === "bust" || before.result) continue;
      const delay = reveal ? flipAt + (extra > 0 ? .41 : .19) : .15;
      if (h.status === "bust") sample("bust", .36, .15);
      else if (h.result === "lose") {
        sample("bust", .32, delay);
        if (!v.drinks) sample("rake", .37, delay + .18);
      } else if (h.result === "push") sample("tie", .31, delay);
      else if (h.result === "win" || h.result === "blackjack") {
        const tier = window.CardVictory?.blackjack(h) || 0;
        sample(tier >= 5 ? "jack" : tier ? "twentyOne" : "spark", .42, delay);
        if (tier >= 8) sample("spark", .28, delay + .7);
        sample("payout", .44, delay + .18);
      }
    }
  }
  // </store-cut>
  function tick(id, seconds) {
    const n = Math.ceil(seconds), token = `${id}:${n}`;
    if (n < 1 || n > 5 || token === lastTick || (tables[previous?.type] && !audible())) return;
    lastTick = token; play("tick");
  }
  function button() {
    return `<button type="button" class="py-icon" data-game-sound aria-pressed="${enabled}" aria-label="Sons du jeu : ${enabled ? "activés" : "coupés"}" title="${enabled ? "Couper les sons" : "Activer les sons"}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9.5h3.5L12 5.5v13l-4.5-4H4z"/>${enabled ? '<path d="M15.5 9a4 4 0 0 1 0 6M18 6.5a7.5 7.5 0 0 1 0 11"/>' : '<path d="M16 9.5l5 5M21 9.5l-5 5"/>'}</svg></button>`;
  }
  document.addEventListener("pointerdown", unlock, { passive: true });
  document.addEventListener("keydown", unlock);
  document.addEventListener("touchend", unlock, { passive: true });
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) { stop(); stopTable(); }
    else if (active && full) unlock();
  });
  document.addEventListener("click", (event) => {
    const buttonMusic = event.target.closest("[data-table-music]");
    if (buttonMusic) {
      music = !music;
      try { localStorage.setItem(musicKey, music ? "on" : "off"); } catch {}
      unlock(); syncMusic();
      buttonMusic.outerHTML = musicButton();
      document.querySelector("[data-table-music]")?.focus({ preventScroll: true });
      return;
    }
    if (!event.target.closest("[data-game-sound]")) return;
    enabled = !enabled;
    try { localStorage.setItem(key, enabled ? "on" : "off"); } catch {}
    if (!enabled) { stop(); stopTable(); }
    else { unlock(); if (audible()) sample(tables[previous.type].turn, .34); else play("turn"); }
    document.querySelectorAll("[data-table-music]").forEach(el => { el.outerHTML = musicButton(); });
    document.querySelectorAll("[data-game-sound]").forEach(el => { el.outerHTML = button(); });
  });
  // Effet ponctuel hors partie (Compagnon : nourrir, câliner…) : même réglage « Sons du jeu », sans partie observée.
  function cue(kind) {
    if (!enabled) return;
    const was = active;
    active = true;
    try { unlock(); play(kind); } finally { active = was; }
  }
  return { play, observe, tick, button, cue, sfx, display, musicButton };
})();

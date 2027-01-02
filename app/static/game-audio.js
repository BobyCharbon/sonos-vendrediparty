// Effets originaux synthétisés localement : aucun téléchargement ni musique en boucle.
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
      if (ctx.state !== "running") ctx.resume().catch(() => {});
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
    if (!active) { previous = null; lastTick = ""; stop(); return; }
    const next = { id: g.id, type: g.type, phase: g.phase, round: g.round,
      turn, card: JSON.stringify([g.president?.pile, g.divan?.n, g.bk?.drawn, g.pyr?.step]) };
    const old = previous;
    previous = next;
    // Reconnexion / changement de table : ne pas rejouer une annonce ancienne.
    if (!old || old.id !== next.id || old.type !== next.type) { stop(); lastTick = ""; return; }
    if (g.type === "poker") { if (old.phase !== next.phase && next.phase === "end") play("win"); else if (next.turn && old.turn !== next.turn) play("turn"); return; } // ses bruitages : sfx() // <store-cut/>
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
  // Bruitages courts du poker, synthétisés (bruit filtré, aucun fichier), sans couper les annonces : 4 voix au plus,
  // un même bruitage au plus toutes les 60 ms, volume bas.
  const sfxLast = {}, sfxVoices = new Set();
  function sfx(kind) {
    if (!enabled || !active || document.hidden || ctx?.state !== "running" || sfxVoices.size >= 4) return;
    const now = performance.now(); if (now - (sfxLast[kind] || 0) < 60) return; sfxLast[kind] = now;
    const spec = { chips: [3 + Math.floor(Math.random() * 3), 4000, "bandpass", 0.022], card: [1, 1500, "highpass", 0.04], flip: [2, 2500, "bandpass", 0.018], slide: [1, 600, "lowpass", 0.12], toc: [1, 0, "sine", 0.05] }[kind];
    if (!spec) return;
    const [n, freq, type, dur] = spec;
    let t = ctx.currentTime;
    for (let i = 0; i < n; i++) {
      const gain = ctx.createGain(); gain.connect(ctx.destination);
      let src;
      if (type === "sine") { src = ctx.createOscillator(); src.frequency.value = 120; src.connect(gain); }
      else {
        const len = Math.ceil(ctx.sampleRate * dur), buf = ctx.createBuffer(1, len, ctx.sampleRate), d = buf.getChannelData(0);
        for (let k = 0; k < len; k++) d[k] = (Math.random() * 2 - 1) * (1 - k / len);
        src = ctx.createBufferSource(); src.buffer = buf;
        const f = ctx.createBiquadFilter(); f.type = type; f.frequency.value = freq * (0.85 + Math.random() * 0.3); src.connect(f); f.connect(gain);
      }
      gain.gain.setValueAtTime(0.06, t); gain.gain.exponentialRampToValueAtTime(0.001, t + dur);
      sfxVoices.add(src); src.onended = () => { sfxVoices.delete(src); gain.disconnect(); };
      src.start(t); src.stop(t + dur + 0.01);
      t += kind === "chips" ? 0.018 + Math.random() * 0.022 : 0.03;
    }
  }
  function tick(id, seconds) {
    const n = Math.ceil(seconds), token = `${id}:${n}`;
    if (n < 1 || n > 5 || token === lastTick) return;
    lastTick = token; play("tick");
  }
  function button() {
    return `<button type="button" class="py-icon" data-game-sound aria-pressed="${enabled}" aria-label="Sons du jeu : ${enabled ? "activés" : "coupés"}" title="${enabled ? "Couper les sons" : "Activer les sons"}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9.5h3.5L12 5.5v13l-4.5-4H4z"/>${enabled ? '<path d="M15.5 9a4 4 0 0 1 0 6M18 6.5a7.5 7.5 0 0 1 0 11"/>' : '<path d="M16 9.5l5 5M21 9.5l-5 5"/>'}</svg></button>`;
  }
  document.addEventListener("pointerdown", unlock, { passive: true });
  document.addEventListener("keydown", unlock);
  document.addEventListener("touchend", unlock, { passive: true });
  document.addEventListener("visibilitychange", () => { if (document.hidden) stop(); });
  document.addEventListener("click", (event) => {
    if (!event.target.closest("[data-game-sound]")) return;
    enabled = !enabled;
    try { localStorage.setItem(key, enabled ? "on" : "off"); } catch {}
    if (!enabled) stop(); else { unlock(); play("turn"); }
    document.querySelectorAll("[data-game-sound]").forEach(el => { el.outerHTML = button(); });
  });
  // Effet ponctuel hors partie (Compagnon : nourrir, câliner…) : même réglage « Sons du jeu », sans partie observée.
  function cue(kind) {
    if (!enabled) return;
    const was = active;
    active = true;
    try { unlock(); play(kind); } finally { active = was; }
  }
  return { play, observe, tick, button, cue, sfx };
})();

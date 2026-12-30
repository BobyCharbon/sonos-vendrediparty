// 🎬 Poker, chef d'orchestre des animations (30.12) : une file unique, jamais bloquante, qui joue le journal public
// (`poker.log`) dans l'ordre. La scène (tapis, piles, pot, tableau, mains montrées, montants) suit le DERNIER événement
// joué, pas l'état final : la river n'apparaît pas avant d'avoir été retournée. Les commandes, elles, suivent le serveur
// tout de suite (poker.js). Deux rendus pour les mêmes verbes : la scène 3D (poker-scene.js, WebGL) ou le repli 2D (DOM).
window.PokerFx = (() => {
  const reduced = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
  const RETAINED_SEAT = ["stack", "bet", "did", "shown", "cards", "folded", "allin", "blind"];
  const DUR = { hand: 200, post: 420, deal: 1100, check: 220, fold: 320, call: 400, bet: 400, raise: 400, collect: 420, board: 700, show: 300, uncalled: 300, award: 2000, muck: 200 };
  const EASE = { arrive: (t) => 1 - Math.pow(1 - t, 4), glide: (t) => (t < .5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2),
    land: (t) => { const s = 1.4; t -= 1; return 1 + (s + 1) * t * t * t + s * t * t; } };  // un seul petit dépassement : le pot chez le gagnant
  const CHIP = [[1000, "gold"], [500, "black"], [100, "blue"], [25, "red"], [5, "ivory"]];

  let root = null, table = null, stage = null, stage2d = null, game = null, v = null, shown = { gid: "", seq: -1 };
  let queue = [], running = false, tweens = new Set(), frame = 0, flying = [], cards = [], hide = new Set(), pre = null, seen = new Set(), token = 0;
  let mountId = 0, lastResults = null;

  // Faire la monnaie, plus gros jetons d'abord, puis casser le plus gros tant qu'il y a moins de 4 jetons : une mise a
  // toujours de l'épaisseur et de la couleur (1 000 = 1 noir + 5 bleus, pas un seul jeton doré). 15 jetons au plus.
  const VAL = Object.fromEntries(CHIP.map(([v, c]) => [c, v]));
  function chipsOf(amount) {
    const out = [];
    for (const [val, col] of CHIP) while (amount >= val && out.length < 40) { out.push(col); amount -= val; }
    if (amount > 0) out.push("ivory");
    for (let guard = 0; out.length < 4 && guard < 6; guard++) {
      const big = out.findIndex((c) => c !== "ivory"); if (big < 0) break;
      const v = VAL[out[big]], [sv, sc] = CHIP[CHIP.findIndex(([x]) => x === v) + 1];
      out.splice(big, 1, ...Array(v / sv).fill(sc));  // 1000 = 2 × 500, 500 = 5 × 100, 100 = 4 × 25, 25 = 5 × 5
    }
    return out.sort((x, y) => VAL[y] - VAL[x]).slice(0, 15);
  }
  const clone = (x) => (x == null ? x : JSON.parse(JSON.stringify(x)));
  function fromServer(p) {
    const r = p.results, shownBy = {};
    (r?.shown || []).forEach((s) => { shownBy[s.seat] = s; });
    const winners = new Set((r?.pots || []).flatMap((x) => (x.winners || []).map((w) => w.seat)));
    return {
      seats: p.seats.map((s) => ({ ...clone(s), hand: shownBy[s.seat]?.label || null, five: shownBy[s.seat]?.five || null })),
      board: clone(p.board || []), pots: livePots(p.pots), pot_total: p.pot_total || 0, results: clone(r), notice: p.notice || "",
      made: clone(p.me?.made), advice: clone(p.me?.advice), hole: clone(p.me?.hole || []), street: p.street,
      win: [...winners], five: r ? (r.shown || []).filter((s) => winners.has(s.seat)).flatMap((s) => s.five || []) : p.me?.made?.five || [],
    };
  }
  // Un pot qu'un seul joueur peut gagner n'est que sa mise non suivie, qui lui revient : jamais dessiné comme un pot.
  // (Le pot principal reste toujours : tout le monde couché, il n'a plus qu'un seul joueur et va être ramassé.)
  const livePots = (pots) => clone(pots || []).filter((x, k) => k === 0 || !(Array.isArray(x.seats) && x.seats.length === 1));
  // Immédiats (place, statut, absence…) : toujours lus du serveur, même pendant que la file joue.
  function mergeLive(p) {
    if (!v || v.seats.length !== p.seats.length) return (v = fromServer(p));
    p.seats.forEach((s, i) => {
      const o = v.seats[i];
      if (s.empty || o.empty || s.pid !== o.pid) { v.seats[i] = { ...clone(s), hand: null, five: null }; return; }
      for (const k of Object.keys(s)) if (!RETAINED_SEAT.includes(k)) o[k] = clone(s[k]);
    });
    return v;
  }

  // ── Ancres (coordonnées dans le cadre .pk-table) ─────────────────────────────────────────────────────────
  function rect(el) { if (!el || !table) return null; const a = el.getBoundingClientRect(), t = table.getBoundingClientRect(); return { x: a.left - t.left, y: a.top - t.top, w: a.width, h: a.height }; }
  const mid = (r) => (r ? { x: r.x + r.w / 2, y: r.y + r.h / 2 } : { x: 0, y: 0 });
  const bottom = () => game?.poker?.me?.seat ?? 0;
  function anchor(name, i, j = 0) {
    const q = (s) => root.querySelector(s);
    if (name === "stack") return i === bottom() ? mid(rect(q(".pk-who .pk-st"))) : mid(rect(q(`.pk-seat[data-seat="${i}"] .pk-av`)));
    // Jetons de la mise entre le montant et le centre du tapis (jamais sur le siège) : dessous dans la moitié haute,
    // dessus dans la moitié basse (ma mise comprise).
    if (name === "bet") { const r = rect(q(`.pk-bet[data-bet="${i}"]`)), f = mid(rect(q(".pk-felt"))); if (!r) return f;
      const cx = r.x + r.w / 2, cy = r.y + r.h / 2, dx = f.x - cx, dy = f.y - cy;
      void dx; return { x: cx, y: dy > 0 ? r.y + r.h + 13 : r.y - 13, dir: 0 }; }  // jamais en travers, vers le pot
    if (name === "pot") { const r = rect(q(".pk-pot")), b = rect(q(".pk-board")); const w = r?.w > 24 ? r : { x: b.x + b.w / 2 - 30, y: b.y - 26, w: 60, h: 22 }; return { x: w.x - 14 - 50 * (j || 0), y: w.y + w.h / 2, dir: -1 }; }
    if (name === "hole") { if (i === bottom()) return mid(rect(q(".pk-hole")) || rect(q(".pk-who"))); const r = rect(q(`.pk-seat[data-seat="${i}"] .pk-av`)); return r ? { x: r.x + r.w * .85, y: r.y + r.h * .8 } : { x: 0, y: 0 }; }
    if (name === "mine") { const c = q(`.pk-hole .pk-card:nth-child(${i + 1})`); if (c) return mid(rect(c)); const h = mid(rect(q(".pk-hole"))); return { x: h.x - 16 + 32 * i, y: h.y }; }
    if (name === "board") return mid(rect(q(`.pk-board > :nth-child(${i + 1})`)));
    if (name === "deck") {
      const f = mid(rect(q(".pk-felt"))), b = game?.poker?.button;
      const s = b == null ? null : b === bottom() ? anchor("stack", b) : mid(rect(q(`.pk-seat[data-seat="${b}"] .pk-av`)));
      return s ? { x: s.x + (f.x - s.x) * .32, y: s.y + (f.y - s.y) * .32 } : f;
    }
    if (name === "muck") { const f = rect(q(".pk-felt")); return { x: f.x + f.w * .5, y: f.y + f.h * .72 }; }
    return { x: 0, y: 0 };
  }
  const cardW = () => parseFloat(getComputedStyle(root).getPropertyValue("--cw")) || 40;

  // ── Piles : celles de la vue retenue (mises, pots) + celles qui volent ─────────────────────────────────────
  function staticPiles() {
    if (!v || !root) return [];
    const out = [];
    v.seats.forEach((s, i) => { if (s.bet > 0 && !hide.has("b" + i)) out.push({ key: "b" + i, amount: s.bet, ...anchor("bet", i), lift: 0, alpha: 1 }); });
    const pots = (v.pots || []).filter((x) => x.amount > 0);
    pots.forEach((x, k) => { if (!hide.has("p" + x.id) && !hide.has("pots")) out.push({ key: "p" + x.id, amount: x.amount, ...anchor("pot", 0, k), lift: 0, alpha: 1 }); });
    return out;
  }
  function paint() {
    if (!root) return;
    // Au-delà de 5 jetons, la pile se range en colonnes côte à côte (pot, tapis poussé) : on voit les piles se former.
    const piles = [...staticPiles(), ...flying, ...(pre?.pile ? [pre.pile] : [])].flatMap((p) => {
      const chips = chipsOf(p.amount), cols = Math.min(3, Math.ceil(chips.length / 5));
      if (cols < 2) return [{ ...p, chips }];
      // Mise et pot : les colonnes s'alignent vers l'extérieur (dir), jamais sous la pastille du montant ; en vol, centrées.
      return [...Array(cols)].map((_, k) => ({ ...p, key: p.key + ":" + k, x: p.x + (p.dir ? p.dir * k : k - (cols - 1) / 2) * 23, y: p.y + (k % 2) * 3,
        chips: chips.filter((_, j) => j % cols === k) }));
    });
    (stage || stage2d).draw(piles, cards, cardW());
  }
  function loop(now) {
    frame = 0;
    for (const tw of [...tweens]) {
      const t = Math.min(1, (now - tw.t0) / tw.ms);
      tw.fn(tw.ease(t));
      if (t >= 1) { tweens.delete(tw); tw.done(); }
    }
    paint();
    if (tweens.size) frame = requestAnimationFrame(loop);
  }
  function tween(ms, fn, ease = EASE.arrive) {
    return new Promise((done) => {
      if (ms <= 0 || reduced() || !root) { fn(1); done(); paint(); return; }
      tweens.add({ t0: performance.now(), ms, fn, ease, done });
      if (!frame) frame = requestAnimationFrame(loop);
    });
  }
  const wait = (ms) => new Promise((r) => setTimeout(r, Math.max(0, ms)));
  // Une pile qui vole de a vers b, en arc léger (la hauteur vit dans `lift` : la 3D la lève, le 2D la monte).
  function flyPile(amount, a, b, ms, opt = {}) {
    const p = { key: "f" + Math.random(), amount, x: a.x, y: a.y, lift: 0, alpha: 1 };
    flying.push(p);
    return tween(ms, (t) => {
      p.x = a.x + (b.x - a.x) * t; p.y = a.y + (b.y - a.y) * t; p.lift = Math.sin(Math.PI * Math.min(1, t)) * (opt.arc ?? 10);
      if (opt.fade) p.alpha = 1 - Math.max(0, (t - .7) / .3);
    }, opt.ease || EASE.arrive).then(() => { if (!opt.keep) flying = flying.filter((x) => x !== p); return p; });
  }
  // Une carte qui vole (dos, ou face publique / la mienne seulement), avec retournement facultatif.
  function flyCard(face, a, b, ms, opt = {}) {
    const c = { face: face || null, x: a.x, y: a.y, rot: opt.rot0 ?? 180, flip: opt.flip ? 0 : face ? 1 : 0, scale: opt.scale || 1, alpha: 1, lift: 0 };
    cards.push(c);
    return tween(ms, (t) => {
      c.x = a.x + (b.x - a.x) * t; c.y = a.y + (b.y - a.y) * t; c.rot = (opt.rot0 ?? 180) * (1 - t) + (opt.rot1 || 0) * t;
      c.lift = Math.sin(Math.PI * t) * 8;
      if (opt.fade) c.alpha = 1 - Math.max(0, (t - .6) / .4);
    }).then(async () => {
      if (opt.flip) { await tween(opt.flipMs || 220, (t) => { c.flip = t; c.lift = Math.sin(Math.PI * t) * 4; }, EASE.glide); }
      if (!opt.keep) cards = cards.filter((x) => x !== c);
      return c;
    });
  }
  const clearCards = () => { cards = []; paint(); };

  // ── Application d'une entrée du journal à la vue retenue ───────────────────────────────────────────────────
  function apply(e) {
    const s = v.seats[e.seat];
    switch (e.k) {
      case "hand":
        v.seats.forEach((x) => { if (!x.empty) Object.assign(x, { bet: 0, did: null, shown: null, hand: null, five: null, folded: false, allin: false, cards: 0, blind: null, flip: false }); });
        Object.assign(v, { board: [], pots: [], pot_total: 0, results: null, win: [], notice: "", made: null, advice: null, hole: [], five: [], fresh: [], street: "preflop" });
        break;
      case "post": if (s) Object.assign(s, { bet: e.bet, stack: e.stack, blind: e.blind, allin: !!e.allin, did: e.allin ? { k: "allin" } : s.did }); v.pot_total += e.amount || 0; break;
      case "check": if (s) s.did = { k: "check" }; break;
      case "fold": if (s) Object.assign(s, { did: { k: "fold" }, folded: true, cards: 0 }); break;
      case "call": case "bet": case "raise":
        if (s) Object.assign(s, { did: { k: e.allin ? "allin" : e.k, to: e.to }, bet: e.bet, stack: e.stack, allin: !!e.allin });
        v.pot_total += e.amount || 0; break;
      case "collect":
        v.seats.forEach((x) => { if (!x.empty) { x.bet = 0; x.blind = null; if (!["fold", "allin"].includes(x.did?.k)) x.did = null; } });
        v.pots = livePots(e.pots); v.pot_total = e.pot_total ?? v.pot_total; break;
      case "board": v.board = [...v.board, ...(e.cards || [])]; v.street = e.street; v.fresh = e.cards || []; v.made = null; v.advice = null; break;  // jamais le nom d'une main d'avant ces cartes
      case "show": if (s) Object.assign(s, { shown: e.cards, hand: e.label, flip: true }); break;
      case "muck": if (s) s.cards = 0; break;
      case "uncalled": if (s) { s.stack = e.stack; s.bet = Math.max(0, (s.bet || 0) - e.amount); } v.pot_total -= e.amount || 0; break;
      case "award":
        (e.winners || []).forEach((w) => { if (v.seats[w.seat]) v.seats[w.seat].stack = w.stack; v.win = [...new Set([...(v.win || []), w.seat])]; });
        v.pots = (v.pots || []).filter((x) => x.id !== e.pot); v.pot_total = Math.max(0, v.pot_total - (e.amount || 0));
        // Résultat de CETTE main (gardé même si le serveur a déjà donné la suivante) : phrase et 5 cartes des gagnants.
        if (lastResults && (lastResults.pots || []).some((p) => (p.winners || []).some((w) => (e.winners || []).some((x) => x.seat === w.seat && x.amount === w.amount)))) {
          v.results = lastResults;
          v.five = (lastResults.shown || []).filter((x) => v.win.includes(x.seat)).flatMap((x) => x.five || []);
        }
        break;
      case "notice": v.notice = e.text || ""; break;
      case "deal": (e.order || []).forEach((x) => { if (v.seats[x]) v.seats[x].cards = e.per || 2; }); v.hole = clone(game?.poker?.me?.hole || []); break;  // sans vol (mouvement réduit, saut)
      case "sit": case "rebuy": case "stand": case "back": case "away": if (s && e.stack != null) s.stack = e.stack; break;
    }
  }

  // ── Une séquence par entrée ────────────────────────────────────────────────────────────────────────────────
  const sfx = (k) => { try { window.GameAudio?.sfx?.(k); } catch {} };
  const draw = () => { window.Poker?.draw(v); paint(); };
  async function run(e, speed) {
    const ms = (x) => x / speed, me = bottom(), mine = e.seat === me && game?.poker?.me?.seat != null;
    const matchPre = pre && e.seat === pre.seat && ["call", "bet", "raise"].includes(e.k);
    if (reduced() || speed > 50) {
      apply(e); draw();
      if (e.k === "award") { halo(e); sayAward(e, me); return wait(speed > 50 ? 0 : 1600); }  // mouvement réduit : le moment reste, sans vol
      return wait(speed > 50 ? 0 : 150);
    }
    switch (e.k) {
      case "post": {
        sfx("chips");
        await flyPile(e.amount, anchor("stack", e.seat), anchor("bet", e.seat), ms(300), { arc: 8 });
        apply(e); draw(); return wait(ms(120));
      }
      case "deal": {
        const order = e.order || [], per = e.per || 2, n = order.length * per, gap = Math.min(55, 800 / Math.max(1, n));
        const deck = anchor("deck"), jobs = [];
        for (let k = 0; k < per; k++) order.forEach((seat, j) => {
          const idx = k * order.length + j;
          jobs.push(wait(ms(idx * gap)).then(() => {
            sfx("card");
            const dest = seat === me && game?.poker?.me?.seat != null ? anchor("mine", k) : anchor("hole", seat);
            return flyCard(null, deck, dest, ms(260), { rot0: 180, rot1: seat === me ? 0 : 12, scale: seat === me ? 1.25 : .45, keep: false })
              .then(() => { const s = v.seats[seat]; if (s && seat !== me) { s.cards = (s.cards || 0) + 1; window.Poker?.draw(v); } });
          }));
        });
        await Promise.all(jobs);
        order.forEach((seat) => { if (v.seats[seat]) v.seats[seat].cards = per; });
        v.hole = clone(game?.poker?.me?.hole || []); v.holeFresh = true; sfx("flip");
        draw(); setTimeout(() => { if (v) { v.holeFresh = false; window.Poker?.draw(v); } }, 400);
        return wait(ms(220));
      }
      case "check": sfx("toc"); apply(e); draw(); return wait(ms(220));
      case "fold": case "muck": {
        sfx("slide");
        const n = Math.min(4, v.seats[e.seat]?.cards || 0);
        if (!mine && n) { v.seats[e.seat].cards = 0; window.Poker?.draw(v); await Promise.all([...Array(n)].map((_, k) => flyCard(null, anchor("hole", e.seat), anchor("muck"), ms(320), { rot0: 10 * k, rot1: 15 + 10 * k, scale: .45, fade: true }))); }
        apply(e); draw(); return wait(ms(80));
      }
      case "call": case "bet": case "raise": {
        sfx("chips");
        if (matchPre) { const p = pre; pre = null; apply(e); draw(); flying = flying.filter((x) => x !== p.pile); paint(); return wait(ms(250)); }
        if (e.allin) { await wait(ms(80)); }
        await flyPile(e.amount, anchor("stack", e.seat), anchor("bet", e.seat), ms(e.allin ? 420 : 320), { arc: e.allin ? 14 : 10 });
        apply(e); draw(); return wait(ms(e.allin ? 180 : 80));
      }
      case "collect": {
        sfx("chips");
        const from = v.seats.map((s, i) => (s.bet > 0 ? [i, s.bet] : null)).filter(Boolean), pot = anchor("pot");
        from.forEach(([i]) => hide.add("b" + i));
        v.seats.forEach((x) => { if (!x.empty) { x.bet = 0; } }); window.Poker?.draw(v);
        hide.add("pots");
        await Promise.all(from.map(([i, amt], k) => wait(ms(40 * k)).then(() => flyPile(amt, anchor("bet", i), pot, ms(380), { arc: 6, ease: EASE.glide }))));
        hide.clear(); apply(e); draw(); return wait(ms(80));
      }
      case "board": {
        const cs = e.cards || [], start = v.board.length, deck = anchor("deck");
        if (e.burn) flyCard(null, deck, anchor("muck"), ms(150), { scale: .5, fade: true });
        sfx("card");
        await Promise.all(cs.map((c, k) => wait(ms(k * 90)).then(() => flyCard(c, deck, anchor("board", start + k), ms(cs.length > 1 ? 300 : 240), { rot0: 90, rot1: 0, flip: true, flipMs: ms(260) }))));
        sfx("flip"); apply(e); draw(); setTimeout(() => { if (v) { v.fresh = []; window.Poker?.draw(v); } }, 350);
        return wait(ms(120));
      }
      case "show": sfx("flip"); apply(e); draw(); setTimeout(() => { const s = v?.seats[e.seat]; if (s) { s.flip = false; window.Poker?.draw(v); } }, 320); return wait(ms(260));
      case "uncalled": {
        sfx("chips"); hide.add("b" + e.seat); paint();
        await flyPile(e.amount, anchor("bet", e.seat), anchor("stack", e.seat), ms(300), { fade: true });
        hide.clear(); apply(e); draw(); return;
      }
      case "award": {
        sfx("chips");
        const ws = e.winners || [];
        hide.add("p" + e.pot);
        // Gros pot : la lampe se réchauffe un peu quand il part (c'est tout).
        if (e.amount >= 50 * (game?.poker?.table?.blinds?.bb || 10)) stage?.warm?.(600);
        // Le pot glisse et se pose DEVANT le gagnant (la pile reste là, on la voit), puis fond dans son tapis.
        const from = anchor("pot", 0, Math.max(0, (v.pots || []).findIndex((x) => x.id === e.pot)));
        const landed = await Promise.all(ws.map((w) => flyPile(w.amount, from, anchor("bet", w.seat), ms(650), { arc: 16, ease: EASE.land, keep: true })));
        v.pots = (v.pots || []).filter((x) => x.id !== e.pot); draw();
        sayAward(e, me);
        if (ws.some((w) => w.seat === me && game?.poker?.me?.seat != null)) { try { haptic([30, 40, 30]); } catch {} }
        await wait(ms(600));
        await Promise.all(landed.map((p, k) => { const to = anchor("stack", ws[k].seat), a = { x: p.x, y: p.y };
          return tween(ms(320), (t) => { p.x = a.x + (to.x - a.x) * t; p.y = a.y + (to.y - a.y) * t; p.alpha = 1 - t * t; }, EASE.glide); }));
        flying = flying.filter((x) => !landed.includes(x));
        hide.clear(); apply(e); halo(e); draw();
        return wait(ms(450));
      }
      default: apply(e); draw(); return wait(0);
    }
  }
  function halo() { draw(); }
  function sayAward(e, me) {
    const ws = e.winners || [];
    if (ws.length === 1) say(ws[0].seat === me && game?.poker?.me?.seat != null ? `Tu ramasses ${window.Poker.fmt(ws[0].amount)}` : `${game.poker.seats[ws[0].seat]?.name || "?"} ramasse ${window.Poker.fmt(ws[0].amount)}`);
  }
  let sayTimer = 0;
  function say(t) {
    const el = root?.querySelector(".pk-toast"); if (!el) return;
    el.textContent = t; el.classList.add("pk-on"); clearTimeout(sayTimer);
    sayTimer = setTimeout(() => el.classList.remove("pk-on"), 1800);
    const live = root.querySelector(".pk-live"); if (live) live.textContent = t;
  }

  // ── La file ──────────────────────────────────────────────────────────────────────────────────────────────
  const est = () => queue.reduce((a, e) => a + (DUR[e.k] || 0), 0);
  function speedNow() {
    const p = game?.poker, left = est();
    if (!p || document.hidden) return 1e9;
    if (p.me?.my_turn && left > 600) return Math.max(1, left / 600);
    if (p.to_act != null && left > 5000) return 1e9;  // quelqu'un attend : saut au dernier état
    if (p.to_act != null && left > 2500) return 2;
    return 1;
  }
  async function pump() {
    if (running) return;
    running = true;
    const my = token;
    try {
      while (queue.length && my === token) {
        let sp = speedNow();
        // Saut au dernier état, SAUF le ramassage du pot : on saute jusqu'à lui, il se joue, la main suivante attend.
        if (sp >= 1e9) {
          const i = queue.findIndex((x) => x.k === "award");
          if (i < 0 || document.hidden) { queue = []; break; }
          queue.splice(0, i).forEach((x) => apply(x)); draw();
        }
        const e = queue.shift();
        if (e.k === "award") sp = game?.poker?.me?.my_turn ? 2 : 1;  // à mon tour : plus court, jamais escamoté
        // Mains jetées à l'abattage : toutes ensemble (7 jetées l'une après l'autre retardaient le pot de près de 3 s).
        if (e.k === "muck") { const batch = [e]; while (queue[0]?.k === "muck") batch.push(queue.shift()); await Promise.all(batch.map((x) => run(x, Math.min(sp, 50)))); continue; }
        await run(e, Math.min(sp, 50));
        if (queue.length && ["call", "bet", "raise", "check", "fold"].includes(e.k) && ["call", "bet", "raise", "check", "fold"].includes(queue[0].k) && sp < 2) await wait(250 - (DUR[e.k] || 0));
      }
    } finally {
      running = false;
      if (my === token && game?.poker) { v = fromServer(game.poker); flying = []; cards = []; hide.clear(); draw(); }
    }
  }
  function accept(g) {
    game = g;
    const p = g.poker;
    if (!p || !root) return;
    if (p.results) lastResults = clone(p.results);
    const log = p.log || [];
    const first = shown.gid !== g.id || shown.seq < 0;
    const fresh = log.filter((e) => e.n > shown.seq);
    const gap = !first && fresh.length && log[0].n > shown.seq + 1;
    const offscreen = document.hidden || !document.body.classList.contains("pk-full");
    if (first || gap || offscreen || p.seq < shown.seq) {
      token++; queue = []; flying = []; cards = []; hide.clear(); pre = null;
      v = fromServer(p);
      shown = { gid: g.id, seq: p.seq ?? 0 }; save();
      draw(); return;
    }
    if (!fresh.length && !running && !queue.length) { v = fromServer(p); draw(); return; }
    mergeLive(p);
    queue.push(...fresh);
    shown.seq = p.seq ?? fresh[fresh.length - 1].n; save();
    window.Poker?.draw(v);
    pump();
  }
  function save() { try { sessionStorage.setItem("vp-pk-shown", JSON.stringify(shown)); } catch {} }

  // Mon coup s'anime au toucher : les jetons partent avant la réponse ; refus → ils reviennent (250 ms).
  function prePlay(seat, k, added, to) {
    if (!root || reduced() || !(added > 0) || seat == null) return null;
    const p = { seat, k, to, pile: null };
    const a = anchor("stack", seat), b = anchor("bet", seat);
    p.pile = { key: "pre", amount: added, x: a.x, y: a.y, lift: 0, alpha: 1 };
    tween(300, (t) => { p.pile.x = a.x + (b.x - a.x) * t; p.pile.y = a.y + (b.y - a.y) * t; p.pile.lift = Math.sin(Math.PI * t) * 10; });
    pre = p;
    sfx("chips");
    return p;
  }
  function unPlay(p) {
    if (!p || pre !== p) return;
    const a = { x: p.pile.x, y: p.pile.y }, b = anchor("stack", p.seat);
    tween(250, (t) => { p.pile.x = a.x + (b.x - a.x) * t; p.pile.y = a.y + (b.y - a.y) * t; }).then(() => { if (pre === p) pre = null; paint(); });
  }

  // ── Rendus ───────────────────────────────────────────────────────────────────────────────────────────────
  // Repli 2D : jetons en disques CSS, cartes « fantômes » DOM ; seuls transform et opacity bougent.
  const COLORS = { gold: ["#d99a2b", "#fff7e0", "#8a5a12"], black: ["#1f1f25", "#d99a2b", "#000"], blue: ["#1d4e89", "#f3efe4", "#0f2c50"], red: ["#b3263a", "#f3efe4", "#6d1422"], ivory: ["#ece6d6", "#b9ae95", "#9c937c"] };
  function makeStage2d(layer, flyLayer) {
    const els = new Map(), cardEls = [];
    return {
      draw(piles, cs, cw) {
        const keep = new Set();
        for (const p of piles) {
          let el = els.get(p.key);
          const sig = p.chips.slice(0, 8).join(",");
          if (!el) { el = document.createElement("div"); el.className = "pk-pile"; layer.append(el); els.set(p.key, el); }
          if (el._sig !== sig) { el._sig = sig; el.innerHTML = p.chips.slice(0, 8).reverse().map((c, k, a) => { const [a1, a2, a3] = COLORS[c]; return `<i style="--c:${a1};--s:${a2};--e:${a3};top:${-(a.length - 1 - k) * 3}px"></i>`; }).join(""); }
          el.style.transform = `translate(${p.x - 11}px, ${p.y - 11 - p.lift}px)`; el.style.opacity = p.alpha;
          keep.add(p.key);
        }
        for (const [k, el] of els) if (!keep.has(k)) { el.remove(); els.delete(k); }
        while (cardEls.length < cs.length) { const el = document.createElement("div"); el.className = "pk-fly"; flyLayer.append(el); cardEls.push(el); }
        cardEls.forEach((el, k) => {
          const c = cs[k];
          if (!c) { el.hidden = true; return; }
          el.hidden = false;
          const faceUp = c.face && c.flip >= .5, sig = faceUp ? c.face : "back";
          if (el._sig !== sig) { el._sig = sig; el.innerHTML = window.Poker.cardHtml(faceUp ? c.face : null); }
          const w = cw * c.scale, sx = Math.abs(Math.cos(Math.PI * c.flip)) || .02;
          el.style.transform = `translate(${c.x - w / 2}px, ${c.y - w * .7 - c.lift}px) rotate(${c.rot}deg) scaleX(${c.face ? sx : 1})`;
          el.style.setProperty("--w", w + "px"); el.style.opacity = c.alpha;
        });
      },
      layout() {}, dispose() { els.forEach((e) => e.remove()); cardEls.forEach((e) => e.remove()); },
    };
  }
  function webglOk() { try { const c = document.createElement("canvas"); return !!(c.getContext("webgl2") || c.getContext("webgl")); } catch { return false; } }
  async function load3d(my) {
    if (!webglOk() || new URLSearchParams(location.search).has("pk2d")) return;
    try {
      const { createScene } = await import("/static/poker-scene.js?v=3");
      if (my !== mountId || !root) return;
      const canvas = document.createElement("canvas");
      canvas.className = "pk-canvas"; canvas.setAttribute("aria-hidden", "true");
      table.prepend(canvas);
      const sc = await createScene(canvas, table, root.querySelector(".pk-felt"), { lost: () => fallback(), slow: () => fallback() });
      if (my !== mountId || !root || !sc) { sc?.dispose(); canvas.remove(); return; }
      stage = sc; root.classList.add("pk-3d"); root.querySelector(".pk-chips2d").hidden = true;
      stage2d.draw([], [], 40);
      window.__pkMode = "3d";
      paint();
    } catch (err) { console.info("Poker : repli 2D", err?.message || err); }
  }
  function fallback() {
    if (!stage || !root) return;
    try { stage.dispose(); } catch {}
    stage = null; root.classList.remove("pk-3d"); root.querySelector(".pk-chips2d").hidden = false;
    root.querySelector(".pk-canvas")?.remove(); window.__pkMode = "2d"; paint();
  }
  function start(r, g) {
    stop();
    root = r; table = r.querySelector(".pk-table"); game = g;
    try { const s = JSON.parse(sessionStorage.getItem("vp-pk-shown") || "null"); shown = { gid: "", seq: -1 }; void s; } catch {}
    stage2d = makeStage2d(r.querySelector(".pk-chips2d"), table);
    window.__pkMode = "2d";
    const my = ++mountId;
    setTimeout(() => load3d(my), 0);
  }
  function stop() {
    token++; mountId++;
    cancelAnimationFrame(frame); frame = 0;
    tweens.forEach((t) => t.done()); tweens.clear();
    try { stage?.dispose(); } catch {}
    try { stage2d?.dispose(); } catch {}
    stage = stage2d = null; root = table = null; queue = []; flying = []; cards = []; v = null; running = false; pre = null;
    shown = { gid: "", seq: -1 };
  }
  function layout() { stage?.layout(); if (v) paint(); }
  const once = (k) => (seen.has(k) ? false : (seen.add(k), true));
  document.addEventListener("visibilitychange", () => { if (document.hidden) { token++; queue = []; tweens.forEach((t) => t.done()); tweens.clear(); cancelAnimationFrame(frame); frame = 0; } });

  return { start, stop, accept, layout, prePlay, unPlay, once, chipsOf, get view() { return v; }, get busy() { return running || tweens.size > 0; }, _clearCards: clearCards };
})();

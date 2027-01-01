// 🎬 Poker, chef d'orchestre des animations (30.12, v3 01.01) : une file unique, jamais bloquante, qui joue le journal
// public (`poker.log`) dans l'ordre. La scène (tapis, piles, pot, tableau, mains montrées, montants) suit le DERNIER
// événement joué, pas l'état final : la river n'apparaît pas avant d'avoir été retournée. Les commandes, elles, suivent
// le serveur tout de suite (poker.js). Deux rendus pour les mêmes verbes : la scène 3D (poker-scene.js, WebGL) ou le
// repli 2D (DOM). Le suspense vient du TEMPS (SPEC-v3 § 5) : flop carte par carte, mains montrées l'une après l'autre,
// verdict, palier selon la main gagnante, puis les pots. Rien de tout ça n'est escamoté, sauf onglet caché.
window.PokerFx = (() => {
  const reduced = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
  // La partition, en secondes : copie EXACTE de TEMPO dans app/poker.py (tests/test_poker_tempo.py compare les deux).
  const TEMPO = {
    collect: 0.46, flop: 1.16, flop_runout: 1.66, street: 0.60, river_slow: 1.97, hold: 0.90,
    sweat: 0.50, reveal_min: 0.32, reveal_max: 0.75, reveal_total: 2.6, verdict: 0.45,
    tier: [0, 0, 0.45, 0.50, 0.80, 0.80, 1.50, 1.30, 1.80, 2.00], cooler: 0.90, river: 1.00, split: 0.30,
    award: 1.35, merge: 0.25, award_max: 4.0, bust: 1.20, lag: 1.00, read: 2.5, read_help: 3.5,
    pause_max: 18.0, floor: 7.0, floor_showdown: 9.0,
    reveal_until: { flop: 1.2, turn: 0.6, river: 0.6 },
  };
  // River à suspense, souffle, lampe, reflet et plaques : gardés sous réserve de la revue de conformité (SPEC-v3 § 9.4).
  // Faute d'accord : false (river normale, aucune plaque, aucune lampe).
  const TENSION = true;
  const revealEach = (n) => 1000 * Math.min(TEMPO.reveal_max, Math.max(TEMPO.reveal_min, TEMPO.reveal_total / Math.max(1, n)));  // une main toutes les … ms
  const S = (x) => Math.round(x * 1000);
  const RETAINED_SEAT = ["stack", "bet", "did", "shown", "cards", "folded", "allin", "blind"];
  const DUR = { hand: 200, post: 420, deal: 1100, check: 220, fold: 320, call: 400, bet: 400, raise: 400, collect: S(TEMPO.collect),
    board: S(TEMPO.street), show: 650, uncalled: 300, award: S(TEMPO.award), muck: 200, bust: S(TEMPO.bust), broke: S(TEMPO.bust), discard: 400 };
  // Jamais compressés (SPEC-v3 § 5.7) : ×1,25 au plus à mon tour, et sautés seulement onglet caché ou une main entière de retard.
  const HARD = new Set(["deal", "board", "show", "muck", "award", "bust", "broke", "collect", "discard"]);
  function bez(x1, y1, x2, y2) {
    const f = (t, a, b) => 3 * a * t * (1 - t) * (1 - t) + 3 * b * t * t * (1 - t) + t * t * t;
    return (x) => { if (x <= 0 || x >= 1) return x; let lo = 0, hi = 1, t = x; for (let i = 0; i < 22; i++) { t = (lo + hi) / 2; if (f(t, x1, x2) < x) lo = t; else hi = t; } return f(t, y1, y2); };
  }
  const EASE = { arrive: bez(.16, 1, .3, 1), glide: bez(.4, 0, .2, 1), slow: bez(.45, 0, .2, 1), land: bez(.34, 1.28, .64, 1) };  // land : un seul petit dépassement, la pile qui se pose
  const CHIP = [[1000, "gold"], [500, "black"], [100, "blue"], [25, "red"], [5, "ivory"]];

  let root = null, table = null, stage = null, stage2d = null, game = null, v = null, shown = { gid: "", seq: -1 };
  let queue = [], running = false, tweens = new Set(), frame = 0, flying = [], cards = [], hide = new Set(), pre = null, seen = new Set(), token = 0;
  let mountId = 0, resultsBy = {}, verdictDone = -1, hapticHand = -1, showGap = 0, skipFn = null;
  // Qui était assis à chaque place pendant la main que la scène joue : le journal (sortie du tournoi, pot ramassé) parle
  // d'une place que le serveur a pu déjà vider, ou redonner, entre-temps. Remis à zéro au début de chaque main jouée.
  let gone = {};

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
  const cid = (c) => (c && typeof c === "object" ? c.id : c);
  function fromServer(p) {
    const r = p.results, shownBy = {};
    (r?.shown || []).forEach((s) => { shownBy[s.seat] = s; });
    const winners = new Set((r?.pots || []).flatMap((x) => (x.winners || []).map((w) => w.seat)));
    const main = (r?.pots || []).find((x) => x.id === 0);
    const five = r ? (main?.winners || []).flatMap((w) => shownBy[w.seat]?.five || []) : p.me?.made?.five || [];
    return {
      hand_no: p.hand_no, seats: p.seats.map((s) => ({ ...clone(s), hand: shownBy[s.seat]?.label || null, five: shownBy[s.seat]?.five || null })),
      board: clone(p.board || []), pots: livePots(p.pots), pot_total: p.pot_total || 0, results: clone(r), notice: p.notice || "",
      made: clone(p.me?.made), advice: clone(p.me?.advice), hole: clone(p.me?.hole || []), street: p.street,
      win: [...winners], five: r?.uncontested ? [] : five, lead: [], labels: {}, fx: {}, fxd: {}, out: [], tail: "", say: "",
    };
  }
  // L'état du serveur, sans perdre ce que la scène a déjà dit pour CETTE main (élimination, meneur du déroulé à tapis).
  function rebase(p) {
    const keep = v && v.hand_no === p.hand_no ? { tail: v.tail, out: v.out, lead: v.lead, labels: v.labels, runout: v.runout, hands: v.seats.map((s) => s.hand) } : null;
    v = fromServer(p);
    if (keep) {
      const { hands, ...rest } = keep;
      Object.assign(v, rest);
      // Tapis : le nom des mains montrées reste (le serveur ne le redit qu'à l'abattage).
      if (!v.results) v.seats.forEach((s, i) => { if (s.shown) s.hand = keep.labels[s.seat] ?? hands[i] ?? s.hand; }); else v.lead = [];
    }
    return v;
  }
  // Un pot qu'un seul joueur peut gagner n'est que sa mise non suivie, qui lui revient : jamais dessiné comme un pot.
  // (Le pot principal reste toujours : tout le monde couché, il n'a plus qu'un seul joueur et va être ramassé.)
  const livePots = (pots) => clone(pots || []).filter((x, k) => k === 0 || !(Array.isArray(x.seats) && x.seats.length === 1));
  // Immédiats (place, statut, absence…) : toujours lus du serveur, même pendant que la file joue.
  function mergeLive(p) {
    if (!v || v.seats.length !== p.seats.length) return rebase(p);
    p.seats.forEach((s, i) => {
      const o = v.seats[i];
      if (s.empty || o.empty || s.pid !== o.pid) { if (!o.empty && o.name) gone[i] = o.name; v.seats[i] = { ...clone(s), hand: null, five: null }; return; }
      for (const k of Object.keys(s)) if (!RETAINED_SEAT.includes(k)) o[k] = clone(s[k]);
    });
    return v;
  }

  // ── Ancres (coordonnées dans le cadre .pk-table) ─────────────────────────────────────────────────────────
  function rect(el) { if (!el || !table) return null; const a = el.getBoundingClientRect(), t = table.getBoundingClientRect(); return { x: a.left - t.left, y: a.top - t.top, w: a.width, h: a.height }; }
  const mid = (r) => (r ? { x: r.x + r.w / 2, y: r.y + r.h / 2 } : { x: 0, y: 0 });
  const bottom = () => game?.poker?.me?.seat ?? 0;
  const seated = () => game?.poker?.me?.seat != null;
  function anchor(name, i, j = 0) {
    const q = (s) => root.querySelector(s);
    if (name === "stack") return i === bottom() ? mid(rect(q(".pk-who .pk-st"))) : mid(rect(q(`.pk-seat[data-seat="${i}"] .pk-av`)));
    // Jetons de la mise entre le montant et le centre du tapis (jamais sur le siège) : dessous dans la moitié haute,
    // dessus dans la moitié basse (ma mise comprise).
    if (name === "bet") { const r = rect(q(`.pk-bet[data-bet="${i}"]`)), f = mid(rect(q(".pk-felt"))); if (!r) return f;
      const cx = r.x + r.w / 2, cy = r.y + r.h / 2, side = +q(`.pk-bet[data-bet="${i}"]`).dataset.side || 0;
      if (side) return { x: side < 0 ? r.x - 13 : r.x + r.w + 13, y: cy, dir: side };  // place du milieu d'un côté : à côté
      return { x: cx, y: f.y - cy > 0 ? r.y + r.h + 13 : r.y - 13, dir: 0 }; }  // jamais en travers, vers le pot
    if (name === "pot") { const r = rect(q(".pk-pot")), b = rect(q(".pk-board")); const w = r?.w > 24 ? r : { x: b.x + b.w / 2 - 30, y: b.y - 26, w: 60, h: 22 };
      // 7 places et plus : le nom d'une main d'un siège de côté arrive jusqu'au pot, la pile se pose AU-DESSUS de la pastille
      if (root.classList.contains("pk-crowd")) return { x: w.x + w.w / 2 - 50 * (j || 0), y: w.y - 14, dir: 0 };
      return { x: w.x - 14 - 50 * (j || 0), y: w.y + w.h / 2 - 8, dir: -1 }; }  // - 8 : la pile ne mord pas sur le tableau, même quand ses cartes gagnantes se lèvent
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
  // Mouvement réduit : rien ne vole, la pile reste où elle est pendant une attente de même durée, puis change en fondu.
  const hideKey = (k) => { if (!reduced()) hide.add(k); };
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
  // Mouvement réduit : même durée, sans mouvement (une attente, puis l'état final).
  function tween(ms, fn, ease = EASE.arrive) {
    return new Promise((done) => {
      if (ms <= 0 || !root) { fn(1); done(); paint(); return; }
      if (reduced()) { setTimeout(() => { if (root) { fn(1); paint(); } done(); }, ms); return; }
      tweens.add({ t0: performance.now(), ms, fn, ease, done });
      if (!frame) frame = requestAnimationFrame(loop);
    });
  }
  const wait = (ms) => new Promise((r) => setTimeout(r, Math.max(0, ms)));
  // Attente qu'un toucher sur la table termine (palier, plaques) : l'état final tout de suite, le serveur ne change rien.
  function hold(ms) {
    return new Promise((res) => {
      const t = setTimeout(done, Math.max(0, ms));
      function done() { clearTimeout(t); if (skipFn === done) skipFn = null; res(); }
      skipFn = done;
    });
  }
  // Une pile qui vole de a vers b, en arc léger (la hauteur vit dans `lift` : la 3D la lève, le 2D la monte).
  // Autant que possible, jamais à travers le tableau (cartes ou cases vides) : une pile qui devrait le traverser (places du
  // bas vers le pot, pot vers un gagnant du bas) en fait le tour, en courbe douce (Catmull-Rom par ses coins), par le côté
  // où aucun joueur n'est assis. Chaque chemin reçoit une note :
  // le tableau compte 4 fois plus que les noms et actions des sièges (hors ceux de la place d'où elle part ou où elle va).
  // La phrase du gagnant (déjà écrite quand le pot part) compte comme le tableau : le tour passe au-delà des deux, jamais
  // à travers ses mots (vidéos du 01.01 : « Zoé gagne avec un carré… » traversée en 0,2 s).
  function around(a, b, amount, arc, skip = []) {
    const b0 = rect(root.querySelector(".pk-board"));
    if (!b0 || b0.w < 10) return null;
    const r = { ...b0, y: b0.y - 11, h: b0.h + 11 };  // cartes gagnantes levées (jusqu'à 11 px, .pk-up)
    const words = lineWords(), o = words.reduce((u, w) => { const x = Math.min(u.x, w.x), y = Math.min(u.y, w.y);
      return { x, y, w: Math.max(u.x + u.w, w.x + w.w) - x, h: Math.max(u.y + u.h, w.y + w.h) - y }; }, r);  // tableau + phrase
    // pile de 22 px, en 1 à 3 colonnes de 23 px (dessin plus bas) ; ses jetons empilés montent de 3 px chacun
    const n = chipsOf(amount).length, cols = Math.min(3, Math.ceil(n / 5)), side = 13 + (cols - 1) * 11.5;
    const up = 12 + (Math.min(8, Math.ceil(n / Math.max(1, cols))) - 1) * 3;
    const near = (q, o) => Math.hypot(q.x - (o.x + o.w / 2), q.y - (o.y + o.h / 2)) < 48;
    const seats = [...root.querySelectorAll(".pk-seat .pk-nm, .pk-seat .pk-did")].filter((e) => e.offsetParent !== null && e.textContent.trim())
      .map(rect).filter((o) => o && !near(a, o) && !near(b, o));
    // Un joueur (avatar, cartes montrées) compte autant que le tableau : une pile qui passe sur les cartes d'un perdant
    // fait croire, le temps du vol, que c'est lui qui ramasse (places de départ et d'arrivée exceptées).
    const people = [...root.querySelectorAll(".pk-seat:not(.pk-empty)")].filter((el) => !skip.includes(+el.dataset.seat))
      .flatMap((el) => [...el.querySelectorAll(".pk-av, .pk-shown .pk-card")]).filter((e) => e.offsetParent !== null).map(rect).filter((o) => o && !near(a, o) && !near(b, o));
    const hit = (x, y, o) => Math.max(0, Math.min(x + side, o.x + o.w) - Math.max(x - side, o.x)) * Math.max(0, Math.min(y + 12, o.y + o.h) - Math.max(y - up, o.y));
    const hard = [r, ...words];  // tableau et mots de la phrase : 4 fois un nom de siège
    const cost = (f) => { let c = 0; for (let k = 1; k < 40; k++) { const t = k / 40, q = f(t), y = q.y - Math.sin(Math.PI * t) * arc;
      for (const o of hard) c += 4 * hit(q.x, y, o); for (const o of seats) c += hit(q.x, y, o); for (const o of people) c += 4 * hit(q.x, y, o); } return c; };
    const line = (t) => ({ x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t });
    let best = null, low = 0;
    for (let k = 1; k < 40; k++) { const q = line(k / 40), y = q.y - Math.sin(Math.PI * k / 40) * arc; for (const o of hard) low += hit(q.x, y, o); for (const o of people) low += hit(q.x, y, o); }
    if (!low) return null;  // la ligne droite ne touche pas le tableau : rien à contourner
    low = cost(line);
    // Jamais par le bois du bord : les coins restent sur le tapis (le couloir entre le tableau et le bord, à 390 px, ne
    // laisse que 2 px de marge). Trop étroit pour la pile (2 colonnes et plus) : le coin se colle au bord du tapis et la
    // pile frôle la carte du bout du tableau, jamais la phrase (avant : ligne droite, à travers le tableau et la phrase).
    // S'il n'y a pas de côté libre (un perdant de chaque côté), la pile passe au-dessus du tableau, jamais sur un perdant.
    const fe = rect(root.querySelector(".pk-felt"));
    const lo = fe ? fe.x + 10 + side : -Infinity, hi = fe ? fe.x + fe.w - 10 - side : Infinity;
    // la courbe (Catmull-Rom) bombe vers l'extérieur à ses coins : tenue sur le tapis, départ et arrivée compris
    const xl = Math.min(lo, a.x, b.x), xh = Math.max(hi, a.x, b.x);
    const inside = (f) => (t) => { const q = f(t); return { x: Math.min(xh, Math.max(xl, q.x)), y: q.y }; };
    for (const m of [2, 8, 16, 26, 38]) {
      // coins au-dessus du tableau et sous la phrase ; le côté : au ras du tableau, ou au-delà de la phrase si elle déborde
      const top = o.y - 12 - m, bot = o.y + o.h + up + m;
      const xs = lo > hi ? [] : [...new Set([r.x - side - m, r.x + r.w + side + m, o.x - side - m, o.x + o.w + side + m]
        .map((x) => Math.min(hi, Math.max(lo, x))))];
      for (const x of xs) {
        const pts = [a], left = x < o.x + o.w / 2;
        // déjà de ce côté-là (à côté du tableau) : aucun coin ; sinon le coin du haut ou du bas, selon sa hauteur (le pot,
        // posé contre le haut du tableau, prend le coin du haut : avant, il coupait le coin du tableau)
        const corner = (q) => { const y = (left ? q.x <= x : q.x >= x) ? null : q.y < o.y + o.h / 2 ? top : bot, l = pts[pts.length - 1];
          if (y != null && (l.x !== x || l.y !== y)) pts.push({ x, y }); };
        corner(a); corner(b); pts.push(b);
        if (pts.length < 3) continue;
        const f = inside(spline(pts)), c = cost(f) + pts.slice(1).reduce((s, q, i) => s + Math.hypot(q.x - pts[i].x, q.y - pts[i].y), 0) * .01;
        if (c < low) { low = c; best = f; }
      }
    }
    return best;
  }
  // Mots de la phrase du verdict (une boîte par ligne écrite), jamais sa boîte vide de 2 lignes.
  function lineWords() {
    const el = root.querySelector(".pk-line");
    if (!el || !el.textContent.trim() || el.offsetParent === null) return [];
    const rg = document.createRange(), t = table.getBoundingClientRect();
    rg.selectNodeContents(el);
    return [...rg.getClientRects()].filter((q) => q.width > 1 && q.height > 1).map((q) => ({ x: q.left - t.left, y: q.top - t.top, w: q.width, h: q.height }));
  }
  // Courbe qui passe par chaque point, vitesse régulière (chaque tronçon selon sa longueur) ; au-delà de 1 (pose avec un
  // petit dépassement), elle continue tout droit.
  function spline(P) {
    const L = P.slice(1).map((q, i) => Math.hypot(q.x - P[i].x, q.y - P[i].y)), tot = L.reduce((s, x) => s + x, 0) || 1;
    const at = (t) => {
      let d = Math.min(1, Math.max(0, t)) * tot, i = 0;
      while (i < L.length - 1 && d > L[i]) d -= L[i++];
      const u = L[i] ? d / L[i] : 0, p0 = P[Math.max(0, i - 1)], p1 = P[i], p2 = P[i + 1], p3 = P[Math.min(P.length - 1, i + 2)];
      const c = (k) => .5 * (2 * p1[k] + (p2[k] - p0[k]) * u + (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * u * u + (3 * p1[k] - p0[k] - 3 * p2[k] + p3[k]) * u * u * u);
      return { x: c("x"), y: c("y") };
    };
    return (t) => { if (t <= 1) return at(t); const e = at(1), q = at(.98); return { x: e.x + (e.x - q.x) * (t - 1) / .02, y: e.y + (e.y - q.y) * (t - 1) / .02 }; };
  }
  function flyPile(amount, a, b, ms, opt = {}) {
    const p = { key: "f" + Math.random(), amount, x: a.x, y: a.y, lift: 0, alpha: reduced() ? 0 : 1 };
    const path = around(a, b, amount, opt.arc ?? 10, opt.skip || []);
    p.around = !!path;
    flying.push(p);
    return tween(ms, (t) => {
      if (path) Object.assign(p, path(t)); else { p.x = a.x + (b.x - a.x) * t; p.y = a.y + (b.y - a.y) * t; }
      p.lift = Math.sin(Math.PI * Math.min(1, t)) * (opt.arc ?? 10);
      if (opt.fade && !reduced()) p.alpha = 1 - Math.max(0, (t - .7) / .3);
    }, opt.ease || EASE.arrive).then(() => { if (!opt.keep) flying = flying.filter((x) => x !== p); return p; });
  }
  // Cartes qui volent (dos, ou face publique / la mienne seulement) : posées, déplacées, retournées à part.
  function ghost(face, at, opt = {}) {
    const c = { face: face ? cid(face) : null, x: at.x, y: at.y, rot: opt.rot ?? 0, flip: 0, scale: opt.scale || 1, alpha: reduced() ? 0 : 1, lift: 0 };
    cards.push(c); return c;
  }
  const drop = (cs) => { cards = cards.filter((x) => !cs.includes(x)); };
  function move(c, b, ms, ease = EASE.arrive, arc = 0, rot1 = null) {
    const a = { x: c.x, y: c.y, r: c.rot };
    return tween(ms, (t) => { c.x = a.x + (b.x - a.x) * t; c.y = a.y + (b.y - a.y) * t; c.lift = Math.sin(Math.PI * t) * arc; if (rot1 != null) c.rot = a.r + (rot1 - a.r) * t; }, ease);
  }
  function turn(c, ms, ease = EASE.glide, lift = 4, base = 0) { sfx("flip"); return tween(ms, (t) => { c.flip = t; c.lift = base + Math.sin(Math.PI * t) * lift; }, ease); }
  function flyCard(face, a, b, ms, opt = {}) {
    const c = ghost(face, a, { rot: opt.rot0 ?? 180, scale: opt.scale });
    if (face && !opt.flip) c.flip = 1;
    return tween(ms, (t) => {
      c.x = a.x + (b.x - a.x) * t; c.y = a.y + (b.y - a.y) * t; c.rot = (opt.rot0 ?? 180) * (1 - t) + (opt.rot1 || 0) * t;
      c.lift = Math.sin(Math.PI * t) * 8;
      if (opt.fade && !reduced()) c.alpha = 1 - Math.max(0, (t - .6) / .4);
    }).then(async () => {
      if (opt.flip) await turn(c, opt.flipMs || 220);
      if (!opt.keep) drop([c]);
      return c;
    });
  }

  // ── Application d'une entrée du journal à la vue retenue ───────────────────────────────────────────────────
  function apply(e) {
    const s = v.seats[e.seat];
    switch (e.k) {
      case "hand":
        clearPrizes(); gone = {}; if (root) delete root.dataset.award;
        v.seats.forEach((x) => { if (!x.empty) Object.assign(x, { bet: 0, did: null, shown: null, hand: null, five: null, folded: false, allin: false, cards: 0, blind: null, flip: false }); });
        Object.assign(v, { hand_no: e.hand_no ?? v.hand_no, board: [], pots: [], pot_total: 0, results: null, win: [], notice: "", made: null, advice: null, hole: [], five: [], fresh: [], street: "preflop",
          lead: [], labels: {}, fx: {}, fxd: {}, out: [], tail: "", say: "", sweat: false, runout: false });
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
      case "board":
        v.board = [...v.board, ...(e.cards || [])]; v.street = e.street; v.fresh = []; v.made = null; v.advice = null;  // jamais le nom d'une main d'avant ces cartes
        if (e.lead) v.lead = e.lead;
        if (e.lead || e.labels) v.runout = true;  // le serveur ne publie meneur et noms que dans un déroulé à tapis
        if (e.labels) { v.labels = { ...e.labels }; v.seats.forEach((x) => { if (e.labels[x.seat] != null) x.hand = e.labels[x.seat]; }); }
        // Déroulé à tapis : le nom de MA main suit chaque carte, comme celui des autres (jamais vide jusqu'au verdict).
        if (e.labels && seated() && e.labels[bottom()] != null) v.made = { label: e.labels[bottom()] };
        break;
      case "show": if (s) Object.assign(s, { shown: e.cards, hand: e.label, flip: false }); if (e.lead) v.lead = e.lead; break;
      case "muck": if (s) s.cards = 0; break;
      case "discard": (e.seats || []).forEach((i) => { if (v.seats[i] && v.seats[i].cards > 2) v.seats[i].cards = 2; }); v.hole = clone(game?.poker?.me?.hole || v.hole); break;
      case "uncalled": if (s) { s.stack = e.stack; s.bet = Math.max(0, (s.bet || 0) - e.amount); } v.pot_total -= e.amount || 0; break;
      case "award":
        (e.winners || []).forEach((w) => { if (v.seats[w.seat]) v.seats[w.seat].stack = w.stack; });
        v.pots = (v.pots || []).filter((x) => x.id !== e.pot); v.pot_total = Math.max(0, v.pot_total - (e.amount || 0));
        finalResults();
        break;
      case "bust": if (e.seat != null && !v.out.includes(e.seat)) v.out = [...v.out, e.seat]; break;
      case "notice": v.notice = e.text || ""; break;
      case "deal": (e.order || []).forEach((x) => { if (v.seats[x]) v.seats[x].cards = e.per || 2; }); v.hole = clone(game?.poker?.me?.hole || []); break;  // sans vol (saut)
      case "sit": case "rebuy": case "stand": case "back": case "away": if (s && e.stack != null) s.stack = e.stack; break;
    }
  }
  // Résultat de CETTE main (gardé même si le serveur a déjà donné la suivante) : phrase et 5 cartes des gagnants.
  function finalResults() {
    const r = resultsBy[v.hand_no];
    if (!r) return;
    v.results = r; v.say = "";
    const main = (r.pots || []).find((x) => x.id === 0);
    v.win = [...new Set((r.pots || []).flatMap((x) => (x.winners || []).map((w) => w.seat)))];  // tout le monde couché : l'anneau doré reste
    v.five = r.uncontested ? [] : (main?.winners || []).flatMap((w) => (r.shown || []).find((x) => x.seat === w.seat)?.five || []);
  }

  // ── Une séquence par entrée ────────────────────────────────────────────────────────────────────────────────
  const sfx = (k) => { try { window.GameAudio?.sfx?.(k); } catch {} };
  const draw = () => { window.Poker?.draw(v); paint(); };
  const redraw = () => window.Poker?.draw(v);
  async function run(e, speed) {
    const ms = (x) => x / speed, me = bottom(), mine = e.seat === me && seated();
    const matchPre = pre && e.seat === pre.seat && ["call", "bet", "raise"].includes(e.k);
    if (speed > 50) { apply(e); draw(); return; }
    switch (e.k) {
      case "post": {
        sfx("chips");
        await flyPile(e.amount, anchor("stack", e.seat), anchor("bet", e.seat), ms(300), { arc: 8 });
        apply(e); draw(); return wait(ms(120));
      }
      case "deal": {  // la donne ne change pas (≤ 1,1 s) : une carte à la fois dans l'ordre réel
        const order = e.order || [], per = e.per || 2, n = order.length * per, gap = Math.min(55, 800 / Math.max(1, n));
        const deck = anchor("deck"), jobs = [];
        for (let k = 0; k < per; k++) order.forEach((seat, j) => {
          const idx = k * order.length + j;
          jobs.push(wait(ms(idx * gap)).then(() => {
            sfx("card");
            const dest = seat === me && seated() ? anchor("mine", k) : anchor("hole", seat);
            return flyCard(null, deck, dest, ms(260), { rot0: 180, rot1: seat === me ? 0 : 12, scale: seat === me ? 1.25 : .45 })
              .then(() => { const s = v.seats[seat]; if (s && seat !== me) { s.cards = (s.cards || 0) + 1; redraw(); } });
          }));
        });
        await Promise.all(jobs);
        order.forEach((seat) => { if (v.seats[seat]) v.seats[seat].cards = per; });
        v.hole = clone(game?.poker?.me?.hole || []); v.holeFresh = true; sfx("flip");
        draw(); setTimeout(() => { if (v) { v.holeFresh = false; redraw(); } }, 400);
        return wait(ms(220));
      }
      case "hand": {  // la main d'avant se range (tableau, mains montrées, mes cartes) avant la donne, jamais coupée net
        const old = root.querySelectorAll(".pk-board .pk-card:not(.pk-slot), .pk-shown .pk-card, .pk-hole .pk-card");
        if (old.length) { old.forEach((c) => c.classList.add("pk-gone")); await wait(ms(300)); }
        apply(e); draw(); return;
      }
      case "check": sfx("toc"); apply(e); draw(); return wait(ms(220));
      case "fold": case "muck": {
        sfx("slide");
        const n = Math.min(4, v.seats[e.seat]?.cards || 0);
        if (!mine && n) { v.seats[e.seat].cards = 0; redraw(); await Promise.all([...Array(n)].map((_, k) => flyCard(null, anchor("hole", e.seat), anchor("muck"), ms(320), { rot0: 10 * k, rot1: 15 + 10 * k, scale: .45, fade: true }))); }
        apply(e); draw(); return wait(ms(80));
      }
      case "discard": {  // Pineapple : une carte de chacun part face cachée vers le rebut, toutes ensemble (400 ms)
        sfx("slide");
        const who = (e.seats || []).filter((i) => v.seats[i]);
        who.forEach((i) => { if (i !== me && v.seats[i].cards > 2) v.seats[i].cards = 2; });
        redraw();
        await Promise.all(who.map((i) => flyCard(null, anchor("hole", i), anchor("muck"), ms(400), { rot0: 8, rot1: 20, scale: i === me ? .8 : .45, fade: true })));
        apply(e); draw(); return;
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
        from.forEach(([i]) => hideKey("b" + i));
        hideKey("pots");
        if (!reduced()) { v.seats.forEach((x) => { if (!x.empty) x.bet = 0; }); redraw(); }
        await Promise.all(from.map(([i, amt], k) => wait(ms(40 * k)).then(() => flyPile(amt, anchor("bet", i), pot, ms(S(TEMPO.collect) - 40 * from.length), { arc: 6, ease: EASE.glide }))));
        hide.clear(); apply(e); draw(); return;
      }
      case "board": return board(e, ms);
      case "show": {  // une main après l'autre (écart reveal(n)/n), son nom 0,3 s après le retournement
        sfx("flip");
        if (v.seats[e.seat]) Object.assign(v.seats[e.seat], { shown: e.cards, hand: null, flip: true });
        if (e.lead) v.lead = e.lead;
        draw();
        const gap = showGap || 260, lab = Math.min(300, gap - 20);
        await wait(ms(lab));
        const s = v.seats[e.seat]; if (s?.shown) { s.hand = e.label; s.flip = false; redraw(); }
        return wait(ms(gap - lab));
      }
      case "uncalled": {
        sfx("chips"); hideKey("b" + e.seat); paint();
        await flyPile(e.amount, anchor("bet", e.seat), anchor("stack", e.seat), ms(300), { fade: true });
        hide.clear(); apply(e); draw(); return;
      }
      default: apply(e); draw(); return wait(0);
    }
  }

  // Flop : paquet posé, étalé, puis les 3 cartes se retournent UNE À UNE (420 ms d'écart à tapis). Turn et river : la
  // carte arrive face cachée et se retourne. River à suspense (tapis, et la river peut encore tout changer) : elle glisse,
  // se soulève, se retourne lentement. Jamais de faux suspense.
  async function board(e, ms) {
    const cs = (e.cards || []).map(cid), base = [...v.board], start = base.length, deck = anchor("deck");
    const runout = !!(e.lead || e.labels);  // le serveur ne publie le meneur que dans un déroulé à tapis
    if (runout && e.sweat != null) v.sweat = !!e.sweat;  // redit à la river : la vue a pu être relue entre-temps
    v.street = e.street; redraw();
    const slow = TENSION && runout && e.street === "river" && v.sweat;
    if (e.burn) flyCard(null, deck, anchor("muck"), ms(150), { scale: .5, fade: true });
    sfx("card");
    const slots = cs.map((_, k) => anchor("board", start + k));
    const gs = cs.map((c) => ghost(c, deck));
    // Chaque carte retournée se pose aussitôt sur le tableau (jamais grisée en attendant les autres). Mouvement réduit :
    // elle apparaît en fondu à l'instant où elle se retournerait (même ordre, mêmes écarts).
    const shownUpTo = (k) => { v.board = [...base, ...(e.cards || []).slice(0, k + 1)]; v.fresh = reduced() ? [cs[k]] : []; drop([gs[k]]); redraw(); paint(); };
    if (cs.length > 1) {
      await Promise.all(gs.map((g) => move(g, slots[0], ms(260), EASE.arrive, 6)));
      await Promise.all(gs.map((g, k) => move(g, slots[k], ms(200), EASE.glide)));
      const gap = runout ? 420 : 170;
      await Promise.all(gs.map((g, k) => wait(ms(k * gap)).then(() => turn(g, ms(260))).then(() => shownUpTo(k))));
      await wait(ms(100));
    } else if (slow) {
      await move(gs[0], slots[0], ms(380), EASE.slow);
      sfx("swell");  // souffle grave à peine audible (bruitage de game-audio.js ; muet tant qu'il n'y est pas)
      await tween(ms(420), (t) => { gs[0].lift = 5 * t; }, EASE.glide);
      await turn(gs[0], ms(720), EASE.slow, 0, 5);
      shownUpTo(0);
      await tween(ms(100), (t) => { gs[0].lift = 5 * (1 - t); }, EASE.glide);
      await wait(ms(350));
    } else if (cs.length) {
      await move(gs[0], slots[0], ms(240), EASE.arrive, 4);
      await turn(gs[0], ms(260));
      shownUpTo(0);
      await wait(ms(100));
    }
    drop(gs);
    v.board = base; apply(e); v.fresh = []; draw();
    if (runout && e.street !== "river") await wait(ms(S(TEMPO.hold) + (e.street === "turn" && v.sweat ? S(TEMPO.sweat) : 0)));
  }

  // ── Fin de main : verdict, palier, moments forts, pots, élimination ───────────────────────────────────────
  const rv = (id) => { const r = String(id).slice(0, -1); return { A: 14, K: 13, Q: 12, J: 11, T: 10 }[r] || +r; };
  const catOf = (l) => { l = String(l || ""); if (!l) return null;
    return /^Quinte flush royale/.test(l) ? 9 : /^Quinte flush/.test(l) ? 8 : /^Carré/.test(l) ? 7 : /^Full/.test(l) ? 6 : /^Couleur/.test(l) ? 5
      : /^Quinte/.test(l) ? 4 : /^Brelan/.test(l) ? 3 : /^Double/.test(l) ? 2 : /^Paire/.test(l) ? 1 : 0; };
  const CATN = ["carte haute", "paire", "double paire", "brelan", "quinte", "couleur", "full", "carré", "quinte flush", "quinte flush"];
  const cap = (t) => t.charAt(0).toUpperCase() + t.slice(1);
  function winInfo(w, a, r) {
    const sh = (r?.shown || []).find((x) => x.seat === w.seat), pw = (r?.pots || []).find((p) => p.id === a.pot)?.winners?.find((x) => x.seat === w.seat);
    const label = w.label ?? pw?.label ?? sh?.label ?? null;
    const showdown = r ? !r.uncontested : w.cat != null;
    return { ...w, label, cat: showdown ? (w.cat ?? catOf(label)) : null, five: (w.five ?? sh?.five ?? []).map(cid), trips2: !!(w.trips2 ?? sh?.trips2) };
  }
  // « Brelan contre brelan : les Rois battent les 7 » : pourquoi la main gagnante bat la meilleure main montrée (why du serveur).
  // `win` / `lose` ne portent que les valeurs (« Rois », « 7 ») : la catégorie vient de la main gagnante (cat).
  // « Brelan contre brelan », jamais « Deux brelans » : ces mots-là sont gardés pour le full fait de deux brelans.
  const SAME = ["Carte haute contre carte haute", "Paire contre paire", "Double paire contre double paire", "Brelan contre brelan", "Quinte contre quinte", "Couleur contre couleur", "Full contre full", "Carré contre carré", "Quinte flush contre quinte flush"];
  const UN = { "Carte haute": "la carte haute", Paire: "une paire", "Double paire": "une double paire", Brelan: "un brelan", Quinte: "une quinte", Couleur: "une couleur", Full: "un full", "Carré": "un carré", "Quinte flush": "une quinte flush" };
  function whyText(w, cat) {
    if (!w) return "";
    if (w.by === "tie") return "Même main : le pot se partage.";
    if (w.by === "category") return `${cat === 9 && w.win === "Quinte flush" ? "Une quinte flush royale" : cap(UN[w.win] || w.win)} bat ${UN[w.lose] || w.lose}.`;
    const c = Math.min(8, cat ?? 0), head = SAME[c];
    if (w.by === "rank") return c === 4 || c === 8 ? `${head} : la plus haute gagne, ${w.win} contre ${w.lose}.` : `${head} : les ${w.win} battent les ${w.lose}.`;
    return `${head} : ${c === 0 || c === 5 ? "la plus haute carte" : "la carte d'à côté"} départage, ${w.win} contre ${w.lose}.`;
  }
  function plaque(t, gold = false, sub = "") {
    const el = root?.querySelector(".pk-plaque"); if (!el) return;
    if (!t) { el.classList.remove("pk-on"); return; }
    el.innerHTML = `<b>${esc(t)}</b>${sub ? `<small>${esc(sub)}</small>` : ""}`;
    el.classList.toggle("pk-gold", gold); el.classList.remove("pk-on"); placePlaque(el); void el.offsetWidth; el.classList.add("pk-on");
  }
  // Sous le tableau d'habitude ; là, le nom d'une main gagnante d'un siège du bas (« Full aux Rois par les 6 ») ou ses
  // cartes peuvent dépasser vers le centre : la plaque monte alors juste au-dessus du tableau, sur le pot. Jamais sur des
  // cartes, un nom, la phrase du verdict ni mes cartes.
  function placePlaque(el) {
    el.style.top = "";
    const t = rect(table), board = rect(root.querySelector(".pk-board"));
    if (!t || !board) return;
    const w = el.offsetWidth, h = el.offsetHeight, x = t.w / 2 - w / 2, cy = parseFloat(getComputedStyle(el).top) || 0;
    // Un nom, un tapis, un « Couché » ou le pot (petits, lus d'un coup d'œil) comptent triple : le haut de mes grandes
    // cartes se couvre plus volontiers.
    const keep = [...root.querySelectorAll(".pk-seat .pk-av, .pk-seat .pk-nm, .pk-seat .pk-st, .pk-seat .pk-did, .pk-seat .pk-shown .pk-card, .pk-seat .pk-backs, .pk-board .pk-card, .pk-line, .pk-hole .pk-card, .pk-pot, .pk-royal.pk-on .pk-card")]
      .filter((e) => e.offsetParent !== null && (e.textContent.trim() !== "" || e.classList.contains("pk-card") || e.classList.contains("pk-av")))
      .map((e) => { const r = rect(e); return r && { ...r, k: e.matches(".pk-nm, .pk-st, .pk-did, .pk-pot, .pk-line") ? 3 : 1 }; }).filter(Boolean);
    const cost = (c) => keep.reduce((a, r) => a + r.k * Math.max(0, Math.min(x + w, r.x + r.w) - Math.max(x, r.x)) * Math.max(0, Math.min(c + h / 2, r.y + r.h) - Math.max(c - h / 2, r.y)), 0);
    const line = rect(root.querySelector(".pk-line")), spots = [cy];
    if (line) spots.push(line.y + line.h + 6 + h / 2);  // juste sous la phrase du verdict
    spots.push(board.y - 17 - h / 2);  // au-dessus du tableau, la place des cartes qui se lèvent (11 px) comprise
    let best = cy, c0 = cost(cy);
    for (const c of spots.slice(1)) { const k = cost(c); if (k < c0) { best = c; c0 = k; } }
    if (best !== cy) el.style.top = best + "px";
  }
  function lamp(on) { const el = root?.querySelector(".pk-lamp"); if (!el) return; el.classList.remove("pk-on"); if (on) { void el.offsetWidth; el.classList.add("pk-on"); } }
  // Les 5 cartes de la royale se rangent en ligne À LA PLACE du tableau (10-V-D-R-A) : le vrai tableau s'efface le temps
  // du palier, jamais deux rangées l'une sur l'autre.
  function royal(ids) {
    const el = root?.querySelector(".pk-royal"); if (!el) return;
    if (!ids) { el.classList.remove("pk-on"); el.innerHTML = ""; root.classList.remove("pk-royalon"); return; }
    const b = rect(root.querySelector(".pk-board"));
    if (b) el.style.top = b.y + b.h / 2 + "px";
    el.innerHTML = ids.map((id) => window.Poker.cardHtml(id, "pk-five")).join("");
    root.classList.add("pk-royalon");
    void el.offsetWidth; el.classList.add("pk-on");
  }
  async function verdict(info, r, ms) {
    const main = info.find((x) => x.a.pot === 0) || info[info.length - 1];
    const moments = r?.moments || [], cooler = moments.find((m) => m.k === "cooler"), river = moments.find((m) => m.k === "river");
    // Avant le verdict : l'annonce des deux mains, pas une célébration (le gagnant n'est pas encore connu).
    if (cooler && TENSION && (cooler.cats || []).length >= 2) {
      plaque(`${cap(CATN[cooler.cats[0]])} contre ${CATN[cooler.cats[1]]}`); await hold(ms(S(TEMPO.cooler))); plaque(null);
    }
    // Seulement au bout d'un déroulé à tapis (plus personne ne pouvait agir) : sur une main jouée coup par coup, la river
    // qui fait gagner est banale, la plaque en perdrait tout son sens.
    if (river && v.runout && TENSION) { plaque("La river change tout"); await hold(ms(S(TEMPO.river))); plaque(null); }
    const ws = main.ws, cat = Math.max(0, ...ws.map((w) => w.cat ?? 0));
    v.lead = []; v.win = ws.map((w) => w.seat); v.five = ws.flatMap((w) => w.five || []);
    v.say = whyText((r?.pots || []).find((p) => p.id === 0)?.why, cat);
    draw();
    await wait(ms(S(TEMPO.verdict)));
    await tier(cat, ws.find((w) => w.cat === cat) || ws[0], ms);
  }
  // Palier selon la catégorie de la meilleure main gagnante (SPEC-v3 § 5.4) : 2 s au plus, un toucher le termine.
  // Toutes les cartes visibles d'une valeur pour ce gagnant : le tableau et ses cartes (montrées, ou les miennes).
  function sameRank(r, seat) {
    const mineCards = seat === bottom() && seated() ? v.hole || [] : [];
    return [...(v.board || []), ...(v.seats[seat]?.shown || []), ...mineCards].map(cid).filter((id, k, a) => rv(id) === r && a.indexOf(id) === k);
  }
  async function tier(cat, w, ms) {
    const dur = S(TEMPO.tier[cat] || 0);
    if (!dur || !w) return;
    const ids = w.five || [], by = {};
    ids.forEach((id) => { (by[rv(id)] = by[rv(id)] || []).push(id); });
    const groups = Object.values(by).sort((a, b) => b.length - a.length || rv(b[0]) - rv(a[0]));
    const wheel = ids.some((x) => rv(x) === 14) && ids.some((x) => rv(x) === 2) && !ids.some((x) => rv(x) === 13);
    const order = [...ids].sort((a, b) => (wheel && rv(a) === 14 ? 1 : rv(a)) - (wheel && rv(b) === 14 ? 1 : rv(b)));
    const timers = [], at = (t, fn) => timers.push(setTimeout(() => { fn(); redraw(); }, ms(t)));
    const put = (list, cls) => (list || []).forEach((id) => { v.fx[id] = cls; });
    const wave = (extra = "") => order.forEach((id, k) => { v.fx[id] = "pk-wave" + extra; v.fxd[id] = k * 90; });
    // Double paire : une paire, puis l'autre (assez d'écart pour voir deux gestes), puis les deux en or, dans le palier (0,45 s).
    if (cat === 2) { put(groups[0], "pk-up"); at(200, () => put(groups[1], "pk-up")); at(340, () => put([...groups[0], ...groups[1]], "pk-up pk-gold")); }
    else if (cat === 3) put(groups[0], "pk-up pk-glow");
    else if (cat === 4) wave();
    else if (cat === 5) wave(" pk-glow");
    else if (cat === 6) {
      // Deux brelans : le 3e de l'autre brelan (hors des 5 cartes) se lève aussi, en or : on voit bien deux brelans.
      const second = w.trips2 && groups[1] ? sameRank(rv(groups[1][0]), w.seat) : groups[1];
      put(groups[0], "pk-up"); at(350, () => put(second, w.trips2 ? "pk-up pk-six" : "pk-up"));
    }
    else if (cat === 7) put(groups[0], "pk-up");
    else if (cat >= 8) { wave(); if (TENSION) at(800, () => order.forEach((id) => { v.fx[id] = "pk-sheen"; })); }
    if (TENSION && cat === 9 && !reduced()) royal(order);  // avant la plaque : elle se place en évitant la ligne
    if (TENSION && cat >= 6) plaque(cat === 9 ? "Quinte flush royale" : w.label || cap(CATN[cat]), true, w.trips2 ? "deux brelans !" : "");
    if (TENSION && cat >= 7) lamp(true);
    draw();
    await hold(ms(dur));
    timers.forEach(clearTimeout);
    v.fx = {}; v.fxd = {}; plaque(null); lamp(false); royal(null); draw();
  }
  async function ending(batch, sp) {
    const ms = (x) => x / sp, r = resultsBy[v.hand_no] || null;
    const info = batch.map((a) => ({ a, ws: (a.winners || []).map((w) => winInfo(w, a, r)) }));
    if (info.some((x) => x.ws.some((w) => w.cat != null)) && verdictDone !== v.hand_no) { verdictDone = v.hand_no; await verdict(info, r, ms); }
    await awards(info, r, ms);
  }
  // Du dernier pot annexe au principal. Un seul ensemble de gagnants : un vol, + 0,25 s par pot. Sinon 4 s au plus en tout.
  // Une salve par attribution, sans bloquer la file ni déplacer les cibles tactiles.
  const prizes = new Set();
  function clearPrizes() {
    for (const layer of prizes) layer.remove();
    prizes.clear();
  }
  function celebrate(parts, me, duration) {
    clearPrizes();
    if (!root || reduced() || document.hidden || duration < 220 || !parts.length) return;
    const frame = root.getBoundingClientRect();
    const points = parts.map(({seat}) => {
      const node = root.querySelector(seat === me ? ".pk-who .pk-nm" : `.pk-seat[data-seat="${seat}"] .pk-av`);
      const r = node?.getBoundingClientRect();
      return r?.width ? [r.left + r.width / 2 - frame.left, r.top + r.height / 2 - frame.top] : null;
    }).filter(Boolean);
    if (!points.length) return;
    const layer = document.createElement("div");
    layer.className = "pk-prizes";
    layer.setAttribute("aria-hidden", "true");
    const count = Math.min(12, Math.floor(30 / points.length));
    for (const [x, y] of points) {
      const halo = document.createElement("i");
      halo.style.left = x + "px"; halo.style.top = y + "px";
      layer.append(halo);
      for (let j = 0; j < count; j++) {
        const a = 2 * Math.PI * j / count, radius = 39 + (j % 3) * 9;
        const spark = document.createElement("b");
        spark.style.setProperty("--dx", Math.round(radius * Math.cos(a)) + "px");
        spark.style.setProperty("--dy", Math.round(radius * Math.sin(a)) + "px");
        halo.append(spark);
      }
    }
    layer.style.setProperty("--burst", duration + "ms");
    prizes.add(layer);
    root.append(layer);
    setTimeout(() => { layer.remove(); prizes.delete(layer); }, duration + 40);
  }
  async function awards(info, r, ms) {
    const me = bottom(), key = (x) => x.ws.map((w) => w.seat).sort().join();
    const one = info.every((x) => key(x) === key(info[0]));
    const split = info.some((x) => x.ws.length > 1);
    const landed = (ws) => { if (seated() && hapticHand !== v.hand_no && ws.some((w) => w.seat === me)) { hapticHand = v.hand_no; try { haptic(18); } catch {} } };
    const fly = async (potIds, parts, k) => {
      sfx("chips");
      const idx = Math.max(0, (v.pots || []).findIndex((x) => potIds.includes(x.id)));
      const from = anchor("pot", 0, idx);
      potIds.forEach((id) => hideKey("p" + id));
      // Elle se pose devant la place de mise du gagnant, au plus près, là où elle ne touche ni le nom de sa main (qui
      // finit là, sur 2 lignes à 7 places et plus), ni ses cartes, ni le tableau, ni la phrase du gagnant (déjà écrite), ni
      // mes cartes.
      const busy = [...root.querySelectorAll(".pk-seat .pk-did, .pk-seat .pk-nm, .pk-seat .pk-shown .pk-card, .pk-board .pk-card:not(.pk-slot), .pk-hole .pk-card")]
        .filter((e) => e.offsetParent !== null && (e.textContent.trim() || e.classList.contains("pk-card"))).map(rect).filter(Boolean);
      const lr = rect(root.querySelector(".pk-line"));
      if (lr && lr.w > 0 && lr.h > 0) busy.push(lr);
      // toujours sur le tapis vert, jamais sur le bois du bord (bordure de 10 px + liseré)
      const fr = rect(root.querySelector(".pk-felt")) || { x: 0, w: rect(table)?.w || 390 };
      const hits = (x, y, half) => x - half < fr.x + 22 || x + half > fr.x + fr.w - 22 || busy.some((r) => x + half > r.x && x - half < r.x + r.w && y + 12 > r.y && y - 20 < r.y + r.h);
      const stop = (w) => { const b = anchor("bet", w.seat), half = 12 + (Math.min(3, Math.ceil(chipsOf(w.amount).length / 5)) - 1) * 11.5;  // colonnes côte à côte
        let best = null, d0 = Infinity;
        for (const f of [0, .1, .2, .3, .4, .5, .6, .7, .8, -.15, -.3, -.45]) for (const dx of [0, -25, 25, -50, 50, -75, 75, -100, 100]) for (const dy of [0, 18, -18, 36]) {
          const pt = { x: b.x + (from.x - b.x) * f + dx, y: b.y + (from.y - b.y) * f + dy }, d = Math.hypot(pt.x - b.x, pt.y - b.y);
          if (d < d0 && !hits(pt.x, pt.y, half)) { best = pt; d0 = d; }
        }
        return best || { x: b.x + (from.x - b.x) * .5, y: b.y + (from.y - b.y) * .5 }; };
      // La pastille du pot suit la pile : elle baisse quand la pile part (sinon le pot paraît compté deux fois). Mouvement
      // réduit : la pile reste au pot pendant le vol, la pastille aussi ; elles changent ensemble à l'arrivée.
      const paid = parts.reduce((a, w) => a + (w.amount || 0), 0);
      if (!reduced()) { v.pot_total = Math.max(0, v.pot_total - paid); redraw(); }
      const piles = await Promise.all(parts.map((w) => flyPile(w.amount, from, stop(w), ms(650 * k), { arc: 16, ease: EASE.land, keep: true, skip: [w.seat] })));
      v.pots = (v.pots || []).filter((x) => !potIds.includes(x.id));
      if (reduced()) v.pot_total = Math.max(0, v.pot_total - paid);
      draw();
      landed(parts);
      sayAward(parts, me);
      celebrate(parts, me, ms(640 * k));
      await wait(ms(350 * k));
      await Promise.all(piles.map((p, j) => { const to = anchor("stack", parts[j].seat), a = { x: p.x, y: p.y };
        // Elle rentre dans le tapis du gagnant : effacée avant d'arriver, jamais posée sur ses cartes ni sur le nom de sa main.
        return tween(ms(320 * k), (t) => { p.x = a.x + (to.x - a.x) * t; p.y = a.y + (to.y - a.y) * t; if (!reduced()) p.alpha = Math.max(0, 1 - t / .55); }, EASE.glide); }));
      flying = flying.filter((x) => !piles.includes(x));
      parts.forEach((w) => { if (v.seats[w.seat]) v.seats[w.seat].stack = w.stack; });
      hide.clear(); draw();
    };
    if (one) {
      finalResults(); draw();
      if (split && TENSION) { plaque("Égalité · pot partagé"); await wait(ms(S(TEMPO.split))); }
      const last = info[info.length - 1];
      const parts = last.ws.map((w) => ({ seat: w.seat, stack: w.stack, amount: info.reduce((a, x) => a + (x.ws.find((y) => y.seat === w.seat)?.amount || 0), 0) }));
      await fly(info.map((x) => x.a.pot), parts, 1);
      if (info.length > 1) await wait(ms(S(TEMPO.merge) * (info.length - 1)));
      plaque(null);
    } else {
      const k = Math.min(S(TEMPO.award), S(TEMPO.award_max) / info.length) / S(TEMPO.award);
      for (const x of info) {
        v.win = x.ws.map((w) => w.seat); v.five = x.ws.flatMap((w) => w.five || []);
        v.say = potPhrase(x, me); draw();
        if (x.ws.length > 1 && TENSION) { plaque("Égalité · pot partagé"); await wait(ms(S(TEMPO.split))); }
        await fly([x.a.pot], x.ws, k);
        plaque(null);
      }
      finalResults(); draw();
    }
  }
  function potPhrase(x, me) {
    const P = window.Poker, head = x.a.pot === 0 ? "Pot principal : " : "Pot annexe : ", lab = x.ws[0]?.label ? ` avec ${P.handWords(x.ws[0].label)}` : "";
    if (x.ws.length > 1) return `${head}égalité, le pot se partage${lab}.`;
    const w = x.ws[0]; if (!w) return "";
    return w.seat === me && seated() ? `${head}tu ramasses${lab}.` : `${head}${nameOf(w.seat)} ramasse${lab}.`;
  }
  const nameOf = (i) => gone[i] || game?.poker?.seats?.[i]?.name || v?.seats?.[i]?.name || "?";
  // Élimination : une seule fois par main, tous ensemble. « Léa sort 4e du tournoi. » ; partie libre : « … n'a plus de jetons. »
  async function busts(batch, sp) {
    const me = seated() ? bottom() : null, nm = (i) => (i === me ? "toi" : nameOf(i));
    const list = (xs) => { const n = xs.map(nm); const t = n.length > 1 ? n.slice(0, -1).join(", ") + " et " + n[n.length - 1] : n[0] || ""; return cap(t); };
    const ord = (n, pl) => (n === 1 ? (pl ? "1ers" : "1er") : `${n}e${pl ? "s" : ""}`);
    const out = [], places = {};
    batch.filter((e) => e.k === "bust").forEach((e) => { (places[e.place] = places[e.place] || []).push(e.seat); });
    Object.keys(places).sort((a, b) => a - b).forEach((pl) => {
      const xs = places[pl], withMe = xs.includes(me);
      if (xs.length === 1) out.push(withMe ? `Tu sors ${ord(+pl)} du tournoi.` : `${nm(xs[0])} sort ${ord(+pl)} du tournoi.`);
      else out.push(`${withMe ? list([...xs.filter((x) => x !== me), me]) : list(xs)} ${withMe ? "sortez" : "sortent"} ${ord(+pl, true)} ex aequo.`);
    });
    const broke = batch.filter((e) => e.k === "broke").map((e) => e.seat);
    if (broke.length === 1) out.push(broke[0] === me ? "Tu n'as plus de jetons." : `${nm(broke[0])} n'a plus de jetons.`);
    else if (broke.length) out.push(`${list(broke.includes(me) ? [...broke.filter((x) => x !== me), me] : broke)} ${broke.includes(me) ? "n'avez" : "n'ont"} plus de jetons.`);
    batch.forEach((e) => { if (e.k === "bust" && !v.out.includes(e.seat)) v.out = [...v.out, e.seat]; });
    v.tail = out.join(" "); draw();
    const live = root?.querySelector(".pk-live"); if (live && v.tail) live.textContent = v.tail;
    await wait(sp > 50 ? 0 : S(TEMPO.bust) / sp);
  }
  // Le ramassage est déjà écrit sous le tableau : pas de bulle en plus (deux fois le même message), seulement la
  // région lue par VoiceOver et `data-award` (le moment où la pile se pose, lu par les tests).
  function sayAward(parts, me) {
    const t = parts.map((w) => (w.seat === me && seated() ? `Tu ramasses ${window.Poker.fmt(w.amount)}` : `${nameOf(w.seat)} ramasse ${window.Poker.fmt(w.amount)}`)).join(" · ");
    if (!root || !t) return;
    root.dataset.award = t;
    const live = root.querySelector(".pk-live"); if (live) live.textContent = t;
  }
  // ── La file ──────────────────────────────────────────────────────────────────────────────────────────────
  const est = () => queue.reduce((a, e) => a + (e.k === "board" && (e.cards || []).length > 1 ? S(TEMPO.flop) : DUR[e.k] || 0), 0);
  function speedFor(e) {
    const p = game?.poker, left = est();
    if (!p || document.hidden) return 1e9;
    const mine = !!p.me?.my_turn;
    let sp = 1;
    if (mine && left > 600) sp = Math.max(1, left / 600);
    else if (p.to_act != null && left > 2500) sp = 2;
    if (e.k === "board") return 1;  // les cartes du tableau : toujours à leur vitesse, même à mon tour
    return HARD.has(e.k) ? Math.min(sp, mine ? 1.25 : 1) : Math.min(sp, 50);
  }
  async function pump() {
    if (running) return;
    running = true;
    const my = token;
    try {
      while (queue.length && my === token) {
        // Une main entière de retard : on saute au début de la dernière main donnée (jamais une main à moitié).
        const hands = queue.map((x, i) => (x.k === "hand" ? i : -1)).filter((i) => i >= 0);
        if (hands.length >= 2) { queue.splice(0, hands[hands.length - 1]).forEach(apply); draw(); }
        const e = queue.shift(), sp = speedFor(e);
        if (sp >= 1e9) { apply(e); queue.forEach(apply); queue = []; draw(); break; }
        if (e.k !== "show" && e.k !== "muck") showGap = 0;
        if (e.k === "award") { const batch = [e]; while (queue[0]?.k === "award") batch.push(queue.shift()); await ending(batch, sp); continue; }
        if (e.k === "bust" || e.k === "broke") { const batch = [e]; while (queue[0]?.k === "bust" || queue[0]?.k === "broke") batch.push(queue.shift()); await busts(batch, sp); continue; }
        if (e.k === "show" && !showGap) { const end = queue.findIndex((x) => x.k !== "show" && x.k !== "muck"); showGap = revealEach(1 + (end < 0 ? queue : queue.slice(0, end)).filter((x) => x.k === "show").length); }
        // Mains jetées à l'abattage : toutes ensemble, face cachée, vers le rebut.
        if (e.k === "muck") { const batch = [e]; while (queue[0]?.k === "muck") batch.push(queue.shift()); await Promise.all(batch.map((x) => run(x, sp))); continue; }
        await run(e, sp);
        if (queue.length && ["call", "bet", "raise", "check", "fold"].includes(e.k) && ["call", "bet", "raise", "check", "fold"].includes(queue[0].k) && sp < 2) await wait(250 - (DUR[e.k] || 0));
      }
    } finally {
      running = false;
      if (my === token && game?.poker) { rebase(game.poker); flying = []; cards = []; hide.clear(); draw(); }
    }
  }
  function accept(g) {
    game = g;
    const p = g.poker;
    if (!p || !root) return;
    if (p.results && p.results.hand_no != null && !resultsBy[p.results.hand_no]) {
      resultsBy[p.results.hand_no] = clone(p.results);
      Object.keys(resultsBy).map(Number).sort((a, b) => a - b).slice(0, -4).forEach((k) => delete resultsBy[k]);
    }
    const log = p.log || [];
    const first = shown.gid !== g.id || shown.seq < 0;
    const fresh = log.filter((e) => e.n > shown.seq);
    const gap = !first && fresh.length && log[0].n > shown.seq + 1;
    const offscreen = document.hidden || !document.body.classList.contains("pk-full");
    if (first || gap || offscreen || p.seq < shown.seq) {
      token++; queue = []; flying = []; cards = []; hide.clear(); pre = null; gone = {}; skipFn?.();
      rebase(p);
      shown = { gid: g.id, seq: p.seq ?? 0 }; save();
      draw(); return;
    }
    if (!fresh.length && !running && !queue.length) { rebase(p); draw(); return; }
    mergeLive(p);
    queue.push(...fresh);
    shown.seq = p.seq ?? fresh[fresh.length - 1].n; save();
    redraw();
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
          el.classList.toggle("pk-around", !!p.around);  // pile qui contourne le tableau (lu par les tests)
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
  // Un toucher sur la table pendant un palier ou une plaque les termine (jamais les cartes, le verdict ni le pot).
  const onTap = () => { if (skipFn) skipFn(); };
  function start(r, g) {
    stop();
    root = r; table = r.querySelector(".pk-table"); game = g;
    shown = { gid: "", seq: -1 };
    stage2d = makeStage2d(r.querySelector(".pk-chips2d"), table);
    table.addEventListener("pointerdown", onTap);
    window.__pkMode = "2d";
    const my = ++mountId;
    setTimeout(() => load3d(my), 0);
  }
  function stop() {
    clearPrizes();
    token++; mountId++;
    cancelAnimationFrame(frame); frame = 0;
    tweens.forEach((t) => t.done()); tweens.clear();
    skipFn?.();
    table?.removeEventListener("pointerdown", onTap);
    try { stage?.dispose(); } catch {}
    try { stage2d?.dispose(); } catch {}
    stage = stage2d = null; root = table = null; queue = []; flying = []; cards = []; v = null; running = false; pre = null;
    shown = { gid: "", seq: -1 };
  }
  function layout() { stage?.layout(); if (v) paint(); }
  const once = (k) => (seen.has(k) ? false : (seen.add(k), true));
  document.addEventListener("visibilitychange", () => { if (document.hidden) { token++; queue = []; tweens.forEach((t) => t.done()); tweens.clear(); cancelAnimationFrame(frame); frame = 0; skipFn?.(); } });

  return { start, stop, accept, layout, prePlay, unPlay, once, chipsOf, nameOf, whyText, catOf, TEMPO, TENSION, reveal: (n) => (n ? (n * revealEach(n)) / 1000 : 0),
    get view() { return v; }, get busy() { return running || tweens.size > 0 || queue.length > 0; }, _clearCards: () => { cards = []; paint(); } };
})();

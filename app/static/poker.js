// 🂡 Poker « Cascade » (30.12) : plateau HTML (fait foi, lisible par VoiceOver, cibles de 44 px) ; la scène 3D et les
// animations sont dans poker-fx.js / poker-scene.js. Monté une fois dans #game, puis mis à jour sur place à chaque lecture :
// la zone d'actions n'est jamais recréée par la lecture de chaque seconde (réglage de relance, « Confirmer le tapis »).
// Jetons fictifs, sans valeur. Utilise les globales de la page : esc, toast, gameAction, game, haptic.
window.Poker = (() => {
  const icon = `<svg viewBox="0 0 48 48" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="6" y="10" width="20" height="28" rx="3" transform="rotate(-12 16 24)"/><rect x="22" y="8" width="20" height="28" rx="3" transform="rotate(8 32 22)"/><path d="M32 15.5c-2.6 2.7-5 4.4-5 6.9a2.6 2.6 0 0 0 4.4 1.8l-.8 2.8h2.8l-.8-2.8a2.6 2.6 0 0 0 4.4-1.8c0-2.5-2.4-4.2-5-6.9z"/></svg>`;
  const rules = `<p><b>Le but</b> — Faire la meilleure main de 5 cartes avec tes 2 cartes et les 5 cartes du milieu, ou faire coucher tous les autres. Celui qui gagne ramasse le pot. <b>Jetons fictifs, sans valeur. Aucun argent, aucun lot.</b> On ne peut ni les acheter, ni les vendre, ni les échanger, et rien ne se joue à côté de la partie.</p>
<p><b>Une main</b> — Avant chaque main, deux joueurs mettent d'office la petite et la grosse blinde (le jeton D montre qui donne ; à deux, le donneur met la petite). Chacun reçoit 2 cartes. On parle à tour de rôle, puis viennent 3 cartes au milieu, puis 1, puis 1, avec un tour de parole après chacune.</p>
<p><b>À ton tour</b> — Parole (rien à suivre), Suivre, Miser ou Relancer, Tapis (tous tes jetons), ou Se coucher. Une relance est au moins aussi grande que la précédente.</p>
<p><b>L'abattage</b> — S'il reste plusieurs joueurs à la fin, on montre les cartes. La meilleure main gagne ; à égalité, on partage. Un joueur à tapis ne peut gagner que ce qu'il a pu suivre : le reste forme un pot à part.</p>
<p><b>Les aides</b> — Ta main est écrite sous tes cartes ; touche-la pour l'ordre des mains. L'animateur choisit les aides de la table : toutes, seulement le nom de la main, ou partie sérieuse.</p>
<p><b>Arriver, partir</b> — Touche une place libre pour t'asseoir : tu joues dès la donne suivante en mettant une grosse blinde, ou tu attends gratuitement qu'elle arrive sur toi. « Je me lève » garde ta place et tes jetons. Quitter à tapis : ta main va jusqu'au bout. <b>Le temps</b> — Si quelqu'un réfléchit plus d'une minute, n'importe quel joueur peut demander la pendule : 30 secondes pour jouer. Un choix d'avance part dès que la parole t'arrive : les autres peuvent le deviner à la vitesse. <b>18 ans et plus.</b></p>`;

  const SUIT = { H: "♥", D: "♦", S: "♠", C: "♣" }, SUITN = { H: "cœur", D: "carreau", S: "pique", C: "trèfle" };
  const RANKN = { A: "As", K: "Roi", Q: "Dame", J: "Valet", T: "10" };
  // Carte du journal (« QH ») → même forme que les cartes de la vue.
  const card = (c) => {
    if (c && typeof c === "object") return c;
    const s = String(c).slice(-1), r = String(c).slice(0, -1);
    return { id: c, rank: r === "T" ? "10" : r, suit: s, red: s === "H" || s === "D", label: `${RANKN[r] || r} de ${SUITN[s] || ""}` };
  };
  const cardHtml = (c, cls = "") => {
    if (!c) return `<span class="pk-card pk-back ${cls}" role="img" aria-label="carte cachée"></span>`;
    c = card(c);
    return `<span class="pk-card ${c.red ? "pk-red" : ""} ${cls}" role="img" aria-label="${esc(c.label)}" data-card="${esc(c.id)}"><b>${esc(c.rank === "T" ? "10" : c.rank)}<small>${SUIT[c.suit] || ""}</small></b><i>${SUIT[c.suit] || ""}</i></span>`;
  };
  const fmt = (n) => (n == null ? "" : Number(n).toLocaleString("fr-CH").replace(/[\u2019']/g, " "));

  // Avatars des adversaires en % du cadre du tapis (ordre : à ma gauche puis sens horaire ; moi en bas, hors du tapis).
  const LAYOUT = {
    1: [[50, 2]], 2: [[30, 3], [70, 3]], 3: [[7, 72], [50, 2], [93, 72]],
    4: [[7, 72], [30, 3], [70, 3], [93, 72]],
    5: [[6, 66], [22, 4], [50, 2], [78, 4], [94, 66]],
    6: [[6, 68], [7, 25], [32, 2], [68, 2], [93, 25], [94, 68]],
    7: [[7, 76], [6, 40], [22, 4], [50, 2], [78, 4], [94, 40], [93, 76]],
    8: [[7, 80], [5, 54], [7, 27], [32, 2], [68, 2], [93, 27], [95, 54], [93, 80]],
  };
  const HEIGHT_K = (size) => (size <= 5 ? 0.8 : size === 6 ? 0.9 : size <= 7 ? 0.95 : 1.05);
  const DID = { check: "Parole", call: "Suit", bet: "Mise", raise: "Relance", allin: "Tapis", fold: "Couché", post: "" };
  const BLIND = { sb: "PB", bb: "GB", entry: "GB", ante: "Ante" };

  let root = null, code = "", g = null, view = null, got = 0, timer = 0, sheetOpen = "", confirm = null, armUntil = 0, lastMode = "";
  let raise = null;  // réglage de la relance ouvert : { to, preset }
  let rows = ["", ""], lastMade = "", lastTurnSeen = "", seatEls = [], betEls = [], lastSize = 0, lastBottom = -1;
  const $r = (s) => root?.querySelector(s);

  function mount(gm) {
    if (!root?.isConnected || code !== gm.code) {
      stop();
      code = gm.code;
      document.body.classList.add("pk-full");
      const el = document.getElementById("game");
      el.dataset.html = "";
      el.innerHTML = `<section class="pk-root" aria-label="Table de poker">
        <div class="pk-banner" aria-hidden="true"><span></span></div>
        <div class="pk-table">
          <div class="pk-felt"><div class="pk-layer pk-bets"></div><div class="pk-layer pk-seats"></div>
            <div class="pk-center"><div class="pk-pot pk-num"></div><div class="pk-board"></div><div class="pk-line"></div></div></div>
          <div class="pk-chips2d" aria-hidden="true"></div><div class="pk-toast pk-num" aria-hidden="true"></div>
        </div>
        <div class="pk-me"><div class="pk-who"><span class="pk-whorow"><span class="pk-nm"></span><span class="pk-dealer" hidden>D</span></span><span class="pk-st pk-num"></span></div><div class="pk-hole"></div>
          <div class="pk-info"><button type="button" class="pk-made" data-pk="ranks"><span></span></button></div><div class="pk-advice"></div></div>
        <div class="pk-actions" role="group" aria-label="Actions"><div class="pk-row pk-row1"></div><div class="pk-row pk-row2"></div>
          <input class="pk-range" type="range" hidden aria-label="Montant de la mise"></div>
        <p class="pk-note" hidden>Jetons fictifs, sans valeur. Aucun argent, aucun lot. · 18 ans et plus</p>
        <div class="pk-live" role="status" aria-live="polite" style="position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)"></div>
      </section><div class="pk-sheet" hidden></div>`;
      root = el.querySelector(".pk-root");
      rows = ["", ""]; seatEls = []; betEls = []; lastSize = 0; lastBottom = -1; raise = null; confirm = null; sheetOpen = "";
      new ResizeObserver(() => layout()).observe(root.querySelector(".pk-table"));
      window.PokerFx?.start(root, gm);
      timer = setInterval(tick, 250);
    }
    accept(gm);
  }
  function stop() {
    clearInterval(timer); timer = 0;
    window.PokerFx?.stop();
    document.body.classList.remove("pk-full");
    root = null; code = ""; g = null; view = null;
  }
  function accept(gm) {
    const prevTurn = g?.poker?.me?.my_turn;
    g = gm; got = performance.now();
    if (!g.poker) return;
    if (g.poker.me?.my_turn && !prevTurn) { armUntil = performance.now() + 350; raise = null; }
    if (!g.poker.me?.my_turn) { raise = null; if (confirm?.mine) confirm = null; }
    if (g.poker.me?.ahead_dropped) flash(g.poker.me.ahead_dropped);
    if (g.poker.me?.ahead_done && window.PokerFx?.once("ad:" + g.poker.me.ahead_done.n)) pop("✓ Joué pour toi, comme prévu");
    window.PokerFx ? window.PokerFx.accept(g) : draw(g.poker);
    controls();
    if (g.phase === "end" && g.poker.ranking && sheetOpen !== "rank" && window.PokerFx?.once("rank:" + g.id)) openSheet("rank");
  }

  // ── Mise en page : taille du tapis plafonnée (stade bas et large), positions des sièges ────────────────────
  function layout() {
    if (!root || !g?.poker) return;
    const t = root.querySelector(".pk-table"), felt = root.querySelector(".pk-felt");
    const W = t.clientWidth, H = t.clientHeight, side = W >= 600 ? 30 : 14, fw = W - 2 * side;
    // Écran haut : le tapis prend la hauteur libre (jusqu'à 1,3 × sa largeur) au lieu de laisser une bande vide au-dessus.
    const top = 24, fh = Math.max(120, Math.min(H - top, Math.max(HEIGHT_K(g.poker.table.size), g.poker.table.size >= 7 ? 1.6 : 1.3) * fw));  // 7 à 9 places : sièges moins serrés
    felt.style.top = Math.max(top, H - fh) + "px"; felt.style.height = fh + "px";
    window.PokerFx?.layout();
  }

  const seatOf = (p, i) => p.seats[i];
  const bottomSeat = (p) => (p.me?.seat ?? 0);
  function slots(p) {
    const n = p.table.size, b = bottomSeat(p), pos = LAYOUT[n - 1] || LAYOUT[8];
    return pos.map((xy, i) => ({ seat: (b + 1 + i) % n, x: xy[0], y: xy[1] }));
  }
  const sideOf = (x, y, crowd) => (x < 15 ? (crowd && y > 40 && y < 62 ? "lb" : "l") : x > 85 ? (crowd && y > 40 && y < 62 ? "rb" : "r") : "t");

  // ── Dessin de la scène retenue (appelé par PokerFx à chaque événement joué) ──────────────────────────────
  function draw(v) {
    if (!root || !g?.poker) return;
    view = v;
    const p = g.poker, n = p.table.size, crowd = n >= 7;
    root.classList.toggle("pk-crowd", crowd);
    const sl = slots(p);
    const seatsL = root.querySelector(".pk-seats"), betsL = root.querySelector(".pk-bets");
    if (lastSize !== n || lastBottom !== bottomSeat(p)) {
      lastSize = n; lastBottom = bottomSeat(p);
      seatsL.innerHTML = sl.map((s) => `<div class="pk-seat pk-${sideOf(s.x, s.y, crowd)[0]}" data-seat="${s.seat}" style="left:${s.x}%;top:${s.y}%"></div>`).join("");
      // Mise sur un anneau intérieur, dans l'axe du siège : devant son joueur, jamais sur la mise du voisin.
      betsL.innerHTML = sl.map((s) => `<div class="pk-bet pk-num" data-bet="${s.seat}" style="left:${50 + (s.x - 50) * (Math.abs(s.x - 50) > 35 ? 0.55 : 0.72)}%;top:${53 + (s.y - 53) * 0.55}%"></div>`).join("")
        + `<div class="pk-bet pk-num s-me" data-bet="${bottomSeat(p)}" style="left:50%;top:80%"></div>`;
      seatEls = [...seatsL.children]; betEls = [...betsL.children];
      layout();
    }
    const turnSeat = p.turn?.seat;
    seatEls.forEach((el) => {
      const i = +el.dataset.seat, s = v.seats[i] || { empty: true }, live = p.seats[i] || {};
      set(el, seatHtml(s, live, i, turnSeat), "html");
      el.className = `pk-seat pk-${el.className.match(/pk-([lrt])\b/)[1]} ${s.empty ? "pk-empty" : ""} ${s.folded ? "pk-folded" : ""} ${live.away ? "pk-away" : ""} ${live.online === false && !live.away ? "pk-off" : ""} ${turnSeat === i ? "pk-turn" : ""} ${v.win?.includes(i) ? "pk-win" : v.win?.length && s.shown?.length ? "pk-lose" : ""}`;
    });
    betEls.forEach((el) => {
      const i = +el.dataset.bet, s = v.seats[i] || {};
      const blind = p.street === "preflop" && s.blind ? `<span class="pk-tag">${BLIND[s.blind] || ""}</span>` : "";
      set(el, s.bet ? `${blind}${fmt(s.bet)}` : "", "html");
      el.classList.toggle("k-raise", s.did?.k === "raise" || s.did?.k === "bet");
      el.classList.toggle("k-allin", s.did?.k === "allin");
      el.style.opacity = s.bet ? 1 : 0;
    });
    // Pot (ramassé + mises) : le total, dont les pots annexes (pot_total les compte déjà).
    const pots = v.pots || [], side = pots.slice(1);
    set($r(".pk-pot"), v.pot_total ? `Pot ${fmt(v.pot_total)}${side.length ? `<span class="pk-side">· dont annexe${side.length > 1 ? "s" : ""} ${side.slice(0, 3).map((x) => fmt(x.amount)).join(" · ")}${side.length > 3 ? " · …" : ""}</span>` : ""}` : "", "html");
    const board = v.board || [];
    $r(".pk-board").classList.toggle("pk-sd", !!v.win?.length && !!v.five?.length);
    set($r(".pk-board"), [0, 1, 2, 3, 4].map((k) => (board[k] ? cardHtml(board[k], `${v.five?.includes(card(board[k]).id) ? "pk-five" : ""} ${v.fresh?.includes(card(board[k]).id) ? "pk-in" : ""}`) : `<span class="pk-card pk-slot" aria-hidden="true"></span>`)).join(""), "html");
    set($r(".pk-line"), lineHtml(v), "html");
    drawMe(v);
  }
  function set(el, val, how) {
    if (!el) return;
    if (how === "html") { if (el._pk !== val) { el.innerHTML = val; el._pk = val; } }
    else if (el.textContent !== val) el.textContent = val;
  }
  function seatHtml(s, live, i, turnSeat) {
    const p = g.poker;
    if (s.empty) {
      const can = p.me?.can_sit || (p.me?.seat != null && (p.street === "between" || p.street === "idle"));
      return `<button type="button" class="pk-av" data-pk="sit" data-seat="${i}" ${can ? "" : "disabled"} aria-label="Place libre${can ? " : s'asseoir" : ""}">＋${p.button === i ? `<span class="pk-dealer pk-dead">D</span>` : ""}</button><span class="pk-nm">${can ? "S'asseoir" : "Libre"}</span>`;
    }
    const v = view, name = s.name || "?", initial = esc([...name][0]?.toUpperCase() || "?");
    const turn = turnSeat === i && p.turn;
    const think = turn ? `<span class="pk-ring"></span>` : "";
    const backs = !s.folded && s.cards ? `<span class="pk-backs">${"<span></span>".repeat(Math.min(4, s.cards))}</span>` : "";
    const dealer = p.button === i ? `<span class="pk-dealer ${p.dead_button ? "pk-dead" : ""}">D</span>` : "";
    const skip = turn && p.me?.can_skip && !s.me ? `<button type="button" class="pk-skip" data-pk="skip" data-seat="${i}" aria-label="Sauter le tour de ${esc(name)} : lancer la pendule">⏭</button>` : "";
    let did = "", k = s.did?.k || "";
    // Un perdant ne garde que la famille de sa main (« Double paire ») ; à 7 places et plus, tout le monde jusqu'au
    // ramassage : le nom entier n'est écrit que pour le gagnant, il se lit d'abord.
    if (s.hand) { const won = v.win?.includes(i); did = (v.win?.length || p.table.size >= 7) && !won ? String(s.hand).split(/ (?::|aux|au|à|de|d')/)[0] : s.hand; k = "hand"; }
    else if (live.leaving) { did = "Parti"; k = "away"; }
    else if (live.away) { did = "Absent"; k = "away"; }
    else if (live.status === "busted") { did = "Éliminé"; k = "away"; }
    else if (live.status === "broke") { did = "À sec"; k = "away"; }
    else if (live.status === "wait_bb" || live.status === "wait_button") { did = "Attend sa place"; k = "away"; }
    else if (turn) { did = thinkText(p.turn); k = "think"; }
    else did = DID[k] || "";
    // Mains montrées en éventail sur l'avatar (jamais sur le voisin ni sur le tableau) ; les 5 cartes du gagnant en or.
    const shown = s.shown?.length ? `<span class="pk-shown">${(p.table.variant === "plo" && s.five ? s.shown.filter((c) => s.five.includes(card(c).id)) : s.shown).map((c) => cardHtml(c, `${s.flip ? "pk-in" : ""} ${v5(c) ? "pk-five" : ""}`)).join("")}</span>` : "";
    return `<button type="button" class="pk-av" data-pk="who" data-seat="${i}" aria-label="${esc(name)}, ${fmt(s.stack)} jetons${did ? ", " + esc(k === "think" ? "réfléchit" : did) : ""}">${initial}${think}${backs}${dealer}${shown}</button>${skip}
      <span class="pk-nm">${esc(name)}</span><span class="pk-st pk-num">${fmt(s.stack)}</span><span class="pk-did k-${k}" ${k === "think" ? "data-think" : ""}>${k === "think" ? "" : esc(did)}</span>`;
  }
  const secsOf = (t) => {
    if (!t) return null;
    const el = (t.secs || 0) + (performance.now() - got) / 1000;
    if (t.clock) return Math.max(0, Math.ceil(t.clock.secs_left - (performance.now() - got) / 1000));
    if (t.limit) return Math.max(0, Math.ceil(t.limit - el));
    return null;
  };
  const elapsed = (t) => Math.max(0, Math.floor((t?.secs || 0) + (performance.now() - got) / 1000));
  // Sans temps limite, l'anneau se vide doucement en 30 s : l'échéance du ⏭ de l'animateur.
  const thinkPct = (t) => {
    if (!t) return 100;
    if (t.clock) return Math.max(0, Math.min(100, (secsOf(t) / 30) * 100));
    if (t.limit) return Math.max(0, Math.min(100, (secsOf(t) / t.limit) * 100));
    return Math.max(0, 100 - (((t.secs || 0) + (performance.now() - got) / 1000) / 30) * 100);
  };
  // À 7 places et plus, la place manque sous les sièges du bas : « ⏳ 12 s ».
  const thinkText = (t) => (t?.clock ? `⏱ ${secsOf(t)} s` : `${g.poker.table.size >= 7 ? "⏳" : "Réfléchit ·"} ${t?.limit ? secsOf(t) : elapsed(t)} s`);
  const v5 = (c) => !!view?.win?.length && !!view?.five?.includes(card(c).id);
  const nameAt = (i) => g.poker.seats[i]?.name || "?";
  function lineHtml(v) {
    const p = g.poker;
    if (v.results) return esc(phrase(v.results));  // la scène garde le résultat jusqu'à la main suivante À L'ÉCRAN
    if (v.notice) return esc(v.notice);
    return { preflop: "Préflop", flop: "Flop", turn: "Turn", river: "River", discard: "Jette une carte", showdown: "Abattage" }[v.street || p.street] || "";
  }
  // Phrase de l'abattage (§ 15.5), composée depuis results ; prénoms des données structurées, échappés au dessin.
  // « Paire d'As » → « une paire d'As » ; « Hauteur Roi » → « la carte la plus haute (Roi) ».
  const handWords = (l) => {
    l = String(l || ""); const w = l.split(/[\s']/)[0], low = l.charAt(0).toLowerCase() + l.slice(1);
    if (w === "Hauteur") return `la carte la plus haute (${l.slice(8)})`;
    return ["Paire", "Double", "Quinte", "Couleur"].includes(w) ? "une " + low : ["Brelan", "Full", "Carré"].includes(w) ? "un " + low : l;
  };
  function phrase(r) {
    const mine = g.poker.me?.seat;
    if (r.uncontested) { const w = r.pots?.[0]?.winners?.[0]; return w ? `Tout le monde s'est couché : ${w.seat === mine ? "tu ramasses" : nameAt(w.seat) + " ramasse"} le pot.` : ""; }
    let won = false;
    // Plusieurs pots au même gagnant : une seule phrase courte (en 390, deux phrases débordaient sur les sièges).
    const solo = (r.pots || []).map((pot) => (pot.winners || []).length === 1 ? pot.winners[0].seat : null);
    if (r.pots?.length > 1 && solo[0] != null && solo.every((x) => x === solo[0])) {
      const w0 = r.pots[0].winners[0], lab = handWords(w0.label), total = r.pots.reduce((a, pot) => a + (pot.winners[0].amount || 0), 0);
      if (w0.seat === mine) return `Tu ramasses ${fmt(total)} jetons (tous les pots) avec ${lab} !`;
      const my = mine != null && (r.shown || []).find((x) => x.seat === mine);
      return `${nameAt(w0.seat)} gagne tous les pots avec ${lab}.${my?.label ? ` Toi : ${handWords(my.label)}.` : ""}`;
    }
    const parts = (r.pots || []).map((pot) => {
      const ws = pot.winners || [], lab = handWords(ws[0]?.label);
      const head = r.pots.length > 1 ? (pot.id === 0 ? "Pot principal : " : "Pot annexe : ") : "";
      if (ws.some((w) => w.seat === mine)) won = true;
      if (ws.length > 1) {
        const meIn = ws.some((w) => w.seat === mine), names = ws.filter((w) => w.seat !== mine).map((w) => nameAt(w.seat));
        if (meIn) names.push("toi");
        const list = names.length > 1 ? names.slice(0, -1).join(", ") + " et " + names[names.length - 1] : names[0];
        return `${head}Égalité : ${list} ${meIn ? "partagez" : "partagent"} (${lab}).`;
      }
      const w = ws[0]; if (!w) return "";
      return w.seat === mine ? `${head}Tu ramasses ${fmt(w.amount)} jetons avec ${lab} !` : `${head}${nameAt(w.seat)} gagne avec ${lab}.`;
    });
    // Perdu à l'abattage : ma main, pour comprendre pourquoi.
    const my = !won && mine != null && (r.shown || []).find((x) => x.seat === mine);
    if (my?.label) parts.push(`Toi : ${handWords(my.label)}.`);
    return parts.join(" ");
  }
  function drawMe(v) {
    const p = g.poker, b = bottomSeat(p), s = v.seats[b] || {}, me = p.me || {}, mine = me.seat != null;
    const who = $r(".pk-who");
    who.classList.toggle("pk-spec", !mine);
    who.classList.toggle("pk-turn", !!me.my_turn);
    set(who.querySelector(".pk-nm"), mine ? `Toi · ${s.name || ""}` : s.empty ? "Spectateur" : s.name || "");
    set(who.querySelector(".pk-st"), s.empty ? "" : fmt(s.stack));
    who.querySelector(".pk-dealer").hidden = !(mine && p.button === b);
    const hole = $r(".pk-hole");
    const cards = mine ? (v.hole || []) : [];
    set(hole, cards.map((c) => cardHtml(c, `${v.five?.includes(card(c).id) ? "pk-five" : ""} ${v.holeFresh ? "pk-in" : ""}`)).join("") || (!mine && s.cards && !s.folded ? cardHtml(null) + cardHtml(null) : ""), "html");
    hole.classList.toggle("pk-four", cards.length >= 3);
    hole.classList.toggle("pk-down", !!(mine && s.folded));
    const made = v.made, lab = made ? `${esc(made.label)}${made.board_only ? " <em>· à tous</em>" : ""}` : "";
    const mb = $r(".pk-made");
    set(mb.firstElementChild, lab, "html");
    mb.setAttribute("aria-label", made ? `Ta main : ${made.label}. Ordre des mains` : "Ordre des mains");
    if (made && lastMade && made.label !== lastMade) { mb.classList.add("pk-new"); setTimeout(() => mb.classList.remove("pk-new"), 1000); live(`Ta main : ${made.label}`); }
    lastMade = made?.label || "";
    const adv = $r(".pk-advice");
    set(adv, v.advice?.short || (me.my_turn && me.to_call ? `${fmt(me.to_call)} à suivre` : me.net != null && mine && p.street === "between" ? netText(me.net - ((p.seats[b]?.stack || 0) - (s.stack || 0))) : ""));
  }

  // Bilan d'après la pile DESSINÉE (le pot qui glisse encore n'est pas compté avant d'arriver).
  const netText = (n) => `${n >= 0 ? "+" : ""}${fmt(n)} depuis ton arrivée`;
  // Décompte recalculé à chaque tick ; seulement une fois le pot ramassé à l'écran, et seulement dans le bandeau.
  const nextIn = (p) => (p.next_in != null && p.street === "between" && !window.PokerFx?.busy ? Math.max(0, Math.ceil(p.next_in - (performance.now() - got) / 1000)) : null);
  // La scène rejoue les coups avec du retard : tant que les cartes du serveur ne sont pas retournées à l'écran (ou que
  // le pot n'est pas donné), ni « À toi de jouer » ni « Main terminée » ; plafond 4 s, jamais de boutons cachés.
  let lagKey = "", lagSince = 0;
  function sceneLag(p) {
    const fx = window.PokerFx, v = fx?.view;
    if (!fx || !v || !fx.busy) return false;
    const behind = (v.board?.length || 0) < (p.board?.length || 0) || (p.street === "between" && !!p.results && !v.results);
    if (!behind) return false;
    const key = `${p.hand_no}:${p.board?.length || 0}:${p.street}`;
    if (key !== lagKey) { lagKey = key; lagSince = performance.now(); }
    return performance.now() - lagSince < 4000;
  }
  const myTurn = (p, me) => !!me.my_turn && !sceneLag(p);
  function bannerHtml(p, me) {
    if (me.my_turn && sceneLag(p)) return `<span>Les cartes arrivent…</span>`;
    if (me.my_turn) return `<span class="pk-bell" aria-hidden="true">🔔</span><span>À toi de jouer <small>· ${me.to_call ? `${fmt(me.to_call)} à suivre` : "rien à suivre"}</small></span>`;
    if (g.phase === "lobby") return `<span>${g.is_host ? "Règle la table, puis lance-la" : "Salle d'attente · touche une place"}</span>`;
    if (g.phase === "end") return `<span>Partie terminée</span>`;
    if (p.to_act != null) return `<span>${esc(nameAt(p.to_act))} réfléchit…</span>`;
    const n = nextIn(p);
    return n != null ? `<span>Prochaine main dans ${n} s</span>` : `<span>Main ${p.hand_no || ""}</span>`;
  }

  // ── Commandes (suivent le serveur tout de suite) ─────────────────────────────────────────────────────────
  function controls() {
    if (!root || !g?.poker) return;
    const p = g.poker, me = p.me || {}, banner = $r(".pk-banner");
    const mineTurn = myTurn(p, me), lobby = g.phase === "lobby";
    lagShown = sceneLag(p);
    banner.classList.toggle("pk-mine", mineTurn);
    set(banner, bannerHtml(p, me), "html");
    banner.setAttribute("aria-hidden", "true");
    if (mineTurn && lastTurnSeen !== p.token) { live(`À toi de jouer${me.to_call ? `, ${me.to_call} à suivre` : ""}`); $r(".pk-hole")?.classList.remove("pk-lit"); void root.offsetWidth; $r(".pk-hole")?.classList.add("pk-lit"); }
    lastTurnSeen = mineTurn ? p.token : "";
    $r(".pk-note").hidden = !lobby;
    const [r1, r2, mode] = actionRows(p, me);
    // Réarmé seulement en ouvrant le réglage (le début du tour l'est dans accept) : un toucher juste après ✕ part.
    if (mode !== lastMode) { if (mode === "raise") armUntil = Math.max(armUntil, performance.now() + 350); lastMode = mode; }
    if (r1 !== rows[0]) { patch($r(".pk-row1"), r1); rows[0] = r1; }
    if (r2 !== rows[1]) { patch($r(".pk-row2"), r2); rows[1] = r2; }
    // Le curseur vit hors des lignes refaites : jamais recréé, le focus de VoiceOver reste dessus.
    const rg = $r(".pk-range");
    rg.hidden = mode !== "raise";
    if (mode === "raise") {
      Object.assign(rg, { min: me.min_to, max: me.max_to, step: p.table.unit || 5 });
      if (+rg.value !== raise.to) rg.value = raise.to;
      rg.setAttribute("aria-valuetext", `${raise.to} jetons`);
    }
    tick();
  }
  // Même suite de boutons : mis à jour sur place (le bouton sous le doigt n'est jamais recréé : − / + tenus, lecture
  // de chaque seconde) ; sinon la ligne est refaite.
  function patch(el, html) {
    const t = document.createElement("template"); t.innerHTML = html;
    const nu = [...t.content.children], old = [...el.children];
    if (nu.length !== old.length || nu.some((n, k) => n.tagName !== old[k].tagName || n.dataset.pk !== old[k].dataset.pk)) { el.innerHTML = html; return; }
    nu.forEach((n, k) => {
      const o = old[k];
      [...o.attributes].forEach((a) => { if (!n.hasAttribute(a.name)) o.removeAttribute(a.name); });
      [...n.attributes].forEach((a) => { if (o.getAttribute(a.name) !== a.value) o.setAttribute(a.name, a.value); });
      if (o.innerHTML !== n.innerHTML) o.innerHTML = n.innerHTML;
    });
  }
  const btn = (cls, pk, main, sub, extra = "") => `<button type="button" class="pk-b ${cls}" data-pk="${pk}" ${extra}>${main}${sub != null && sub !== "" ? `<small>${sub}</small>` : ""}</button>`;
  const state = (t, cls = "") => `<div class="pk-state ${cls}">${t}</div>`;
  function actionRows(p, me) {
    const s = me.seat != null ? p.seats[me.seat] : null;
    if (g.phase === "lobby") {
      const host = g.is_host;
      const r1 = (host ? btn("pk-pre", "settings", "⚙ Réglages") : "") + state(me.seat != null ? `Tu es assis · place ${me.seat + 1}` : "Touche une place libre pour t'asseoir");
      const r2 = host ? btn("pk-go", "start", "Lancer la table", p.lobby?.can_start ? `${p.seats.filter((x) => !x.empty).length} assis` : esc(p.lobby?.why || "Il faut 2 personnes assises"), p.lobby?.can_start ? "" : "disabled")
        : me.seat == null && me.can_sit ? btn("pk-call", "sitany", "S'asseoir", "touche une place libre") : state("En attente que la table soit lancée");
      return [r1, r2, "lobby"];
    }
    if (g.phase === "end") return [state("Partie terminée"), btn("pk-pre", "rank", "Voir le classement"), "end"];
    if (me.my_turn && sceneLag(p)) return [state("Les cartes arrivent…"), state(""), "wait"];
    if (me.my_turn) {
      if (raise) return raiseRows(p, me);
      const call = me.call, conf = confirm?.until > performance.now() ? confirm.kind : "";
      // Confirmation : libellé court sur le bouton, l'explication prend la ligne du haut le temps de la confirmer.
      const r1 = conf === "fold" ? state("Rien à suivre : tu peux rester sans miser. Touche encore pour te coucher.", "pk-wrap")
        : conf ? state(`Touche encore pour miser tout ton tapis (${fmt(conf === "call" ? call?.amount : me.max_to)})`, "pk-wrap")
        : me.raise_why === "incomplete" ? state("Relance impossible : la relance n'est pas complète")
        : me.can_raise ? presetsOf(me, false).map(([x, i]) => btn("pk-pre", "preset", esc(x.label), fmt(x.to), `data-i="${i}"`)).join("") : state(me.to_call ? `${fmt(me.to_call)} à suivre` : "Rien à suivre");
      const fold = conf === "fold" ? btn("pk-fold pk-confirm", "fold", "Sûr ?", "se coucher") : btn("pk-fold", "fold", "Se coucher");
      const mid = me.can_check ? btn("pk-call", "check", "Parole", "sans miser")
        : call ? (call.allin ? (conf === "call" ? btn("pk-confirm", "call", "Tapis ?", fmt(call.amount)) : btn("pk-call", "call", "Suivre", `tapis ${fmt(call.amount)}`)) : btn("pk-call", "call", "Suivre", fmt(call.amount))) : btn("pk-call", "check", "Parole", "", "disabled");
      const allinRaise = me.can_raise && me.min_to >= me.max_to;
      const right = !me.can_raise ? btn("pk-raise", "raise", p.current_bet ? "Relancer" : "Miser", "", "disabled")
        : allinRaise ? (conf === "allinraise" ? btn("pk-confirm", "allinraise", "Tapis ?", fmt(me.max_to)) : btn("pk-raise", "allinraise", "Tapis", fmt(me.max_to)))
        : btn("pk-raise", "raise", p.current_bet ? "Relancer" : "Miser", `dès ${fmt(me.min_to)}`);
      return [r1, fold + mid + right, "turn"];
    }
    const status = s ? statusLine(p, me, s) : spectatorLine(p, me);
    const clock = me.can_clock ? btn("pk-clock", "clock", "⏱ Pendule") : "";
    const ahead = s && !g.me?.away && !s.folded && !s.allin && (me.ahead_options || []).length && p.to_act != null;
    const r1 = state(ahead && !flashing() && !g.me?.away && !p.turn?.clock ? "Choisis d'avance · joué pour toi à ton tour" : status, flashing() ? "pk-flash" : "") + clock;
    if (ahead) {
      const r2 = me.ahead_options.slice(0, 3).map((o) => {
        const on = me.ahead?.kind === o.kind;
        // « Suivre tout » s'annule s'il faudrait aller à tapis : le libellé le dit.
        const [a, b] = o.kind === "callany" ? ["Suivre tout", "sauf tapis"] : String(o.label).split(/ (?=\d)/);
        return `<button type="button" class="pk-b pk-ahead ${on ? "pk-on" : ""}" data-pk="ahead" data-kind="${esc(o.kind)}" data-amount="${o.amount ?? me.to_call ?? 0}" aria-pressed="${on}"><span class="pk-box" aria-hidden="true">${on ? "✓" : ""}</span><span>${esc(a)}${b ? `<small>${esc(b)}</small>` : ""}</span></button>`;
      }).join("");
      return [r1, r2, "ahead"];
    }
    const extra = [];
    if (g.me?.away) extra.push(`<button type="button" class="pk-b pk-go" data-gact="back">↩️ Je reviens</button>`);
    if (me.return_choice === "ask") extra.push(btn("pk-call", "return", "Jouer tout de suite", "en posant une grosse blinde", 'data-target="post"'), btn("", "return", "Attendre ma blinde", "", 'data-target="wait"'));
    if (me.can_show) extra.push(btn("", "show", "Montrer", "mes cartes"));
    if (me.rebuy_pending) extra.push(btn("pk-ahead pk-on", "rebuy", "Recharge à la prochaine main ✓", "", 'data-off="1"'));
    else if (me.can_rebuy && !sceneLag(p)) extra.push(btn("", "rebuy", "Recharger", `${me.rebuys_left} restante${me.rebuys_left > 1 ? "s" : ""}`));
    if (g.is_host && p.street === "between" && !sceneLag(p)) extra.push(btn("", "next", "Donne suivante"));
    if (!g.me && !g.master) extra.push(`<button type="button" class="pk-b pk-go" data-gact="join">Rejoindre la partie</button>`);
    else if (!s) {
      if (me.offer) extra.push(btn("pk-go", "sitoffer", "Une place est libre : m'asseoir", `${Math.ceil(me.offer.secs_left)} s`));
      else if (me.can_sit) extra.push(btn("pk-call", "sitany", "S'asseoir", "touche une place libre"));
      else if (me.can_wait) extra.push(btn("", "wait", "Liste d'attente"));
      else if (me.waitlist_rank) extra.push(btn("", "wait", "Quitter la liste d'attente", "", 'data-off="1"'));
    }
    return [r1, extra.slice(0, 3).join("") || state(s?.folded ? "Tu regardes la fin de la main" : "Bonne partie"), "idle"];
  }
  // Raccourcis de mise avec leur index d'ORIGINE dans me.presets (le toucher lit me.presets[i]).
  // Téléphone : « ¾ pot » retiré ; dans le réglage, « Min » aussi (il part déjà du minimum) : ½ pot, Pot, Tapis restent.
  function presetsOf(me, inRaise) {
    const wide = root.clientWidth >= 430;
    return (me.presets || []).map((x, i) => [x, i])
      .filter(([x]) => wide || (x.label !== "¾ pot" && !(inRaise && x.label === "Min")))
      .slice(-(inRaise && !wide ? 3 : 4));
  }
  function raiseRows(p, me) {
    const conf = confirm?.until > performance.now() && confirm.kind === "send";
    const allin = raise.to >= me.max_to;
    const r1 = conf ? state(`Touche encore pour miser tout ton tapis (${fmt(raise.to)})`, "pk-wrap")
      : btn("pk-x", "raisex", "✕", "", 'aria-label="Annuler la relance"') + presetsOf(me, true).map(([x, i]) => btn(`pk-pre ${raise.preset === i ? "pk-on" : ""}`, "preset", esc(x.label), fmt(x.to), `data-i="${i}"`)).join("");
    const verb = p.current_bet ? "Relancer à" : "Miser";
    const r2 = btn("pk-step", "minus", "−", "", `aria-label="Moins" ${raise.to <= me.min_to ? "disabled" : ""}`)
      + btn(conf ? "pk-confirm" : "pk-raise", "send", conf ? "Tapis ?" : allin ? "Tapis ✓" : `${verb} ${fmt(raise.to)} ✓`, conf || allin ? fmt(raise.to) : "", `aria-label="${allin ? "Tapis" : verb} ${raise.to} jetons"`)
      + btn("pk-step", "plus", "+", "", `aria-label="Plus" ${raise.to >= me.max_to ? "disabled" : ""}`);
    return [r1, r2, "raise"];
  }
  function statusLine(p, me, s) {
    if (g.me?.away) return "☕ Tu es levé·e : ta place t'attend";
    if (p.turn?.clock && p.to_act != null) return `${esc(nameAt(p.to_act))} : ${secsOf(p.turn)} s pour jouer`;
    if (p.street === "between") return sceneLag(p) ? "La main se termine…" : "Main terminée";
    if (s.status === "wait_bb") return "Tu joues quand la grosse blinde arrive sur toi";
    if (s.status === "wait_button") return "Tu joues après le passage du bouton";
    if (s.folded) return "Couché · tu regardes la fin de la main";
    if (s.allin) return "Tapis · la main va jusqu'au bout";
    if (p.to_act != null) return me.to_call ? `${fmt(me.to_call)} à suivre pour l'instant` : "Rien à suivre pour l'instant";
    return "La main continue";
  }
  function spectatorLine(p, me) {
    if (me.waitlist_rank) return `Liste d'attente · tu es ${me.waitlist_rank === 1 ? "1er" : me.waitlist_rank + "e"}`;
    return `Tu regardes la table${p.spectators > 1 ? ` · ${p.spectators} spectateurs` : ""}`;
  }
  let flashUntil = 0, flashText = "", wakeKey = "";
  const flashing = () => flashUntil > performance.now();
  function flash(t) { flashText = t; flashUntil = performance.now() + 2500; live(t); try { haptic(30); } catch {} toast(t); }
  function pop(t) {
    const el = document.createElement("div"); el.className = "pk-pop"; el.textContent = t;
    const b = $r(".pk-banner"); if (b) el.style.top = `${b.offsetTop + b.offsetHeight + 6}px`;  // sous le bandeau, jamais sur ma main
    root?.append(el); setTimeout(() => el.remove(), 1400); try { haptic(25); } catch {} }
  function live(t) { const el = $r(".pk-live"); if (el && el.textContent !== t) el.textContent = t; }

  // Anneau et secondes : variable CSS et textContent, jamais un nouveau rendu.
  let lagShown = false;
  function tick() {
    if (!root || !g?.poker) return;
    if (sceneLag(g.poker) !== lagShown) {
      if (lagShown && g.poker.me?.my_turn) armUntil = performance.now() + 350;
      return controls();
    }
    const t = g.poker.turn, ring = root.querySelector(".pk-turn .pk-ring"), th = root.querySelector(".pk-turn [data-think]");
    if (ring) ring.style.setProperty("--think", thinkPct(t).toFixed(1));
    if (th && t) set(th, thinkText(t));
    // La page ne relit la partie qu'à chaque changement : à 30 s (⏭ de l'animateur) et 60 s (pendule), rien ne change
    // côté serveur, on va donc relire une fois pour faire apparaître le bouton.
    if (t && typeof refreshGame === "function") {
      const e = elapsed(t), step = e >= 60.5 ? 2 : e >= 30.5 ? 1 : 0, key = `${g.poker.token}:${step}`;
      if (step && key !== wakeKey) { wakeKey = key; refreshGame(); }
    }
    set($r(".pk-banner"), bannerHtml(g.poker, g.poker.me || {}), "html");
    if (confirm && confirm.until <= performance.now()) { confirm = null; controls(); }
  }

  // ── Gestes ───────────────────────────────────────────────────────────────────────────────────────────────
  async function act(action, extra = {}) {
    const ok = await gameAction(action, extra, { stale: true });
    return ok !== false;
  }
  const tokenX = () => ({ guess: g.poker.token });
  async function play(kind, amountTo) {
    const p = g.poker, me = p.me;
    raise = null; confirm = null;
    const action = { fold: "pkfold", check: "pkcheck", call: "pkcall", bet: "pkbet" }[kind];
    const extra = kind === "bet" ? { amount: amountTo, ...tokenX() } : tokenX();
    const added = kind === "call" ? me.call?.amount : kind === "bet" ? amountTo - (p.seats[me.seat]?.bet || 0) : 0;
    const k = kind === "bet" ? (amountTo >= me.max_to ? "allin" : p.current_bet ? "raise" : "bet") : kind === "call" && me.call?.allin ? "allin" : kind;
    const pre = window.PokerFx?.prePlay(me.seat, k, added, kind === "bet" ? amountTo : null);
    try { haptic(k === "allin" ? 30 : 12); } catch {}
    controls();
    const ok = await act(action, extra);
    if (!ok) window.PokerFx?.unPlay(pre);
  }
  function onClick(ev) {
    if (!root) return;
    const b = ev.target.closest("[data-pk]");
    if (!b || b.disabled) return;
    if (!root.contains(b) && !b.closest(".pk-sheet, #gDrawer")) return;
    const a = b.dataset.pk, p = g?.poker, me = p?.me || {};
    if (!p) return;
    const armed = performance.now() >= armUntil;
    const turnActs = ["fold", "check", "call", "raise", "allinraise", "preset", "send", "minus", "plus"];
    // Jamais de coup sur les cartes de la main d'avant : la scène doit montrer celles que le serveur m'a données.
    const ids = (h) => (h || []).map((c) => card(c).id).join();
    const synced = !window.PokerFx || !view?.hole || ids(view.hole) === ids(me.hole);
    if (turnActs.includes(a) && (!armed || !synced) && b.closest(".pk-actions")) return;
    ev.preventDefault();
    if (a === "fold") {
      if (me.can_check && confirm?.kind !== "fold") { confirm = { kind: "fold", until: performance.now() + 3000, mine: 1 }; armUntil = performance.now() + 350; return controls(); }
      return play("fold");
    }
    if (a === "check") return play("check");
    if (a === "call") {
      if (me.call?.allin && p.table.confirm_allin && confirm?.kind !== "call") { confirm = { kind: "call", until: performance.now() + 3000, mine: 1 }; armUntil = performance.now() + 350; return controls(); }
      return play("call");
    }
    if (a === "allinraise") {
      if (p.table.confirm_allin && confirm?.kind !== "allinraise") { confirm = { kind: "allinraise", until: performance.now() + 3000, mine: 1 }; armUntil = performance.now() + 350; return controls(); }
      return play("bet", me.max_to);
    }
    if (a === "raise") { raise = { to: me.min_to, preset: -1 }; armUntil = performance.now() + 200; return controls(); }
    if (a === "raisex") { raise = null; confirm = null; return controls(); }
    if (a === "preset") {
      const ps = me.presets?.[+b.dataset.i]; if (!ps) return;
      raise = { to: ps.to, preset: +b.dataset.i }; confirm = null; return controls();
    }
    if (a === "minus" || a === "plus") { if (held) { held = false; return; } step(a === "plus" ? 1 : -1); return; }
    if (a === "send") {
      if (raise.to >= me.max_to && p.table.confirm_allin && confirm?.kind !== "send") { confirm = { kind: "send", until: performance.now() + 3000, mine: 1 }; armUntil = performance.now() + 350; return controls(); }
      return play("bet", raise.to);
    }
    if (a === "ahead") {
      const kind = me.ahead?.kind === b.dataset.kind ? "off" : b.dataset.kind;
      try { haptic(12); } catch {}
      return act("pkahead", { target: kind, amount: +b.dataset.amount || 0, ...tokenX() });
    }
    if (a === "clock") return act("pkclock");
    if (a === "show") return act("pkshow");
    if (a === "rebuy") return act("pkrebuy", { target: b.dataset.off ? "off" : "" });
    if (a === "next") return act("pknext");
    if (a === "wait") return act("pkwait", { target: b.dataset.off ? "off" : "on" });
    if (a === "return") return act("pkreturn", { target: b.dataset.target });
    if (a === "start") return act("start");
    if (a === "sitany") return flash("Touche une place libre (＋) autour de la table");
    if (a === "sitoffer") return act("pksit", { amount: me.offer.seat, target: p.table.entry || "post" });
    if (a === "sit") {
      const i = +b.dataset.seat;
      if (g.phase === "lobby") return act(me.seat != null ? "pkmove" : "pksit", { amount: i });
      return openSheet("sit", i);
    }
    if (a === "who") { const i = +b.dataset.seat; if (i !== me.seat) openSheet("who", i); return; }
    if (a === "skip") return openSheet("skip", +b.dataset.seat);
    if (a === "ranks") return openSheet("ranks");
    if (a === "rank") return openSheet("rank");
    if (a === "settings") return openSheet("settings");
    if (a === "standafter") { closeDrawer?.(); return act("pkstandafter", { target: me.stand_after ? "off" : "on" }); }
    if (a === "stand") return openSheet("stand");
    if (a === "last") { closeDrawer?.(); return act("pklast"); }
    if (a === "finish") return openSheet("finish");
    if (a === "move") { closeDrawer?.(); return flash("Touche une place libre (＋) pour changer de place"); }
    if (a === "x") return closeSheet();
    if (a === "go") return sheetGo(b);
    if (a === "set") { const k = b.dataset.k, v = b.dataset.v; return act("pkset", { settings: { [k]: /^\d+$/.test(v) && k !== "blinds" ? +v : v === "true" ? true : v === "false" ? false : v } }); }
  }
  function step(dir, mult = 1) {
    const me = g.poker.me, u = (g.poker.table.blinds?.bb || 10) * mult;
    if (!raise) return;
    raise.to = Math.max(me.min_to, Math.min(me.max_to, raise.to + dir * u));
    raise.preset = -1; confirm = null; controls();
  }
  // − / + tenus : répétés toutes les 80 ms après 400 ms, le pas grandit (1 GB, puis 5, puis 25) : 20 → 1 000 en ~2 s.
  let held = false, holdT = 0;
  const stopHold = () => { clearTimeout(holdT); holdT = 0; };
  document.addEventListener("pointerdown", (e) => {
    const b = e.target.closest?.('.pk-actions [data-pk="minus"], .pk-actions [data-pk="plus"]');
    if (!b || b.disabled || !raise || performance.now() < armUntil) return;
    const dir = b.dataset.pk === "plus" ? 1 : -1;
    held = false; stopHold();
    let n = 0;
    const rep = () => { held = true; n++; step(dir, n < 10 ? 1 : n < 24 ? 5 : 25); if (raise && raise.to > g.poker.me.min_to && raise.to < g.poker.me.max_to) holdT = setTimeout(rep, 80); };
    holdT = setTimeout(rep, 400);
  });
  ["pointerup", "pointercancel"].forEach((k) => document.addEventListener(k, stopHold));

  // ── Feuilles maison ──────────────────────────────────────────────────────────────────────────────────────
  function openSheet(kind, arg) {
    const p = g.poker, me = p.me || {}, sh = document.querySelector(".pk-sheet");
    if (!sh) return;
    let h = "";
    const x = `<button type="button" class="pk-sheet-x" data-pk="x" aria-label="Fermer">✕</button>`;
    if (kind === "sit") {
      const j = p.seats[arg]?.joins || { post: "next", wait: 0 };
      const txt = j.post === "bb" ? `La grosse blinde arrive sur cette place dans ${j.wait} donne${j.wait > 1 ? "s" : ""} : tu attends gratuitement.`
        : j.post === "button" ? "Tu attends le passage du bouton, puis tu joues."
        : "Tu joues dès la prochaine donne en posant une grosse blinde (ou gratuitement si la table reprend).";
      const move = me.seat != null;
      h = `<h3>${move ? "Changer de place" : "S'asseoir ici"} ?</h3><p>${txt}</p>${btn("pk-go", "go", move ? "Changer de place" : "M'asseoir", "", `data-go="${move ? "move" : "sit"}" data-seat="${arg}"`)}${btn("", "x", "Annuler")}`;
    } else if (kind === "who") {
      const s = p.seats[arg], pl = g.players.find((q) => q.pid === s.pid);
      h = `<h3>${esc(s.name)}</h3><p>${fmt(s.stack)} jetons${s.rebuys ? ` · ${s.rebuys} recharge${s.rebuys > 1 ? "s" : ""}` : ""}</p>
        ${pl && !pl.name_reported ? `<button type="button" class="pk-b" data-gact="nreport" data-target="${esc(pl.pid)}" data-name="${esc(pl.name)}">🚩 Signaler ce prénom</button>` : ""}${btn("", "x", "Fermer")}`;
    } else if (kind === "skip") {
      const s = p.seats[arg], free = !(p.current_bet > (s?.bet || 0));
      h = s?.online === false ? `<h3>${esc(s.name)} est hors ligne</h3><p>${free ? "Il ou elle fait parole" : "Il ou elle se couche"} tout de suite.</p>${btn("pk-go", "go", "Jouer pour la table", "", 'data-go="skip"')}${btn("", "x", "Attendre")}`
        : `<h3>Lancer la pendule sur ${esc(s?.name)} ?</h3><p>${esc(s?.name)} aura 30 s, puis ${free ? "fera <b>parole</b> (rien à suivre)" : `se couchera (${fmt(p.current_bet - (s?.bet || 0))} à suivre)`}.</p>
          <label class="pk-opt" style="display:flex;align-items:center;gap:10px;min-height:44px"><input type="checkbox" class="switch" data-skip-away> <span>et marquer ${esc(s?.name)} absent·e</span></label>
          ${btn("pk-go", "go", "Lancer la pendule", "", 'data-go="skip"')}${btn("", "x", "Attendre")}`;
    } else if (kind === "ranks") {
      const RANKS = [["Quinte flush royale", "La suite du 10 à l'As, même symbole."], ["Quinte flush", "Une suite de 5, même symbole."], ["Carré", "4 cartes de même valeur."], ["Full", "Un brelan et une paire."], ["Couleur", "5 cartes du même symbole, dans n'importe quel ordre."], ["Quinte", "5 cartes qui se suivent (l'As peut compter comme 1)."], ["Brelan", "3 cartes de même valeur."], ["Double paire", "Deux paires."], ["Paire", "2 cartes de même valeur."], ["Carte haute", "Rien de tout ça : la carte la plus haute compte."]];
      const cat = view?.made?.cat;
      h = `<h3>Ordre des mains</h3><p>De la plus forte à la plus faible. On garde les 5 meilleures cartes.${p.table.variant === "plo" ? " En Omaha, ta main = exactement <b>2</b> de tes 4 cartes + <b>3</b> du tableau." : ""}</p>
        ${view?.advice?.full ? `<p><b>${esc(view.advice.full)}</b></p>` : ""}
        <ol class="pk-ranks">${RANKS.map(([n, d], k) => `<li class="${cat != null && 9 - cat === k ? "pk-mine" : ""}"><b>${k + 1}. ${n}${cat != null && 9 - cat === k ? " · Toi" : ""}</b><small>${d}</small></li>`).join("")}</ol>
        <p style="margin-top:10px">Même nom de main ? On compare la valeur de la main, puis les cartes d'à côté. Seules 5 cartes comptent. Toujours égal : on partage. Les symboles ne départagent jamais.</p>${btn("", "x", "Fermer")}`;
    } else if (kind === "rank") {
      h = `<h3>Classement</h3><ol class="pk-ranks">${(p.ranking || []).map((r) => `<li class="${r.me ? "pk-mine" : ""}"><b>${r.place}. ${esc(r.name)}</b><span class="pk-num">${r.net >= 0 ? "+" : ""}${fmt(r.net)}</span>${r.rebuys ? `<small>${r.rebuys} recharge${r.rebuys > 1 ? "s" : ""}</small>` : ""}</li>`).join("")}</ol><p>Jetons fictifs, sans valeur.</p>${btn("", "x", "Fermer")}`;
    } else if (kind === "settings") {
      const t = p.table, lobby = g.phase === "lobby";
      const seg = (k, label, opts, cur) => `<div class="pk-opt"><span>${label}</span><div class="pk-seg" role="group" aria-label="${label}">${opts.map(([v, l]) => `<button type="button" data-pk="set" data-k="${k}" data-v="${v}" aria-pressed="${String(cur) === String(v)}">${l}</button>`).join("")}</div></div>`;
      h = `<h3>Réglages de la table</h3><div class="pk-opts">
        ${lobby ? seg("variant", "Variante", [["nlhe", "Texas Hold'em"], ["plo", "Omaha"]], t.variant) : ""}
        ${lobby ? seg("format", "Format", [["libre", "Partie libre"], ["tournoi", "Tournoi"], ["eclair", "Éclair"]], t.format) : ""}
        ${seg("size", "Places", [[2, "2"], [5, "5"], [6, "6"], [7, "7"], [9, "9"]], t.size)}
        ${lobby || t.format === "libre" ? seg("blinds", "Blindes", [["5/10", "5 / 10"], ["10/20", "10 / 20"], ["25/50", "25 / 50"]], `${t.blinds.sb}/${t.blinds.bb}`) : ""}
        ${lobby ? seg("start_stack", "Tapis de départ", [[500, "500"], [1000, "1 000"], [2000, "2 000"]], t.start_stack) : ""}
        ${seg("think", "Temps pour jouer", [[0, "Libre"], [30, "30 s"], [45, "45 s"], [60, "60 s"]], t.think)}
        ${seg("help", "Aides aux débutants", [["all", "Toutes"], ["name", "Nom de la main"], ["serious", "Partie sérieuse"]], t.help_next || t.help)}
        </div><p>Les aides sont les mêmes pour tout le monde. Elles ne regardent que tes cartes et le tableau, jamais celles des autres.</p>
        <p>Jetons fictifs, sans valeur. Aucun argent, aucun lot. · 18 ans et plus</p>${btn("", "x", "Fermer")}`;
    } else if (kind === "stand" || kind === "exit") {
      const inHand = me.seat != null && p.seats[me.seat]?.cards > 0 && !p.seats[me.seat]?.folded && !["between", "idle"].includes(p.street);
      const allin = inHand && p.seats[me.seat]?.allin;
      const tour = p.table.format !== "libre";
      h = `<h3>${inHand ? "Tu es dans une main" : "Quitter la table ?"}</h3>
        <p>${tour ? "Quitter = abandonner le tournoi." : allin ? "Ta main va jusqu'au bout ; ce qu'elle gagne t'attend si tu reviens." : inHand ? "Ta main sera couchée à ton tour." : "Tu restes là pour regarder."}</p>
        ${me.seat != null ? `<button type="button" class="pk-b pk-go" data-gact="away">☕ Je me lève <small>place et jetons gardés</small></button>` : ""}
        ${btn("", "go", kind === "exit" ? "Quitter quand même" : "Quitter la table", "", `data-go="${kind === "exit" ? arg : "stand"}"`)}${btn("", "x", "Annuler")}`;
    } else if (kind === "finish") {
      h = `<h3>Terminer la partie ?</h3><p>Le classement s'affiche pour tout le monde. Cette action ne s'annule pas.</p>${btn("pk-go", "go", "Terminer la partie", "", 'data-go="finish"')}${btn("", "x", "Annuler")}`;
    }
    if (!h) return;
    sheetOpen = kind;
    sh.innerHTML = `<div class="pk-sheet-panel" role="dialog" aria-modal="true">${x}${h}</div>`;
    sh.dataset.arg = arg ?? "";
    sh.hidden = false;
    sh.onclick = (e) => { if (e.target === sh) closeSheet(); };
  }
  function closeSheet() { const sh = document.querySelector(".pk-sheet"); if (sh) { sh.hidden = true; sh.innerHTML = ""; } sheetOpen = ""; }
  async function sheetGo(b) {
    const go = b.dataset.go, p = g.poker, arg = document.querySelector(".pk-sheet")?.dataset.arg;
    const away = !!document.querySelector("[data-skip-away]")?.checked;
    closeSheet();
    if (go === "sit") return act("pksit", { amount: +b.dataset.seat, target: p.table.entry || "post" });
    if (go === "move") return act("pkmove", { amount: +b.dataset.seat });
    if (go === "skip") return act("pkskip", { target: away ? "away" : "", ...tokenX() });
    if (go === "stand") { closeDrawer?.(); return act("pkstand"); }
    if (go === "finish") { closeDrawer?.(); return act("pkfinish"); }
    if (go === "leave" || go === "away") { closeDrawer?.(); if (go === "away") { if (!await gameAction("leave")) return; setGame(""); return renderGame(null); } return gameAction("leave"); }
    void arg;
  }
  // « Arrêter de jouer » / « Quitter la partie » du menu générique : la feuille du poker, jamais confirm().
  function exit(how) {
    if (!root || !g?.poker || !["leave", "away"].includes(how) || !g.me) return false;
    openSheet("exit", how);
    return true;
  }

  // Entrées du poker en tête du menu ☰ (le « Je me lève » générique reste juste au-dessus).
  function drawer(gm) {
    const p = gm.poker; if (!p || !gm.me) return "";
    const me = p.me || {}, seated = me.seat != null, between = ["between", "idle"].includes(p.street), inHand = seated && p.seats[me.seat]?.cards > 0 && !between;
    const it = (pk, t, sub = "", extra = "") => `<button type="button" class="secondary g-exit" data-pk="${pk}" ${extra}>${t}${sub ? ` <small>${sub}</small>` : ""}</button>`;
    return `<div class="pk-drawer" style="display:grid;gap:6px;margin:0 0 10px">
      ${inHand ? it("standafter", me.stand_after ? "✓ Je me lève après cette main" : "Je me lève après cette main") : ""}
      ${it("ranks", "Ordre des mains")}
      ${seated && between && gm.phase === "play" ? it("move", "Changer de place") : ""}
      ${!seated && (me.can_wait || me.waitlist_rank) ? it("wait", me.waitlist_rank ? `Liste d'attente · ${me.waitlist_rank}e` : "Liste d'attente", "", me.waitlist_rank ? 'data-off="1"' : "") : ""}
      ${seated ? it("stand", "Quitter la table", "rester spectateur") : ""}
      ${gm.is_host ? `${it("settings", "⚙ Réglages de la table")}${gm.phase === "play" ? it("last", p.table.last_round ? "✓ Dernier tour annoncé" : "Dernier tour") : ""}${gm.phase === "play" && p.street === "between" ? it("next", "Donne suivante") : ""}${gm.phase === "play" ? it("finish", "Terminer la partie", "classement affiché") : ""}` : ""}
    </div>`;
  }
  function key(e) {
    if (!root || !g?.poker?.me?.my_turn || e.target.closest?.("input, textarea") || document.querySelector(".pk-sheet:not([hidden])")) return;
    const map = { f: "fold", c: g.poker.me.can_check ? "check" : "call", r: "raise", a: "allinraise", enter: raise ? "send" : "", escape: raise ? "raisex" : "" };
    const a = map[e.key.toLowerCase()]; if (!a) return;
    const b = root.querySelector(`.pk-actions [data-pk="${a}"]`) || (a === "allinraise" && root.querySelector('.pk-actions [data-pk="raise"]'));
    if (b && !b.disabled) { e.preventDefault(); b.click(); }
  }
  document.addEventListener("click", onClick);
  document.addEventListener("keydown", key);
  document.addEventListener("input", (e) => { if (e.target.classList?.contains("pk-range") && raise) { raise.to = +e.target.value; raise.preset = -1; controls(); } });

  return { icon, rules, mount, stop, accept, draw, exit, drawer, card, cardHtml, fmt, slots, get g() { return g; }, get root() { return root; } };
})();

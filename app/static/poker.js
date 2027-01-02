// 🂡 Poker « Cascade » (30.12, v3 01.01) : plateau HTML (fait foi, lisible par VoiceOver, cibles de 44 px) ; la scène 3D
// et les animations sont dans poker-fx.js / poker-scene.js. Monté une fois dans #game, puis mis à jour sur place à chaque
// lecture : rien n'est recréé sous le doigt ni au milieu d'un effet (morph), la zone d'actions garde ses boutons.
// Réglages : 7 tables toutes prêtes, « Personnaliser » rangé par thèmes, « Cette table » pour les joueurs, didacticiel.
// Jetons fictifs, sans valeur. Utilise les globales de la page : esc, toast, gameAction, gapi, game, haptic, renderGame.
window.Poker = (() => {
  const icon = `<svg viewBox="0 0 48 48" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="6" y="10" width="20" height="28" rx="3" transform="rotate(-12 16 24)"/><rect x="22" y="8" width="20" height="28" rx="3" transform="rotate(8 32 22)"/><path d="M32 15.5c-2.6 2.7-5 4.4-5 6.9a2.6 2.6 0 0 0 4.4 1.8l-.8 2.8h2.8l-.8-2.8a2.6 2.6 0 0 0 4.4-1.8c0-2.5-2.4-4.2-5-6.9z"/></svg>`;
  const rules = `<p><b>Le but</b> — Faire la meilleure main de 5 cartes avec tes 2 cartes et les 5 cartes du milieu, ou faire coucher tous les autres. Celui qui gagne ramasse le pot. <b>Jetons fictifs, sans valeur. Aucun argent, aucun lot.</b> On ne peut ni les acheter, ni les vendre, ni les échanger, et rien ne se joue à côté de la partie.</p>
<p><b>Une main</b> — Avant chaque main, deux joueurs mettent d'office la petite et la grosse blinde (le jeton D montre qui donne ; à deux, le donneur met la petite). Chacun reçoit 2 cartes. On parle à tour de rôle, puis viennent 3 cartes au milieu, puis 1, puis 1, avec un tour de parole après chacune.</p>
<p><b>À ton tour</b> — Parole (rien à suivre), Suivre, Miser ou Relancer, Tapis (tous tes jetons), ou Se coucher. Une relance est au moins aussi grande que la précédente.</p>
<p><b>L'abattage</b> — S'il reste plusieurs joueurs à la fin, on montre les cartes. La meilleure main gagne ; à égalité, on partage. Un joueur à tapis ne peut gagner que ce qu'il a pu suivre : le reste forme un pot à part.</p>
<p><b>Les aides</b> — Ta main est écrite sous tes cartes ; touche-la pour l'ordre des mains. L'animateur choisit les aides de la table : toutes, seulement le nom de la main, ou partie sérieuse.</p>
<p><b>Arriver, partir</b> — Touche une place libre pour t'asseoir : tu joues dès la donne suivante en mettant une grosse blinde, ou tu attends gratuitement qu'elle arrive sur toi. « Je me lève » garde ta place et tes jetons. Quitter à tapis : ta main va jusqu'au bout. <b>Le temps</b> — Si quelqu'un réfléchit plus d'une minute, n'importe quel joueur peut demander la pendule : 30 secondes pour jouer. Un choix d'avance part dès que la parole t'arrive : les autres peuvent le deviner à la vitesse. <b>18 ans et plus.</b></p>
<p><button type="button" class="secondary" data-pk="tuto">Comment on joue</button></p>`;

  const SUIT = { H: "♥", D: "♦", S: "♠", C: "♣" }, SUITN = { H: "cœur", D: "carreau", S: "pique", C: "trèfle" };
  const RANKN = { A: "As", K: "Roi", Q: "Dame", J: "Valet", T: "10" };
  // Carte du journal (« QH ») → même forme que les cartes de la vue.
  const card = (c) => {
    if (c && typeof c === "object") return c;
    const s = String(c).slice(-1), r = String(c).slice(0, -1);
    return { id: c, rank: r === "T" ? "10" : r, suit: s, red: s === "H" || s === "D", label: `${RANKN[r] || r} de ${SUITN[s] || ""}` };
  };
  const face = (c) => `<b>${esc(c.rank === "T" ? "10" : c.rank)}<small>${SUIT[c.suit] || ""}</small></b><i>${SUIT[c.suit] || ""}</i>`;
  const cardHtml = (c, cls = "", attrs = "") => {
    if (!c) return `<span class="pk-card pk-back ${cls}" role="img" aria-label="carte cachée"></span>`;
    c = card(c);
    return `<span class="pk-card ${c.red ? "pk-red" : ""} ${cls}" role="img" aria-label="${esc(c.label)}" data-card="${esc(c.id)}" ${attrs}>${face(c)}</span>`;
  };
  // Ordre des mains, avec un exemple de 5 cartes : dans « ? » (règles) et sous le nom de ma main (« Toi »).
  const HANDS = [["Quinte flush royale", "La suite du 10 à l'As, même symbole.", "AS KS QS JS TS"],
    ["Quinte flush", "Une suite de 5, même symbole.", "9H 8H 7H 6H 5H"], ["Carré", "4 cartes de même valeur.", "7C 7D 7H 7S KD"],
    ["Full", "Un brelan et une paire. Deux brelans font un full.", "TH TD TS 4C 4H"],
    ["Couleur", "5 cartes du même symbole, dans n'importe quel ordre.", "AD JD 8D 6D 2D"],
    ["Quinte", "5 cartes qui se suivent (l'As peut compter comme 1).", "9C 8D 7S 6H 5C"], ["Brelan", "3 cartes de même valeur.", "QS QH QD 8C 3S"],
    ["Double paire", "Deux paires.", "JH JC 5S 5D AC"], ["Paire", "2 cartes de même valeur.", "AH AC KS 9D 4C"],
    ["Carte haute", "Rien de tout ça : la carte la plus haute compte.", "AS JD 8C 6H 2S"]];
  const handsList = (cat) => `<ol class="pk-ranks pk-hands">${HANDS.map(([n, d, ex], k) => { const mine = cat != null && 9 - cat === k;
      return `<li class="${mine ? "pk-mine" : ""}"><b>${k + 1}. ${n}${mine ? " · Toi" : ""}</b><span class="pk-mini">${ex.split(" ").map((c) => cardHtml(c)).join("")}</span><small>${d}</small></li>`; }).join("")}</ol>
    <p style="margin-top:10px">Même nom de main ? On compare la valeur de la main, puis les cartes d'à côté. Seules 5 cartes comptent. Toujours égal : on partage. Les symboles ne départagent jamais.</p>`;
  const fmt = (n) => (n == null ? "" : Number(n).toLocaleString("fr-CH").replace(/[\u2019']/g, " "));
  // Espaces insécables avant « ? ! : ; » et dans les guillemets : jamais un signe seul en bout de ligne.
  const nb = (h) => String(h).replace(/ ([?!:;»])/g, "\u00a0$1").replace(/« /g, "«\u00a0");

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
  const FORMATS = { libre: "Partie libre", tournoi: "Tournoi", eclair: "Éclair", sprint: "Sprint à 3" };
  const CAP = { eclair: 6, sprint: 3 };  // places au plus (app/poker.py, CAP)

  let root = null, code = "", g = null, view = null, got = 0, timer = 0, sheetOpen = "", confirm = null, armUntil = 0, turnArm = 0, lastMode = "";
  let raise = null;  // réglage de la relance ouvert : { to, preset }
  let rows = ["", ""], lastMade = "", lastTurnSeen = "", seatEls = [], betEls = [], lastSize = 0, lastBottom = -1;
  let pick = null, thrown = null, setErr = null, tuto = null, tutoResume = null, endSeen = 0;
  let aheadOpen = false;  // aides « Toutes » : les coups d'avance restent repliés derrière « Choisir d'avance » (débutants)
  const $r = (s) => root?.querySelector(s);

  // Mise à jour sur place : mêmes nœuds quand la forme ne change pas (une carte garde son élément, ses classes changent :
  // les transitions et les effets du verdict se jouent une fois, jamais coupés par la lecture de chaque seconde).
  function morph(el, html) {
    const t = document.createElement("template"); t.innerHTML = html;
    sync(el, t.content);
  }
  function sync(a, b) {
    const an = [...a.childNodes], bn = [...b.childNodes];
    bn.forEach((y, i) => {
      const x = an[i];
      if (!x) { a.appendChild(y.cloneNode(true)); return; }
      if (x.nodeType !== y.nodeType || x.nodeName !== y.nodeName || (x.nodeType === 1 && (x.dataset.card || "") !== (y.dataset.card || ""))) { a.replaceChild(y.cloneNode(true), x); return; }
      if (x.nodeType === 3) { if (x.nodeValue !== y.nodeValue) x.nodeValue = y.nodeValue; return; }
      if (x.nodeType !== 1) return;
      [...x.attributes].forEach((at) => { if (!y.hasAttribute(at.name)) x.removeAttribute(at.name); });
      [...y.attributes].forEach((at) => { if (x.getAttribute(at.name) !== at.value) x.setAttribute(at.name, at.value); });
      sync(x, y);
    });
    for (let i = an.length - 1; i >= bn.length; i--) a.removeChild(an[i]);
  }

  // Chaque joueur garde son décor sur cet appareil, indépendamment du format choisi par l'animateur.
  const decorKey = "vp-poker-decor";
  const decors = [
    { id:"monte", name:"Monte-Carlo", note:"Feutre émeraude · acajou", base:"#0b5144", light:"#32a788", dark:"#041e1b", rail:"#793915", trim:"#f9d387",
      art:'<path d="M22 30C9 22 17 10 25 6c8 5 15 16 3 24l-3-3-3 3Zm3-6-4 10h8zM15 33Q4 29 6 14m29 19q11-4 9-19M10 26l-7-2m6-3 4-6m27 11 7-2m-6-3-4-6"/>' },
    { id:"vegas", name:"Las Vegas", note:"Bleu électrique · chrome", base:"#0d3988", light:"#2887ee", dark:"#030f32", rail:"#47608d", trim:"#62dcff", neon:true,
      art:'<path d="M2 32h46M6 32V20h7v12m3 0V15l5 4v13m4 0V13l-4-6h8l-4 6m6 19V20h6v12m2 0V13h5v19M25 7V2"/>' },
    { id:"diamond", name:"Black Diamond", note:"Carbone · or brossé", base:"#242429", light:"#54535b", dark:"#050509", rail:"#1e1e25", trim:"#ffcf6e",
      art:'<path d="m5 14 8-9h24l8 9-20 21zM5 14h40M13 5l4 9 8-9 8 9 4-9M17 14l8 21 8-21"/>' },
    { id:"royal", name:"Royal Lounge", note:"Velours bordeaux · laiton", base:"#680d29", light:"#bf3458", dark:"#230517", rail:"#872039", trim:"#ffda89",
      art:'<path d="M9 29 4 9l12 10 9-15 9 15L46 9l-5 20ZM10 34h30M22 22l3-4 3 4-3 4z"/>' },
    { id:"party", name:"Vendredi Party", note:"Prune · néon rose", base:"#67105c", light:"#c72fa0", dark:"#200727", rail:"#682287", trim:"#ff6bcc", neon:true,
      art:'<circle cx="25" cy="19" r="15"/><ellipse cx="25" cy="19" rx="7" ry="15"/><path d="M10 19h30M12 12h26M12 26h26M5 2v10M0 7h10m35 18v10m-5-5h10"/>' }
  ];
  let decor = decors[0];
  try { decor = decors.find(d => d.id === localStorage.getItem(decorKey)) || decor; } catch {}
  const palette = d => `--cloth:${d.base};--glint:${d.light};--shade:${d.dark};--rail:${d.rail};--rim:${d.trim}`;
  const emblem = d => `<svg aria-hidden="true" viewBox="0 0 50 38" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round">${d.art}</svg>`;
  function setDecor(d) {
    decor = d;
    root.dataset.decor = d.id;
    root.querySelector(".pk-brand").innerHTML = emblem(d) + `<span>${d.name}</span>`;
    root.style.cssText = palette(d);
    const play = root.closest("#gamePlay");
    play?.style.setProperty("--pk-room", d.dark);
    play?.style.setProperty("--pk-light", d.base);
    window.PokerFx?.setDecor(d);
  }
  function chipGuide() {
    return `<div class="pk-chip-guide" aria-label="Valeur des jetons">${[...PokerFx.denominations].reverse().map(([n,k]) => {
      const [base,spot,edge] = PokerFx.colors[k];
      return `<span><i aria-hidden="true" style="--c:${base};--s:${spot};--e:${edge}"></i>${fmt(n)}</span>`;
    }).join("")}</div>`;
  }
  function decorHtml() {
    return `<h3>Décor de la table</h3><p class="pk-sub">Ton choix reste sur cet appareil.</p>
      <div class="pk-decors">${decors.map(d => `<button type="button" class="pk-decor" style="${palette(d)}" data-pk="decor-pick" data-id="${d.id}" aria-pressed="${d === decor}">
        <span class="pk-sample" aria-hidden="true">${emblem(d)}</span>
        <span><b>${d.name}</b><small>${d.note}</small></span><i aria-hidden="true">${d === decor ? "✓" : ""}</i>
      </button>`).join("")}</div><h4>Valeur des jetons</h4>${chipGuide()}`;
  }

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
          <div class="pk-lamp" aria-hidden="true"></div>
          <div class="pk-felt"><div class="pk-brand" aria-hidden="true"></div><div class="pk-layer pk-bets"></div><div class="pk-layer pk-seats"></div>
            <div class="pk-center"><div class="pk-pot pk-num"></div><div class="pk-board"></div><div class="pk-line"></div></div></div>
          <div class="pk-chips2d" aria-hidden="true"></div>
          <div class="pk-royal" aria-hidden="true"></div><div class="pk-plaque" aria-hidden="true"></div>
        </div>
        <div class="pk-me"><div class="pk-who"><span class="pk-whorow"><span class="pk-nm"></span><span class="pk-dealer" hidden>D</span><span class="pk-leadtag pk-leadme" hidden>En tête</span></span><span class="pk-st pk-num"></span></div><div class="pk-hole"></div>
          <div class="pk-info"><button type="button" class="pk-made" data-pk="ranks"><span></span></button></div><div class="pk-advice"></div></div>
        <div class="pk-actions" role="group" aria-label="Actions"><div class="pk-row pk-row1"></div><div class="pk-row pk-row2"></div>
          <input class="pk-range" type="range" hidden aria-label="Montant de la mise"></div>
        <p class="pk-note" hidden>Jetons fictifs, sans valeur. Aucun argent, aucun lot. · 18 ans et plus</p>
        <div class="pk-live" role="status" aria-live="polite" style="position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)"></div>
      </section><div class="pk-sheet" hidden></div>`;
      root = el.querySelector(".pk-root");
      rows = ["", ""]; seatEls = []; betEls = []; lastSize = 0; lastBottom = -1; raise = null; confirm = null; sheetOpen = ""; pick = null; thrown = null; tuto = null;
      new ResizeObserver(() => layout()).observe(root.querySelector(".pk-table"));
      setDecor(decor);
      window.PokerFx?.start(root, gm, decor);
      timer = setInterval(tick, 250);
    }
    accept(gm);
  }
  function stop() {
    clearInterval(timer); timer = 0;
    window.PokerFx?.stop();
    const play = root?.closest("#gamePlay");
    play?.style.removeProperty("--pk-room");
    play?.style.removeProperty("--pk-light");
    document.body.classList.remove("pk-full");
    root = null; code = ""; g = null; view = null;
  }
  function accept(gm) {
    const prevTurn = g?.poker?.me?.my_turn;
    g = gm; got = performance.now();
    if (!g.poker) return;
    const me = g.poker.me || {};
    if (me.my_turn && !prevTurn) { armUntil = turnArm = performance.now() + 350; raise = null; }
    if (!me.my_turn) { raise = null; if (confirm?.mine) confirm = null; }
    if (g.poker.street !== "discard" || me.discard?.done) pick = null;
    if (me.ahead_dropped) flash(me.ahead_dropped);
    if (me.ahead_done && window.PokerFx?.once("ad:" + me.ahead_done.n)) pop("✓ Joué pour toi, comme prévu");
    // Le didacticiel ne reste jamais ouvert à mon tour : il reprendra au prochain moment calme.
    if (sheetOpen === "decor" && me.my_turn && !prevTurn) closeSheet();
    if (sheetOpen === "tuto" && me.my_turn) { tutoResume = tuto.deck.slice(tuto.i); closeSheet(); }
    window.PokerFx ? window.PokerFx.accept(g) : draw(g.poker);
    controls();
    // Les valeurs des feuilles de réglages suivent le serveur, sur place ; le choix de table se ferme au lancement.
    if (["tables", "perso"].includes(sheetOpen) && g.phase !== "lobby") closeSheet();
    else if (["tables", "perso", "info", "settings"].includes(sheetOpen)) openSheet(sheetOpen);
    if (g.phase !== "end") endSeen = 0;
    maybeTuto();
  }

  // ── Mise en page : taille du tapis plafonnée (stade bas et large), positions des sièges ────────────────────
  function layout() {
    if (!root || !g?.poker) return;
    const t = root.querySelector(".pk-table"), felt = root.querySelector(".pk-felt");
    const W = t.clientWidth, H = t.clientHeight, side = W >= 600 ? 30 : 14, fw = W - 2 * side;
    // Écran haut : le tapis prend la hauteur libre (jusqu'à 1,3 × sa largeur) au lieu de laisser une bande vide au-dessus.
    const top = W >= 2400 ? 56 : W >= 1000 ? 34 : 24, fh = Math.max(120, Math.min(H - top, Math.max(HEIGHT_K(g.poker.table.size), g.poker.table.size >= 7 ? 1.6 : 1.3) * fw));  // 7 à 9 places : sièges moins serrés
    const y = Math.max(top, H - fh);
    felt.style.top = y + "px"; felt.style.height = fh + "px";
    t.style.setProperty("--felt-y", y + "px"); t.style.setProperty("--felt-h", fh + "px");
    fitBets();
    window.PokerFx?.layout();
  }

  const bottomSeat = (p) => (p.me?.seat ?? 0);
  function slots(p) {
    const n = p.table.size, b = bottomSeat(p), pos = LAYOUT[n - 1] || LAYOUT[8];
    return pos.map((xy, i) => ({ seat: (b + 1 + i) % n, x: xy[0], y: xy[1] }));
  }
  const sideOf = (x, y, crowd) => (x < 15 ? (crowd && y > 40 && y < 62 ? "lb" : "l") : x > 85 ? (crowd && y > 40 && y < 62 ? "rb" : "r") : "t");
  // Classes et délai d'un effet de la scène (palier du verdict) sur une carte, lus dans la vue retenue.
  const fxOf = (c) => { const id = card(c).id, d = view?.fxd?.[id]; return [view?.fx?.[id] || "", d != null ? `style="--d:${d}ms"` : ""]; };
  const v5 = (c) => !!view?.win?.length && !!view?.five?.includes(card(c).id);

  // ── Dessin de la scène retenue (appelé par PokerFx à chaque événement joué) ──────────────────────────────
  function draw(v) {
    if (!root || !g?.poker) return;
    view = v;
    const p = g.poker, n = p.table.size, crowd = n >= 7;
    root.classList.toggle("pk-crowd", crowd);
    root.classList.toggle("pk-playing", g.phase === "play");
    const sl = slots(p);
    const seatsL = root.querySelector(".pk-seats"), betsL = root.querySelector(".pk-bets");
    if (lastSize !== n || lastBottom !== bottomSeat(p)) {
      lastSize = n; lastBottom = bottomSeat(p);
      seatsL.innerHTML = sl.map((s) => `<div class="pk-seat pk-${sideOf(s.x, s.y, crowd)[0]}" data-seat="${s.seat}" style="--seat-hue:${(s.seat * 137 + 164) % 360};left:${s.x}%;top:${s.y}%"></div>`).join("");
      // Mise sur un anneau intérieur, dans l'axe du siège : devant son joueur, jamais sur la mise du voisin. À 7 places et
      // plus, les places du milieu des côtés sont à hauteur du tableau : leur mise passe au-dessus de leur avatar, ses
      // jetons à côté d'elle (data-side), jamais vers le tableau.
      // Celles du haut des côtés descendent un peu : leur mise ne couvre pas « ⏳ 12 s » sous leur prénom.
      const side = (s) => crowd && (s.x < 15 || s.x > 85), mid = (s) => side(s) && s.y >= 38 && s.y <= 62;
      betsL.innerHTML = sl.map((s) => `<div class="pk-bet pk-num" data-bet="${s.seat}" ${mid(s) ? `data-side="${s.x < 50 ? -1 : 1}"` : ""} style="left:${50 + (s.x - 50) * (mid(s) ? 0.8 : Math.abs(s.x - 50) > 35 ? 0.55 : 0.72)}%;top:${mid(s) ? `calc(${s.y}% - var(--av) / 2 - 14px)` : `${53 + (s.y - 53) * (side(s) && s.y < 38 ? 0.45 : 0.55)}%`}"></div>`).join("")
        + `<div class="pk-bet pk-num s-me" data-bet="${bottomSeat(p)}" style="left:50%;top:80%"></div>`;
      seatEls = [...seatsL.children]; betEls = [...betsL.children];
      layout();
    }
    const turnSeat = v.win?.length || v.hand_no !== p.hand_no ? null : p.turn?.seat, sd = !!v.win?.length && !!v.five?.length;
    seatEls.forEach((el) => {
      const i = +el.dataset.seat, s = v.seats[i] || { empty: true }, live = p.seats[i] || {};
      if (el._empty && !s.empty) el._takenAt = performance.now();  // place prise sous les yeux (voir « who »)
      el._empty = !!s.empty;
      set(el, seatHtml(s, live, i, turnSeat), "html");
      el.className = `pk-seat pk-${el.className.match(/pk-([lrt])\b/)[1]} ${s.empty ? "pk-empty" : ""} ${s.folded ? "pk-folded" : ""} ${live.away ? "pk-away" : ""} ${live.online === false && !live.away ? "pk-off" : ""} ${turnSeat === i ? "pk-turn" : ""} ${v.win?.includes(i) ? "pk-win" : sd && s.shown?.length ? "pk-lose" : ""} ${v.lead?.includes(i) ? "pk-lead" : ""} ${v.out?.includes(i) ? "pk-out" : ""}`;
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
    $r(".pk-board").classList.toggle("pk-sd", sd);
    set($r(".pk-board"), [0, 1, 2, 3, 4].map((k) => {
      if (!board[k]) return `<span class="pk-card pk-slot" aria-hidden="true"></span>`;
      const [fx, st] = fxOf(board[k]), id = card(board[k]).id;
      return cardHtml(board[k], `${v.five?.includes(id) && sd ? "pk-five" : ""} ${v.fresh?.includes(id) ? "pk-in" : ""} ${fx}`, st);
    }).join(""), "html");
    set($r(".pk-line"), lineHtml(v), "html");
    drawMe(v);
    fitBets();
    // Dès la dernière carte retournée, rendre les commandes sans attendre le prochain tick.
    if (lagShown && !sceneLag(p)) tick();
    else updateBanner(p);
  }
  // Une mise et sa pile (posée côté centre, ancre « bet » de poker-fx) ne couvrent jamais le tableau ni le pot : si
  // elles les touchent, elles reculent vers leur joueur.
  function fitBets() {
    const f = $r(".pk-felt").getBoundingClientRect(), cy = f.top + f.height / 2;
    const zones = [".pk-board", ".pk-pot"].map((q) => $r(q).getBoundingClientRect()).filter((z) => z.width > 0);
    // Une seule passe de mesure, sans réintercaler de mutations entre deux sièges.
    for (const el of betEls) el.style.translate = "";
    const offsets = betEls.map((el) => {
      // Largeur fixe (celle d'un « GB 100 ») : le décalage ne change pas quand le montant s'écrit, la pile en vol atterrit où elle reste.
      const r = el.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2, w = Math.max(r.width, 72), h = Math.max(r.height, 20);
      const up = y < cy, pile = el.dataset.side ? 0 : 36;
      let dy = 0;
      for (const z of zones) {
        const top = y - h / 2 + dy - (up ? 0 : pile), bot = y + h / 2 + dy + (up ? pile : 0);
        if (x + w / 2 > z.left && x - w / 2 < z.right && bot > z.top && top < z.bottom) dy += up ? z.top - bot : z.bottom - top;
      }
      return Math.round(dy);
    });
    offsets.forEach((dy, i) => { if (dy) betEls[i].style.translate = `0 ${dy}px`; });
  }
  function set(el, val, how) {
    if (!el) return;
    if (how === "html") { if (el._pk !== val) { morph(el, val); el._pk = val; } }
    else if (el.textContent !== val) el.textContent = val;
  }
  function seatHtml(s, live, i, turnSeat) {
    const p = g.poker;
    if (s.empty) {
      // Place proposée à la liste d'attente (30 s) : gardée pour elle, jamais un ＋ que le serveur refuserait.
      const can = !s.offered && (p.me?.can_sit || (p.me?.seat != null && (p.street === "between" || p.street === "idle")) || botSeat());
      return `<button type="button" class="pk-av" data-pk="sit" data-seat="${i}" ${can ? "" : "disabled"} aria-label="${s.offered ? "Place gardée pour la liste d'attente" : `Place libre${can ? " : s'asseoir" : ""}`}">${s.offered ? "⏳" : "＋"}${p.button === i ? `<span class="pk-dealer pk-dead">D</span>` : ""}</button><span class="pk-nm">${s.offered ? "Gardée" : can ? "S'asseoir" : "Libre"}</span>`;
    }
    const v = view, name = s.name || "?", initial = esc([...name][0]?.toUpperCase() || "?");
    const turn = turnSeat === i && p.turn;
    const think = turn ? `<span class="pk-ring"></span>` : "";
    const backs = !s.folded && s.cards ? `<span class="pk-backs">${"<span></span>".repeat(Math.min(4, s.cards))}</span>` : "";
    const dealer = p.button === i ? `<span class="pk-dealer ${p.dead_button ? "pk-dead" : ""}">D</span>` : "";
    const skip = turn && p.me?.can_skip && !s.me ? `<button type="button" class="pk-skip" data-pk="skip" data-seat="${i}" aria-label="Sauter le tour de ${esc(name)} : lancer la pendule">⏭</button>` : "";
    let did = "", k = s.did?.k || "";
    // Nom entier de chaque main montrée (la phrase dit « les Rois battent les Dames » : « Brelan de Dames » doit se lire) ;
    // à 7 places et plus seulement, la place manque : les perdants ne gardent que la famille (« Double paire »).
    if (s.hand) { const won = v.win?.includes(i); did = p.table.size >= 7 && !won ? String(s.hand).split(/ (?::|aux|au|à|de|d')/)[0] : s.hand; k = "hand"; }
    else if (live.leaving) { did = "Parti"; k = "away"; }
    else if (live.away) { did = "Absent"; k = "away"; }
    else if (live.status === "busted") { did = "Éliminé"; k = "away"; }
    else if (live.status === "broke") { did = "À sec"; k = "away"; }
    else if (live.status === "wait_bb" || live.status === "wait_button") { did = "Attend sa place"; k = "away"; }
    else if (turn) { did = thinkText(p.turn); k = "think"; }
    else did = DID[k] || "";
    // Mains montrées en éventail sur l'avatar (jamais sur le voisin ni sur le tableau) ; les 5 cartes du gagnant en or.
    const cs = s.shown?.length ? (p.table.variant === "plo" && s.five ? s.shown.filter((c) => s.five.includes(card(c).id)) : s.shown) : [];
    const shown = cs.length ? `<span class="pk-shown">${cs.map((c) => { const [fx, st] = fxOf(c); return cardHtml(c, `${s.flip ? "pk-in" : ""} ${v5(c) ? "pk-five" : ""} ${fx}`, st); }).join("")}</span>` : "";
    const lead = v.lead?.includes(i) ? `<span class="pk-leadtag">En tête</span>` : "";
    const bot = g.players.some((q) => q.bot && q.pid === s.pid);  // 🤖 tête de robot à la place de l'initiale
    return `<button type="button" class="pk-av${bot ? " pk-av-bot" : ""}" data-pk="who" data-seat="${i}" aria-label="${esc(name)}${bot ? ", bot" : ""}, ${fmt(s.stack)} jetons${did ? ", " + esc(k === "think" ? "réfléchit" : did) : ""}${lead ? ", en tête" : ""}">${bot ? `<span class="pk-bot-i" aria-hidden="true">${BOT_ICON}</span>` : initial}${think}${backs}${dealer}${shown}${lead}</button>${skip}
      <span class="pk-nm">${esc(name)}</span><span class="pk-st pk-num">${fmt(s.stack)}</span><span class="pk-did k-${k}" ${k === "think" ? "data-think" : ""}>${k === "think" ? "" : nb(esc(did))}</span>`;
  }
  const secsOf = (t) => {
    if (!t) return null;
    const el = (t.secs || 0) + (performance.now() - got) / 1000;
    if (t.clock) return Math.max(0, Math.ceil(t.clock.secs_left - (performance.now() - got) / 1000));
    if (t.limit) return Math.max(0, Math.ceil(t.limit - Math.max(0, el)));
    return null;
  };
  const elapsed = (t) => Math.max(0, Math.floor((t?.secs || 0) + (performance.now() - got) / 1000));
  // Sans temps limite, l'anneau se vide doucement en 30 s : l'échéance du ⏭ de l'animateur.
  const thinkPct = (t) => {
    if (!t) return 100;
    if (t.clock) return Math.max(0, Math.min(100, (secsOf(t) / 30) * 100));
    if (t.limit) return Math.max(0, Math.min(100, (secsOf(t) / t.limit) * 100));
    return Math.max(0, 100 - (Math.max(0, (t.secs || 0) + (performance.now() - got) / 1000) / 30) * 100);
  };
  // À 7 places et plus, la place manque sous les sièges du bas : « ⏳ 12 s ».
  const thinkText = (t) => (t?.clock ? `⏱ ${secsOf(t)} s` : `${g.poker.table.size >= 7 ? "⏳" : "Réfléchit ·"} ${t?.limit ? secsOf(t) : elapsed(t)} s`);
  const nameAt = (i) => g.poker.seats[i]?.name || "?";
  // Résultat d'une main : le nom de qui était assis PENDANT la main (la place a pu être vidée ou reprise depuis).
  const wonBy = (i) => window.PokerFx?.nameOf?.(i) || nameAt(i);
  function lineHtml(v) {
    const p = g.poker;
    if (v.say) return nb(esc(v.say));  // pendant le verdict (« Brelan contre brelan : … ») ou pot par pot
    if (v.results) return nb(esc(phrase(v.results) + (v.tail ? " " + v.tail : "")));  // la scène garde le résultat jusqu'à la main suivante À L'ÉCRAN
    if (v.tail) return nb(esc(v.tail));
    if (v.notice) { const b = back(p); return b ? nb(esc(b)) + backLeft(p) : nb(esc(v.notice)); }
    return { preflop: "Préflop", flop: "Flop", turn: "Turn", river: "River", discard: "Jette une carte", showdown: "Abattage" }[v.street || p.street] || "";
  }
  // Tournoi en attente d'un 2e joueur : qui peut encore revenir (le serveur attend sa re-entrée avant de finir).
  const back = (p) => { if (p.table.format === "libre" || p.street !== "idle") return "";
    const xs = p.seats.map((x, i) => (x.status === "broke" && i !== p.me?.seat ? x.name : null)).filter(Boolean);
    const mine = p.me?.seat != null && p.seats[p.me.seat]?.status === "broke";
    if (!xs.length) return mine ? "En attente : tu peux revenir dans le tournoi" : "";
    return `En attente : ${xs.join(", ")}${mine ? " et toi" : ""} ${mine || xs.length > 1 ? "pouvez" : "peut"} revenir dans le tournoi`; };
  // Combien de temps il reste pour revenir : le serveur garde la re-entrée NEXT_AFTER + OFFER_SECS (1,5 + 30 s,
  // app/poker.py) après la fin de la main où le joueur a sauté, c'est-à-dire après son dernier pot ramassé (« award »).
  const REENTRY_SECS = 31.5;
  const backLeft = (p) => {
    const e = [...(p.log || [])].reverse().find((x) => x.k === "award"), left = e ? REENTRY_SECS - e.age : 0;
    if (!(left > 0)) return ".";
    const until = Math.round(got + left * 1000);
    return ` · encore <span class="pk-left" data-left="${until}">${Math.max(0, Math.ceil((until - performance.now()) / 1000))}</span>\u00a0s`; };
  // Tournoi qui continue de jouer : le serveur garde la re-entrée jusqu'à la fin de la main qui suit celle où l'on a sauté
  // (_new_hand, app/poker.py), ou jusqu'à la prochaine donne si elle ferme l'inscription tardive (dernier niveau, plus
  // aucune main dans le niveau). Table à l'arrêt : le compte à rebours de backLeft.
  function backUntil(p) {
    if (p.street === "idle") return "";
    const deal = [...(p.log || [])].reverse().find((e) => e.k === "deal"), dealt = !!deal?.order?.includes(p.me?.seat);
    const lv = p.table.level, closing = p.table.late_levels != null && lv && lv.n >= p.table.late_levels && lv.hands_left === 0;
    if (p.street === "between") return dealt && !closing ? "pendant encore une main" : "avant la prochaine donne";
    return dealt ? "" : "jusqu'à la fin de cette main";
  }
  // Phrase de l'abattage (§ 15.5), composée depuis results ; prénoms des données structurées, échappés au dessin.
  // « Paire d'As » → « une paire d'As » ; « Hauteur Roi » → « la carte la plus haute (Roi) ».
  const handWords = (l) => {
    l = String(l || ""); const w = l.split(/[\s']/)[0], low = l.charAt(0).toLowerCase() + l.slice(1);
    if (w === "Hauteur") return `la carte la plus haute (${l.slice(8)})`;
    return ["Paire", "Double", "Quinte", "Couleur"].includes(w) ? "une " + low : ["Brelan", "Full", "Carré"].includes(w) ? "un " + low : l;
  };
  // Deux brelans (le full fait de deux brelans) : dit aussi dans la phrase qui reste jusqu'à la main suivante.
  const two = (r, seat) => ((r.shown || []).find((x) => x.seat === seat)?.trips2 || (r.pots || []).some((pot) => (pot.winners || []).some((w) => w.seat === seat && w.trips2)) ? " (deux brelans)" : "");
  function phrase(r) {
    const mine = g.poker.me?.seat;
    if (r.uncontested) { const w = r.pots?.[0]?.winners?.[0]; return w ? `Tout le monde s'est couché : ${w.seat === mine ? "tu ramasses" : wonBy(w.seat) + " ramasse"} le pot.` : ""; }
    let won = false;
    // Plusieurs pots au même gagnant : une seule phrase courte (en 390, deux phrases débordaient sur les sièges).
    const solo = (r.pots || []).map((pot) => (pot.winners || []).length === 1 ? pot.winners[0].seat : null);
    if (r.pots?.length > 1 && solo[0] != null && solo.every((x) => x === solo[0])) {
      const w0 = r.pots[0].winners[0], lab = handWords(w0.label) + two(r, w0.seat), total = r.pots.reduce((a, pot) => a + (pot.winners[0].amount || 0), 0);
      if (w0.seat === mine) return `Tu ramasses ${fmt(total)} jetons (tous les pots) avec ${lab} !`;
      const my = mine != null && (r.shown || []).find((x) => x.seat === mine);
      return `${wonBy(w0.seat)} gagne tous les pots avec ${lab}.${my?.label ? ` Toi : ${handWords(my.label)}.` : ""}`;
    }
    const parts = (r.pots || []).map((pot) => {
      const ws = pot.winners || [], lab = handWords(ws[0]?.label) + (ws.length === 1 ? two(r, ws[0].seat) : "");
      const head = r.pots.length > 1 ? (pot.id === 0 ? "Pot principal : " : "Pot annexe : ") : "";
      if (ws.some((w) => w.seat === mine)) won = true;
      if (ws.length > 1) {
        const meIn = ws.some((w) => w.seat === mine), names = ws.filter((w) => w.seat !== mine).map((w) => wonBy(w.seat));
        if (meIn) names.push("toi");
        const list = names.length > 1 ? names.slice(0, -1).join(", ") + " et " + names[names.length - 1] : names[0];
        return `${head}Égalité : ${list} ${meIn ? "partagez" : "partagent"} (${lab}).`;
      }
      const w = ws[0]; if (!w) return "";
      return w.seat === mine ? `${head}Tu ramasses ${fmt(w.amount)} jetons avec ${lab} !` : `${head}${wonBy(w.seat)} gagne avec ${lab}.`;
    });
    // Pourquoi la main gagnante gagne, gardé jusqu'à la main suivante (le verdict ne dure qu'un instant). Même famille
    // (« Paire contre paire : la carte d'à côté départage, Roi contre Dame. ») : la raison remplace « Toi : … » ; familles
    // différentes : ma main suffit (« Toi : une paire d'As. »).
    const my = !won && mine != null && (r.shown || []).find((x) => x.seat === mine);
    const why = r.pots?.length === 1 && (r.pots[0].winners || []).length === 1 ? r.pots[0].why : null;
    const same = why && (why.by === "rank" || why.by === "kicker");
    if (same) {  // « Les Dames battent les 9. », « La carte d'à côté départage, Roi contre Dame. » (la famille est déjà dite)
      const full = window.PokerFx?.whyText?.(why, window.PokerFx?.catOf?.(r.pots[0].winners[0].label)) || "", k = full.indexOf(" : ");
      const tail = k >= 0 ? full.slice(k + 3) : full;
      parts.push(tail.charAt(0).toUpperCase() + tail.slice(1));
    }
    else if (my?.label) parts.push(`Toi : ${handWords(my.label)}.`);
    return parts.filter(Boolean).join(" ");
  }
  function drawMe(v) {
    const p = g.poker, b = bottomSeat(p), s = v.seats[b] || {}, me = p.me || {}, mine = me.seat != null;
    const who = $r(".pk-who");
    who.classList.toggle("pk-spec", !mine);
    who.classList.toggle("pk-turn", mine ? myTurn(p, me) : p.to_act === b && !v.win?.length);
    who.classList.toggle("pk-lead", !!v.lead?.includes(b));
    who.classList.toggle("pk-win", !!v.win?.includes(b));
    set(who.querySelector(".pk-nm"), mine ? `Toi · ${s.name || ""}` : s.empty ? "Spectateur" : s.name || "");
    set(who.querySelector(".pk-st"), s.empty ? "" : fmt(s.stack));
    who.querySelector(".pk-dealer").hidden = !(mine && p.button === b);
    who.querySelector(".pk-leadme").hidden = !v.lead?.includes(b);
    const hole = $r(".pk-hole");
    const cards = mine ? (v.hole || []) : [];
    // Pineapple : mes 3 cartes deviennent touchables, je choisis celle à jeter (SPEC-v3 § 4.2).
    const disc = mine && p.street === "discard" && me.discard && !me.discard.done && cards.length >= 3;
    hole.classList.toggle("pk-picking", !!disc);
    // assis : la place de 2 cartes est gardée, la table ne saute pas quand elles arrivent (Omaha : 4 petites cartes, moins hautes)
    hole.classList.toggle("pk-held", mine && p.table.variant !== "plo");
    const sugg = p.table.help === "all" ? me.discard?.suggested : null;
    set(hole, cards.map((c) => {
      const id = card(c).id, [fx, st] = fxOf(c);
      if (disc) {
        const cc = card(c);
        return `<button type="button" class="pk-card pk-pick ${cc.red ? "pk-red" : ""} ${pick === id ? "pk-sel" : ""}" data-pk="pick" data-card="${esc(id)}" aria-pressed="${pick === id}" aria-label="${esc(cc.label)}${sugg === id ? ", conseillé" : ""}">${face(cc)}${sugg === id ? `<em class="pk-sugg" aria-hidden="true">Conseillé</em>` : ""}</button>`;
      }
      const lit = v.five?.includes(id), sd = !!v.win?.length && !!v.five?.length;  // verdict : ce qui ne compte pas s'éteint
      return cardHtml(c, `${lit ? "pk-five" : sd ? "pk-dim" : ""} ${v.holeFresh ? "pk-in" : ""} ${thrown === id ? "pk-gone" : ""} ${fx}`, st);
    }).join("") || (!mine && s.cards && !s.folded ? cardHtml(null) + cardHtml(null) : "")
      // Spectateur : la place du bas n'est pas dessinée autour du tapis, elle se prend ici (sinon aucun ＋ pour elle).
      || (!mine && s.empty && !s.offered && me.can_sit ? `<span class="pk-sitme"><button type="button" class="pk-av" data-pk="sit" data-seat="${b}" aria-label="Place libre : s'asseoir">＋</button><span class="pk-nm">S'asseoir</span></span>` : ""), "html");
    hole.classList.toggle("pk-four", cards.length >= 3);
    hole.classList.toggle("pk-down", !!(mine && s.folded));
    // « · à tous » est déjà dans le nom donné par le serveur : l'écran le met seulement en retrait (jamais deux fois)
    // « Double paire », « Quinte flush » jamais coupés en deux sur la ligne de droite.
    const glue = (t) => t.replace(/^(Double|Quinte) /, "$1\u00a0");
    const made = v.made, lab = made ? nb(made.board_only ? `${glue(esc(made.label.replace(/ · à tous$/, "")))} <em>· à tous</em>` : glue(esc(made.label))) : "";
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
  // Décompte recalculé à chaque tick ; seulement une fois le pot ramassé à l'écran, et sans remplacer le résultat.
  const nextIn = (p) => (p.next_in != null && p.street === "between" && !window.PokerFx?.busy ? Math.max(0, Math.ceil(p.next_in - (performance.now() - got) / 1000)) : null);
  // La scène rejoue les coups avec du retard : tant que les cartes du serveur ne sont pas retournées à l'écran (ou que
  // le pot n'est pas donné), ni « À toi de jouer » ni « Main terminée ». Plafond : 4 s pendant les rues ; à l'abattage,
  // la chorégraphie annoncée par le serveur (tempo.ms) + 1 s. Jamais de boutons cachés pour toujours.
  let lagKey = "", lagSince = 0;
  const ids = (h) => (h || []).map((c) => card(c).id).join();
  function sceneLag(p) {
    const fx = window.PokerFx, v = fx?.view;
    if (!fx || !v || !fx.busy) return false;
    const behind = (v.board?.length || 0) < (p.board?.length || 0) || (p.street === "between" && !!p.results && !v.results) || (v.hand_no != null && p.hand_no !== v.hand_no)
      || (p.me?.seat != null && !!p.me.hole?.length && ids(v.hole) !== ids(p.me.hole));  // mes cartes pas encore données à l'écran
    if (!behind) return false;
    const key = `${p.hand_no}:${p.board?.length || 0}:${p.street}`;
    if (key !== lagKey) { lagKey = key; lagSince = performance.now(); }
    const cap = p.street === "between" && p.results ? (p.results.tempo?.ms ?? 11000) + 1000 : 4000;
    return performance.now() - lagSince < cap;
  }
  const myTurn = (p, me) => !!me.my_turn && !sceneLag(p);
  // Le serveur peut avoir fini la main avant la river à l'écran. Seule la scène
  // peut dévoiler les gagnants, d'abord pot par pot, puis pour toute la main.
  function payouts(v) {
    const totals = new Map();
    for (const pot of v.results?.pots || []) {
      for (const w of pot.winners || []) totals.set(w.seat, (totals.get(w.seat) || 0) + w.amount);
    }
    return totals;
  }
  function updateBanner(p) {
    const el = $r(".pk-banner"), me = p.me || {}, v = view;
    const winners = v?.win || [];
    const result = winners.length > 0;
    el.classList.toggle("pk-result", result);
    el.classList.toggle("pk-mine", !result && myTurn(p, me));
    el.classList.toggle("pk-watching", !result && !me.my_turn && p.to_act != null);
    if (!result) {
      if (p.to_act != null && !me.my_turn && el.dataset.actor !== String(p.to_act)) live(`Au tour de ${nameAt(p.to_act)}`);
      if (el.dataset.actor !== String(p.to_act)) el.dataset.actor = String(p.to_act);
      set(el, bannerHtml(p, me), "html");
      return;
    }
    delete el.dataset.actor;
    const totals = payouts(v), i = winners[0], mine = i === me.seat;
    if (winners.length > 1) {
      const shared = !v.results || v.results.pots.every(pot => pot.winners.length === winners.length);
      const names = winners.map(j => j === me.seat ? "Toi" : wonBy(j)).join(" · ");
      set(el, `<b>♛ ${shared ? "Pot partagé" : "Pots attribués"}</b><span>${esc(names)}</span>`, "html");
      return;
    }
    const prize = totals.has(i) ? `<strong>${fmt(totals.get(i))} jetons</strong>` : "";
    set(el, `<b>♛</b><span>${mine ? "Tu" : esc(wonBy(i))}</span><b>${mine ? "gagnes" : "gagne"}</b>${prize}`, "html");
  }
  function bannerHtml(p, me) {
    if (me.my_turn && sceneLag(p)) return `<span>Les cartes arrivent…</span>`;
    if (me.my_turn) {
      const left = secsOf(p.turn);
      return `<span class="pk-bell" aria-hidden="true">🔔</span><span>À toi de jouer <small>· ${me.to_call ? `${fmt(me.to_call)} à suivre` : "Parole"}</small></span>${left != null ? `<b class="pk-seconds">${left} s</b>` : ""}`;
    }
    if (g.phase === "lobby") return `<span>${g.is_host ? "Choisis ta table, puis lance-la" : "Salle d'attente · touche une place"}</span>`;
    if (g.phase === "end") return `<span>Partie terminée</span>`;
    if (p.street === "discard") return `<span>Chacun jette une carte</span>`;
    if (p.to_act != null) {
      const left = secsOf(p.turn);
      return `<b>Au tour de</b><span>${esc(nameAt(p.to_act))}</span>${left != null ? `<small>${left} s</small>` : ""}`;
    }
    if (p.street === "between" && sceneLag(p)) return "<span>Fin de la main…</span>";
    const n = nextIn(p);
    return n ? `<span>Prochaine main dans ${n} s</span>` : p.street === "between" && p.notice ? `<span>${esc(p.notice)}</span>` : `<span>Main ${p.hand_no || ""}</span>`;
  }

  // ── Résumé et réglages (SPEC-v3 §§ 2, 3, 7) ─────────────────────────────────────────────────────────────
  const vshort = (t) => (t.variant === "plo" ? "Omaha" : t.variant === "pine" ? (t.discard_at === "preflop" ? "Pineapple" : "Crazy Pineapple") : "Hold'em");
  const isFL = (t) => t.structure === "fl" || !!t.limit;
  function summary(t, phase = g.phase) {
    const v = vshort(t), b = `${t.blinds.sb}/${t.blinds.bb}`;
    if (t.format === "libre") return isFL(t) ? `${v} · Limite fixe · ${b}` : `${v} · ${b} · Partie libre`;
    return phase === "lobby" || !t.level ? `${v} · ${FORMATS[t.format]} · départ ${b}` : `${v} · ${FORMATS[t.format]} · niveau ${t.level.n} · ${t.level.sb}/${t.level.bb}`;
  }
  const S7 = { format: "libre", variant: "nlhe", structure: "nl", discard_at: "flop", blinds: "5/10", start_stack: 1000, speed: "normal", rebuy_max: 3 };
  const PRESETS = [
    { id: "decouverte", sym: "♠", name: "Découverte", tag: "Pour débuter", txt: "Prends ton temps. Les aides sont actives et les mains encore en jeu sont montrées à l’abattage.", s: { ...S7, think: 0, bank: 0, help: "all", open_showdown: true, random_seats: false } },
    { id: "classique", sym: "♣", name: "Classique", tag: "Pour les habitués", txt: "1 000 jetons, 30 s pour jouer, sans conseil.", s: { ...S7, think: 30, bank: 60, help: "name", open_showdown: false, random_seats: false } },
    { id: "tournoi", sym: "♛", name: "Tournoi de la soirée", tag: "Pour les habitués", txt: "Les blindes montent, le dernier qui a des jetons gagne. Sans conseil.", s: { format: "tournoi", variant: "nlhe", structure: "nl", discard_at: "flop", start_stack: 1500, speed: "normal", rebuy_max: 1, think: 45, bank: 60, help: "name", open_showdown: false, random_seats: true } },
    { id: "eclair", sym: "ϟ", name: "Éclair", tag: "Pour les habitués", txt: "De 2 à 6 joueurs, 500 jetons chacun. Les blindes montent à chaque tour de table.", s: { format: "eclair", variant: "nlhe", structure: "nl", discard_at: "flop", start_stack: 500, speed: "fast", rebuy_max: 0, think: 30, bank: 30, help: "name", open_showdown: false, random_seats: true } },
    { id: "sprint", sym: "➌", name: "Sprint à 3", tag: "Pour les habitués", txt: "Exactement 3 joueurs au départ. 500 jetons chacun, 15 s par décision et des blindes qui montent toutes les 2 min.", s: { format: "sprint", variant: "nlhe", structure: "nl", discard_at: "flop", start_stack: 500, speed: "fast", rebuy_max: 0, think: 15, bank: 15, help: "name", open_showdown: false, random_seats: true } },
    { id: "omaha", sym: "♦", name: "Omaha", txt: "4 cartes en main, tu en joues exactement 2. Pour ceux qui connaissent le Hold'em.", s: { ...S7, variant: "plo", structure: "pl", think: 0, bank: 0, help: "all", open_showdown: true, random_seats: false } },
    { id: "pine", sym: "♥", name: "Crazy Pineapple", txt: "3 cartes en main, tu en jettes une après le flop.", s: { ...S7, variant: "pine", think: 0, bank: 0, help: "all", open_showdown: true, random_seats: false } },
    { id: "fl", sym: "≡", name: "Limite fixe", txt: "Les mises ont une taille fixe : pas de tapis d'un coup.", s: { ...S7, structure: "fl", think: 0, bank: 0, help: "all", open_showdown: true, random_seats: false } },
  ];
  const seatedCount = () => g.poker.seats.filter((x) => !x.empty).length;
  // Le serveur calcule la taille et les valeurs effectives à partir des places occupées.
  const presetSend = (P) => ({ preset: ({ pine: "crazy_pineapple", fl: "limite_fixe" })[P.id] || P.id });
  const tval = (t, k) => (k === "blinds" ? `${t.blinds.sb}/${t.blinds.bb}` : k === "discard_at" ? (t.variant === "pine" ? t.discard_at : "flop")
    : k === "speed" ? t.speed ?? "normal" : k === "help" ? t.help_next || t.help : t[k]);
  function checkedPreset(t) {
    const exact = t.entry === "post" && t.confirm_allin && t.burn && PRESETS.find((P) => Object.entries(P.s).every(([k, val]) => tval(t, k) === val));
    if (exact) return { P: exact, modified: false };
    const fam = PRESETS.filter((P) => ["format", "variant", "structure"].every((k) => tval(t, k) === P.s[k]) && (t.variant !== "pine" || tval(t, "discard_at") === P.s.discard_at));
    if (!fam.length) return { P: null, modified: true };
    return { P: fam.length > 1 ? fam.find((P) => P.s.help === (tval(t, "help") === "all" ? "all" : "name")) || fam[0] : fam[0], modified: true };
  }
  function digits(t) {
    const out = [vshort(t)];
    if (isFL(t)) out.push("limite fixe");
    out.push(t.format === "libre" ? `blindes ${t.blinds.sb}/${t.blinds.bb}` : `départ ${t.blinds.sb}/${t.blinds.bb}`);
    out.push(`${fmt(t.start_stack)} jetons`);
    if (t.format === "libre") out.push(t.think ? `${t.think} s pour jouer` : "temps libre", t.rebuy_max ? `${t.rebuy_max} recharge${t.rebuy_max > 1 ? "s" : ""}` : "sans recharge");
    else out.push(t.think ? `${t.think} s pour jouer` : "temps libre");
    return out.join(" · ");
  }
  const thinkOpts = (t) => [...(t.format === "libre" ? [[0, "Libre"]] : t.format === "sprint" ? [[15, "15 s"]] : []), [20, "20 s"], [30, "30 s"], [45, "45 s"], [60, "60 s"]];
  const bankOpts = (t) => [[0, "Aucune"], ...(t.format === "sprint" ? [[15, "15 s"]] : []), [30, "30 s"], [60, "1 min"], [120, "2 min"]];
  const SPEEDTXT = { fast: "Les blindes montent à chaque tour de table.", normal: "Les blindes montent tous les 1,5 tour de table.", long: "Les blindes montent tous les 2 tours de table." };
  const speedTxt = (t) => (t.format === "sprint" ? "Les blindes montent toutes les 2 minutes de jeu." : SPEEDTXT[t.speed || "normal"]);
  // Sprint à 3 : secondes avant la montée des blindes (figées pendant la pause ; la montée attend la fin de la main).
  // En minutes : le texte est dessiné une fois (menu, feuille), des secondes y resteraient figées.
  const lvlIn = (t, paused) => { const n = Math.max(0, t.level.secs_left - (paused ? 0 : (performance.now() - got) / 1000));
    return n >= 60 ? `dans ${Math.ceil(n / 60)} min` : "dans moins d'1 min"; };
  const bankTxt = (b) => (b >= 60 ? `${b / 60} min` : `${b} s`);
  // Une ligne de réglage : segmenté (44 px), interrupteur, pas à pas ou ligne fixe. `pend` : valeur prise à la prochaine main.
  const errFor = (k) => (setErr?.k === k ? `<p class="pk-err" role="alert">${esc(setErr.text)}</p>` : "");
  const pendTag = (on) => (on ? `<em class="pk-next"><i aria-hidden="true"></i>à la prochaine main</em>` : "");
  function seg(k, label, opts, cur, note = "", pend = false) {
    return `<div class="pk-grow"><div class="pk-lab"><span>${label}</span>${pendTag(pend)}</div>
      <div class="pk-seg" role="radiogroup" aria-label="${esc(label)}">${opts.map(([val, l, sub]) => `<button type="button" role="radio" data-pk="set" data-k="${k}" data-v="${val}" aria-checked="${String(cur) === String(val)}" ${k === "format" && seatedCount() > (CAP[val] || 9) ? "disabled" : ""}>${l}${sub ? `<small>${sub}</small>` : ""}</button>`).join("")}</div>
      ${errFor(k)}${note ? `<p class="pk-foot">${note}</p>` : ""}</div>`;
  }
  function toggle(k, label, cur, note = "", pend = false) {
    return `<div class="pk-grow pk-line2"><span class="pk-lab"><span>${label}</span>${pendTag(pend)}${note ? `<small>${note}</small>` : ""}</span>
      <button type="button" class="pk-sw" role="switch" aria-checked="${!!cur}" aria-label="${esc(label)}" data-pk="set" data-k="${k}" data-v="${!cur}"></button></div>${errFor(k)}`;
  }
  function stepper(t, cur, pend) {
    if (t.format === "sprint") return fixed("Places", "3", "Exactement 3 joueurs assis au départ. Après une élimination, les deux derniers continuent en duel.");
    const seated = seatedCount(), max = CAP[t.format] || 9, lo = Math.max(2, seated);
    const why = cur <= lo && seated >= 2 ? `${seated} joueurs assis` : cur >= max && CAP[t.format] ? `${max} places au plus en ${FORMATS[t.format]}` : "";
    return `<div class="pk-grow pk-line2"><span class="pk-lab"><span>Places</span>${pendTag(pend)}${why ? `<small>${why}</small>` : ""}</span>
      <span class="pk-step"><button type="button" data-pk="set" data-k="size" data-v="${cur - 1}" ${cur <= lo ? "disabled" : ""} aria-label="Une place de moins">−</button>
      <b class="pk-num" aria-live="polite">${cur}</b>
      <button type="button" data-pk="set" data-k="size" data-v="${cur + 1}" ${cur >= max ? "disabled" : ""} aria-label="Une place de plus">+</button></span></div>${errFor("size")}`;
  }
  const fixed = (label, value, note = "") => `<div class="pk-grow pk-line2"><span class="pk-lab"><span>${label}</span>${note ? `<small>${note}</small>` : ""}</span><span class="pk-val">${value}</span></div>`;
  const group = (title, body) => `<section class="pk-group"><h4>${title}</h4><div class="pk-gbox">${body}</div></section>`;
  const structTxt = (t) => `Chaque mise a une taille fixe : ${fmt(t.limit?.small ?? t.blinds.bb)} puis ${fmt(t.limit?.big ?? 2 * t.blinds.bb)}. 4 mises au plus par tour.`;
  function persoHtml(t) {
    const libre = t.format === "libre", pine = t.variant === "pine", mult = t.start_stack / t.blinds.bb;
    const blocked = seatedCount() > 6 ? "Éclair accepte jusqu’à 6 joueurs. Sprint se joue à 3." : seatedCount() > 3 ? "Sprint indisponible au-delà de 3 joueurs." : "";
    const jeu = seg("format", "Format", [["libre", "Partie libre"], ["tournoi", "Tournoi"], ["eclair", "Éclair"], ["sprint", "Sprint à 3"]], t.format, blocked || "Changer de format réinitialise les blindes, le tapis, les recharges, le temps, les règles d’entrée et le tirage des places.")
      + seg("variant", "Variante", [["nlhe", "Hold'em"], ["plo", "Omaha"], ["pine", "Pineapple"]], t.variant)
      + (pine ? seg("discard_at", "Jeter la 3e carte", [["preflop", "Avant le flop"], ["flop", "Après le flop"]], t.discard_at, "Après le flop, c'est le Crazy Pineapple.") : "")
      + (t.variant === "plo" && t.structure === "pl" ? fixed("Mises", "Limite du pot", "La relance maximale dépend du montant du pot.")
        : seg("structure", "Mises", [["nl", "Sans limite"], ...(t.structure === "pl" || t.variant === "plo" ? [["pl", "Limite du pot"]] : []), ...(t.variant === "plo" ? [] : [["fl", "Limite fixe"]])], t.structure, isFL(t) ? structTxt(t) : ""))
      + stepper(t, t.size) + toggle("random_seats", "Places tirées au hasard", t.random_seats, "Au lancement, Party mélange les places.");
    const stackOpts = libre ? [50, 100, 200].map((m) => [m * t.blinds.bb, `${m} GB`, fmt(m * t.blinds.bb)]) : [[1000, "1 000"], [1500, "1 500"], [2000, "2 000"]];
    const jetons = (libre ? seg("blinds", "Blindes", [["5/10", "5/10"], ["10/20", "10/20"], ["25/50", "25/50"]], `${t.blinds.sb}/${t.blinds.bb}`) : fixed("Blindes", `${t.blinds.sb}/${t.blinds.bb} au départ`, "Elles montent."))
      + (CAP[t.format] ? fixed("Tapis de départ", "500 jetons") : seg("start_stack", "Tapis de départ", stackOpts, libre && ![50, 100, 200].includes(mult) ? "" : t.start_stack, libre ? "GB = grosse blinde. 100 GB, c'est de quoi voir venir." : ""))
      + (libre ? seg("rebuy_max", "Recharges", [[0, "Aucune"], [1, "1"], [3, "3"], [5, "5"]], t.rebuy_max, "Possible quand il te reste moins de la moitié du tapis de départ. Gratuit : ce sont des jetons fictifs.")
        : t.format === "tournoi" ? seg("rebuy_max", "Revenir après une élimination", [[0, "Non"], [1, "1 fois"]], t.rebuy_max, "Pendant les 3 premiers niveaux.") : fixed("Recharges", "Pas de recharge"))
      + (libre ? seg("entry", "Qui arrive en cours", [["post", "Joue tout de suite"], ["wait", "Attend la grosse blinde"]], t.entry, "Jouer tout de suite coûte une grosse blinde.") : "");
    const rythme = (t.format === "sprint" ? fixed("Montée des blindes", "Toutes les 2 min", "Seul le temps de jeu compte : la pause arrête l'horloge.")
      : !libre ? seg("speed", "Montée des blindes", [["fast", "Vive"], ["normal", "Normale"], ["long", "Douce"]], t.speed || "normal", SPEEDTXT[t.speed || "normal"]) : "")
      + seg("think", "Temps pour jouer", thinkOpts(t), t.think, libre ? "Libre : si quelqu'un réfléchit plus d'une minute, un joueur peut lancer la pendule." : "")
      + (t.think ? seg("bank", "Réserve de temps", bankOpts(t), t.bank, "Du temps en plus pour les grosses décisions. Elle regagne 5 s à chaque main.") : "");
    return group("Jeu", jeu) + group("Jetons et blindes", jetons) + group("Rythme", rythme) + group("Aides", aidesHtml(t, {}));
  }
  function aidesHtml(t, next) {
    const help = next.help ?? t.help_next ?? t.help, os = next.open_showdown ?? t.open_showdown, ca = next.confirm_allin ?? t.confirm_allin;
    return seg("help", "Aides affichées", [["all", "Toutes"], ["name", "Le nom de la main"], ["serious", "Partie sérieuse"]], help, "Les aides se basent sur tes cartes et le tableau." + (g.phase === "lobby" ? " Ici, choisir « Toutes » active aussi l’affichage des mains à l’abattage. Les autres choix le désactivent." : ""), "help" in next || !!t.help_next)
      + toggle("open_showdown", "Montrer les mains à l’abattage", os, "Seules les cartes des joueurs encore en jeu sont concernées.", "open_showdown" in next)
      + toggle("confirm_allin", "Confirmer avant un tapis", ca, "Un 2e toucher évite un tapis par erreur.", "confirm_allin" in next);
  }
  function inPlayHtml(t) {
    const next = t.next || {}, libre = t.format === "libre", val = (k) => (k in next ? next[k] : t[k]);
    const think = val("think"), bl = next.blinds ?? `${t.blinds.sb}/${t.blinds.bb}`;
    const now = (libre ? seg("blinds", "Blindes", [["5/10", "5/10"], ["10/20", "10/20"], ["25/50", "25/50"]], bl, "", "blinds" in next) : "")
      + (CAP[t.format] ? "" : stepper(t, val("size"), "size" in next))
      + seg("think", "Temps pour jouer", thinkOpts(t), think, "", "think" in next)
      + (think ? seg("bank", "Réserve de temps", bankOpts(t), val("bank"), "", "bank" in next) : "")
      + (libre ? seg("entry", "Qui arrive en cours", [["post", "Joue tout de suite"], ["wait", "Attend la grosse blinde"]], val("entry"), "", "entry" in next) : "")
      + aidesHtml(t, next);
    const rb = libre ? (t.rebuy_max ? `${t.rebuy_max}` : "Aucune") : t.format === "tournoi" ? (t.rebuy_max ? "1 fois" : "Non") : "Aucune";
    const fixedPart = (CAP[t.format] ? fixed("Places", t.size, "Inscriptions fermées après le lancement.") : "") + fixed("Variante", vshort(t)) + fixed("Format", FORMATS[t.format]) + fixed("Mises", t.structure === "pl" ? "limite du pot" : isFL(t) ? "limite fixe" : "sans limite")
      + fixed("Tapis de départ", `${fmt(t.start_stack)} jetons`) + fixed("Recharges", rb) + (!libre ? fixed("Montée des blindes", t.format === "sprint" ? "Toutes les 2 min" : { fast: "Vive", normal: "Normale", long: "Douce" }[t.speed || "normal"]) : "");
    return group("Pour la prochaine main", now) + `<section class="pk-group pk-locked"><h4>Fixé au départ</h4><div class="pk-gbox">${fixedPart}</div><p class="pk-foot">Ça se choisit avant de lancer la table.</p></section>`;
  }
  // « Cette table » : des phrases, pour tout le monde (lecture seule).
  function facts(t) {
    const out = [];
    out.push(t.variant === "plo" ? "<b>Omaha</b> : 4 cartes en main, tu en joues exactement 2 avec 3 du milieu." : t.variant === "pine"
      ? `<b>${vshort(t)}</b> : 3 cartes en main, tu en jettes une ${t.discard_at === "preflop" ? "avant" : "après"} le flop.` : "<b>Texas Hold'em</b> : 2 cartes en main, 5 au milieu.");
    if (t.structure === "pl") out.push("<b>Limite du pot</b> · La relance maximale dépend du pot après avoir suivi.");
    if (isFL(t)) out.push(`<b>Limite fixe</b> : chaque mise a une taille fixe, ${fmt(t.limit?.small ?? t.blinds.bb)} puis ${fmt(t.limit?.big ?? 2 * t.blinds.bb)}. 4 mises au plus par tour, même à deux.`);
    out.push({ libre: "<b>Partie libre</b> : tu t'assois et tu te lèves quand tu veux.", tournoi: "<b>Tournoi</b> : tout le monde part pareil, le dernier qui a des jetons gagne.", eclair: "<b>Éclair</b> : un petit tournoi à 500 jetons.", sprint: "<b>Sprint à 3</b> : un tournoi éclair à 3 joueurs, 500 jetons chacun, sans recharge. Le dernier qui a des jetons gagne." }[t.format]);
    out.push(t.format === "libre" ? `Blindes ${t.blinds.sb} et ${t.blinds.bb}. Tapis de départ : ${fmt(t.start_stack)} jetons.` : `Blindes ${t.blinds.sb} et ${t.blinds.bb}${g.phase === "lobby" ? " au départ" : " en ce moment"}. Tapis de départ : ${fmt(t.start_stack)} jetons. ${speedTxt(t)}`);
    if (t.level?.secs_left != null && g.phase === "play") out.push(`Niveau ${t.level.n} : les blindes montent ${lvlIn(t, g.paused)}, à la main qui suit.`);
    out.push(playersFact(t));
    out.push(t.format === "libre" ? (t.entry === "wait" ? "En arrivant, tu attends la grosse blinde." : "En arrivant, tu peux jouer tout de suite en payant une grosse blinde.")
      : t.format === "tournoi" ? (g.poker.registration_open === false ? "Inscriptions fermées." : "Inscription possible pendant les 3 premiers niveaux, avant la première élimination.") : "Inscriptions fermées dès la première main.");
    out.push(rebuyFact(t));
    out.push(timeFact(t));
    out.push({ all: "Toutes les aides : le nom de ta main et un conseil.", name: "Le nom de ta main s'affiche, sans conseil.", serious: "Partie sérieuse : ni nom de main ni conseil. L'ordre des mains reste sous « ? »." }[t.help] || "");
    out.push(t.open_showdown ? "À l’abattage, on voit toutes les mains encore en jeu." : "À l’abattage, une main battue peut rester cachée.");
    return out.filter(Boolean);
  }
  const rebuyFact = (t) => (t.format === "libre" ? (t.rebuy_max ? `Tu peux recharger ${t.rebuy_max === 1 ? "une fois" : `${t.rebuy_max} fois`}, quand il te reste moins de ${fmt(t.rebuy_below ?? t.start_stack / 2)}.` : "Pas de recharge.")
    : t.format === "tournoi" && t.rebuy_max ? "Éliminé pendant les 3 premiers niveaux ? Tu peux revenir une fois." : "Pas de recharge.");
  const timeFact = (t) => (t.think ? `${t.think} s pour jouer${t.bank ? `, plus une réserve de ${bankTxt(t.bank)}` : ""}.` : "Pas de limite de temps pour jouer.");
  const legal = `<p class="pk-legal">Jetons fictifs, sans valeur. Aucun argent, aucun lot. · 18 ans et plus</p>`;
  const playersFact = (t) => t.format === "sprint" ? "Exactement 3 joueurs au départ." : t.size === 2 ? "Duel à 2 joueurs." : `De 2 à ${t.size} joueurs au départ.`;
  function tablesHtml(t) {
    const { P: cur, modified } = checkedPreset(t), seated = seatedCount();
    const cardOf = (P, on, custom) => {
      const off = !!P && seated > (CAP[P.s.format] || 9);
      const name = custom ? "Personnalisée" : P.name;
      return `<button type="button" class="pk-pc" role="radio" aria-checked="${on}" ${off ? 'aria-disabled="true" disabled' : ""} data-pk="table" data-id="${custom ? "" : P.id}">
        <span class="pk-sym" aria-hidden="true">${custom ? "✎" : P.sym}</span><span class="pk-pcb"><b>${name}${P?.tag && !custom ? ` <em class="pk-tag2">${P.tag}</em>` : ""}${on && modified && !custom ? ` <em class="pk-tag2 pk-mod">Modifiée</em>` : ""}</b>
        <span class="pk-pct">${off ? `${CAP[P.s.format]} joueurs au plus à cette table : vous êtes ${seated} assis.` : on && modified ? playersFact(t) : P.txt}</span>${on ? `<span class="pk-nums">${digits(t)}</span>` : ""}</span></button>${errFor("table:" + (P?.id || ""))}`;
    };
    return `<h3 id="pkShT">Choisis ta table</h3><p class="pk-sub">Tu pourras changer le temps et les aides en cours de partie.</p>
      <button type="button" class="pk-linkb" data-pk="decor"><b>Décor</b><span>${decor.name} ›</span></button>
      <div class="pk-presets" role="radiogroup" aria-labelledby="pkShT">${PRESETS.map((P) => cardOf(P, cur === P, false)).join("")}${cur ? "" : cardOf(null, true, true)}</div>
      ${cur && modified ? `<button type="button" class="pk-linkb" data-pk="table" data-id="${cur.id}">Rétablir « ${cur.name} »</button>` : ""}
      <button type="button" class="pk-linkb pk-perso" data-pk="perso"><b>Personnaliser</b><span>Jeu, jetons, rythme, aides <span aria-hidden="true">›</span></span></button>${legal}`;
  }

  // ── Commandes (suivent le serveur tout de suite) ─────────────────────────────────────────────────────────
  function controls() {
    if (!root || !g?.poker) return;
    const p = g.poker, me = p.me || {};
    const mineTurn = myTurn(p, me), lobby = g.phase === "lobby";
    lagShown = sceneLag(p);
    if (mineTurn) GameAudio.sfx("ready");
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
  // Tout mon tapis (ce qui est devant moi compris) : seule une mise qui l'atteint est un tapis (limite fixe, pot limite).
  const allOf = (p, me) => { const s = p.seats[me.seat] || {}; return (s.stack || 0) + (s.bet || 0); };
  function actionRows(p, me) {
    const s = me.seat != null ? p.seats[me.seat] : null, t = p.table;
    if (g.phase === "lobby") {
      // Découverte et Classique ont le même résumé : le nom de la table les distingue (les autres se lisent déjà).
      const host = g.is_host, cp = checkedPreset(t), sum = (cp.P && !cp.modified && ["decouverte", "classique"].includes(cp.P.id) ? cp.P.name + " · " : "") + summary(t);
      const r1 = btn("pk-sum", host ? "tables" : "info", `${esc(sum)} <span class="pk-chev" aria-hidden="true">›</span>`, "", `aria-label="${esc(host ? `Choisis ta table : ${sum}` : `Cette table : ${sum}`)}"`);
      const r2 = host ? btn("pk-go", "start", "Lancer la table", p.lobby?.can_start ? `${p.seats.filter((x) => !x.empty && !x.away).length} présents${me.seat != null ? ` · toi place ${me.seat + 1}` : ""}` : esc(p.lobby?.why || "Il faut 2 personnes assises"), p.lobby?.can_start ? "" : "disabled")
        : me.seat == null && me.can_sit ? btn("pk-call", "sitany", "S'asseoir", "la place libre la plus proche") : state(me.seat != null ? (!p.lobby?.can_start && p.lobby?.why ? esc(p.lobby.why) : `Tu es assis · place ${me.seat + 1} · en attente du lancement`) : "En attente que la table soit lancée");
      return [r1, r2, "lobby"];
    }
    if (g.phase === "end") return [state("Partie terminée"), btn("pk-pre", "rank", "Voir le classement"), "end"];
    // Pineapple : le geste de défausse (touche une carte, puis « Jeter »).
    if (p.street === "discard" && me.discard && s && !s.folded) {
      if (me.discard.done) return [state("C'est fait. On attend les autres."), state("", "pk-quiet"), "discard"];
      const left = Math.max(0, Math.ceil(me.discard.secs_left - (performance.now() - got) / 1000));
      const c = pick && card((me.hole || []).find((x) => card(x).id === pick) || pick);
      return [state(`Jette une carte · <span data-secs>${left}</span> s`), btn(pick ? "pk-raise" : "", "discard", "Jeter", pick ? esc(`le ${c.rank === "T" ? "10" : c.rank} ${SUIT[c.suit] || ""}`) : "touche une carte", pick ? "" : "disabled"), "discard"];
    }
    if (me.my_turn && sceneLag(p)) return [state("Les cartes arrivent…"), state("", "pk-quiet"), "wait"];
    if (me.my_turn) {
      if (raise) return raiseRows(p, me);
      const call = me.call, conf = confirm?.until > performance.now() ? confirm.kind : "", fl = isFL(t), all = allOf(p, me);
      const bets = p.bets ? ` · mise ${p.bets.n} sur ${p.bets.max}` : "";
      // Confirmation : libellé court sur le bouton, l'explication prend la ligne du haut le temps de la confirmer.
      const r1 = conf === "fold" ? state("Rien à suivre : tu peux rester sans miser. Touche encore pour te coucher.", "pk-wrap")
        : conf ? state(`Touche encore pour miser tout ton tapis (${fmt(conf === "call" ? call?.amount : me.max_to)})`, "pk-wrap")
        : me.raise_why === "cap" ? state(`4 mises au plus par tour${me.to_call ? ` · ${fmt(me.to_call)} à suivre` : ""}`)
        : me.raise_why === "incomplete" ? state("Relance impossible : la relance n'est pas complète")
        : me.can_raise && !fl && (me.presets || []).length ? presetsOf(me, false).map(([x, i]) => btn("pk-pre", "preset", esc(x.label), fmt(x.to), `data-i="${i}"`)).join("") : state(`${me.to_call ? `${fmt(me.to_call)} à suivre` : "Rien à suivre"}${bets}`);
      const fold = conf === "fold" ? btn("pk-fold pk-confirm", "fold", "Sûr ?", "se coucher") : btn("pk-fold", "fold", "Se coucher");
      const mid = me.can_check ? btn("pk-call", "check", "Parole", "sans miser")
        : call ? (call.allin ? (conf === "call" ? btn("pk-confirm", "call", "Tapis ?", fmt(call.amount)) : btn("pk-call", "call", "Suivre", `tapis ${fmt(call.amount)}`)) : btn("pk-call", "call", "Suivre", fmt(call.amount))) : btn("pk-call", "check", "Parole", "", "disabled");
      const verb = p.current_bet ? "Relancer" : "Miser";
      const allinRaise = me.can_raise && me.min_to >= me.max_to && me.max_to >= all;
      const right = !me.can_raise ? btn("pk-raise", "raise", verb, me.raise_why === "cap" ? "plafond" : "", "disabled")
        : allinRaise ? (conf === "allinraise" ? btn("pk-confirm", "allinraise", "Tapis ?", fmt(me.max_to)) : btn("pk-raise", "allinraise", "Tapis", fmt(me.max_to)))
        : fl ? btn("pk-raise", "flraise", verb, `${p.current_bet ? "à " : ""}${fmt(me.min_to)}`)  // limite fixe : une seule taille, sans réglage
        : btn("pk-raise", "raise", verb, `dès ${fmt(me.min_to)}`);
      return [r1, fold + mid + right, "turn"];
    }
    const status = s ? statusLine(p, me, s) : spectatorLine(p, me);
    const clock = me.can_clock ? btn("pk-clock", "clock", "⏱ Pendule") : "";
    const ahead = s && !g.me?.away && !s.folded && !s.allin && (me.ahead_options || []).length && p.to_act != null;
    // Déjà parlé, rien à suivre : la parole ne me revient que sur une relance (« Parole » n'est plus proposé). « Parole ou
    // couché » ne peut alors plus que coucher : il le dit, et le choix tombe à la fin du tour si personne ne relance.
    const onRaise = ahead && !me.to_call && !me.ahead_options.some((o) => o.kind === "check");
    // Aides « Toutes » (Découverte) : les cases d'avance, qui ressemblent aux vrais boutons, restent repliées derrière un
    // petit lien ; un débutant ne les touche pas en croyant jouer. Rouvertes pour la partie dès qu'il les a demandées.
    if (ahead && t.help === "all" && !aheadOpen && !me.ahead) {
      return [state(status, flashing() ? "pk-flash" : "") + clock, `<button type="button" class="pk-aheadlink" data-pk="aheadopen">Choisir mon coup d'avance <span aria-hidden="true">›</span></button>`, "idle"];
    }
    const r1 = state(ahead && !flashing() && !g.me?.away && !p.turn?.clock ? (onRaise ? "Choisis d'avance · seulement si on relance" : "Choisis d'avance · joué pour toi à ton tour") : status, flashing() ? "pk-flash" : "") + clock;
    if (ahead) {
      const r2 = me.ahead_options.slice(0, 3).map((o) => {
        const on = me.ahead?.kind === o.kind;
        // « Suivre tout » s'annule s'il faudrait aller à tapis : le libellé le dit.
        const [a, b] = o.kind === "callany" ? ["Suivre tout", "sauf tapis"] : o.kind === "checkfold" && onRaise ? ["Me coucher", "si on relance"] : String(o.label).split(/ (?=\d)/);
        return `<button type="button" class="pk-b pk-ahead ${on ? "pk-on" : ""}" data-pk="ahead" data-kind="${esc(o.kind)}" data-amount="${o.amount ?? me.to_call ?? 0}" aria-pressed="${on}"><span class="pk-box" aria-hidden="true">${on ? "✓" : ""}</span><span>${esc(a)}${b ? `<small>${esc(b)}</small>` : ""}</span></button>`;
      }).join("");
      return [r1, r2, "ahead"];
    }
    const extra = [];
    if (g.me?.away) extra.push(`<button type="button" class="pk-b pk-go" data-gact="back">↩️ Je reviens</button>`);
    if (me.return_choice === "ask") extra.push(btn("pk-call", "return", "Jouer tout de suite", "en posant une grosse blinde", 'data-target="post"'), btn("", "return", "Attendre ma blinde", "", 'data-target="wait"'));
    if (me.can_show) extra.push(btn("", "show", "Montrer", "mes cartes"));
    if (me.rebuy_pending) extra.push(btn("pk-ahead pk-on", "rebuy", "Recharge à la prochaine main ✓", "", 'data-off="1"'));
    else if (me.can_rebuy && !sceneLag(p)) extra.push(p.table.format === "tournoi" ? btn("", "rebuy", "Revenir", backUntil(p) || "avec un tapis neuf") : btn("", "rebuy", "Recharger", `${me.rebuys_left} restante${me.rebuys_left > 1 ? "s" : ""}`));
    if (g.is_host && p.next_ok && !sceneLag(p)) extra.push(btn("", "next", "Donne suivante"));  // jamais après un abattage
    if (!g.me && !g.master) extra.push(`<button type="button" class="pk-b pk-go" data-gact="join">Rejoindre la partie</button>`);
    else if (!s) {
      if (me.offer) extra.push(btn("pk-go", "sitoffer", "Une place est libre : m'asseoir", `${Math.ceil(me.offer.secs_left)} s`));
      else if (me.can_sit) extra.push(btn("pk-call", "sitany", "S'asseoir", "la place libre la plus proche"));
      else if (me.can_wait) extra.push(btn("", "wait", "Liste d'attente"));
      else if (me.waitlist_rank) extra.push(btn("", "wait", "Quitter la liste d'attente", "", 'data-off="1"'));
    }
    // Laisser le verdict en haut, afficher le décompte dans la ligne libre.
    if (!extra.length && p.street === "between") return [r1, state("", "pk-quiet pk-next-in"), "idle"];
    return [r1, extra.slice(0, 3).join("") || state(s?.folded ? "Tu regardes la fin de la main" : p.street === "discard" ? "Les autres jettent une carte" : "", "pk-quiet"), "idle"];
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
    const allin = raise.to >= allOf(p, me);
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
    if (p.street === "between") {
      if (sceneLag(p)) return "La main se termine…";
      const r = view?.results;
      if (!r?.pots?.length) return "Main terminée";
      const totals = payouts(view);
      if (totals.size === 1) {
        const w = r.pots[0].winners[0];
        return r.uncontested ? "Tous les autres joueurs se sont couchés" : esc(w.label || "Main terminée");
      }
      return [...totals].map(([i, n]) => `<span class="pk-share"><span>${i === me.seat ? "Toi" : esc(wonBy(i))}</span> <b>${fmt(n)}</b></span>`).join("");
    }
    if (s.status === "wait_bb") return "Tu joues quand la grosse blinde arrive sur toi";
    if (s.status === "wait_button") return "Tu joues après le passage du bouton";
    if (s.folded) return "Couché · tu regardes la fin de la main";
    if (s.status === "broke") return p.table.format === "libre" ? "Tu n'as plus de jetons" : me.can_rebuy ? "Plus de jetons · tu peux revenir" : "Plus de jetons";  // l'échéance est écrite sur « Revenir »
    if (s.allin) return "Tapis · la main va jusqu'au bout";
    if (p.to_act != null) return me.to_call ? `${fmt(me.to_call)} à suivre pour l'instant` : "Rien à suivre pour l'instant";
    return p.street === "idle" ? "En attente de la prochaine main" : "La main continue";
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
      if (lagShown && g.poker.me?.my_turn) armUntil = turnArm = performance.now() + 350;
      return controls();
    }
    const t = g.poker.turn, ring = root.querySelector(".pk-turn .pk-ring"), th = root.querySelector(".pk-turn [data-think]");
    if (t && !g.paused && !lagShown && g.poker.me?.my_turn && (t.limit || t.clock)) {
      GameAudio.tick(g.poker.token, secsOf(t));
    }
    if (ring) ring.style.setProperty("--think", thinkPct(t).toFixed(1));
    if (th && t) set(th, thinkText(t));
    root.querySelectorAll("[data-left]").forEach((el) => set(el, String(Math.max(0, Math.ceil((+el.dataset.left - performance.now()) / 1000)))));
    const sec = root.querySelector("[data-secs]"), d = g.poker.me?.discard;
    if (sec && d) set(sec, String(Math.max(0, Math.ceil(d.secs_left - (performance.now() - got) / 1000))));
    // La page ne relit la partie qu'à chaque changement : à 30 s (⏭ de l'animateur) et 60 s (pendule), rien ne change
    // côté serveur, on va donc relire une fois pour faire apparaître le bouton.
    if (t && typeof refreshGame === "function") {
      const e = elapsed(t), step = e >= 60.5 ? 2 : e >= 30.5 ? 1 : 0, key = `${g.poker.token}:${step}`;
      if (step && key !== wakeKey) { wakeKey = key; refreshGame(); }
    }
    updateBanner(g.poker);
    const next = $r(".pk-next-in"), seconds = nextIn(g.poker);
    if (next) set(next, seconds ? `Prochaine main dans ${seconds} s` : "");
    if (confirm && confirm.until <= performance.now()) { confirm = null; controls(); }
    // Fin de partie : le classement attend que la scène ait fini (river retournée, pots donnés), 20 s au plus.
    if (g.phase === "end" && g.poker.ranking && sheetOpen !== "rank") {
      endSeen = endSeen || performance.now();
      if ((!window.PokerFx?.busy || performance.now() - endSeen > 20000) && window.PokerFx?.once("rank:" + g.id) !== false) openSheet("rank");
    }
    maybeTuto();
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
    const k = kind === "bet" ? (amountTo >= allOf(p, me) ? "allin" : p.current_bet ? "raise" : "bet") : kind === "call" && me.call?.allin ? "allin" : kind;
    const pre = window.PokerFx?.prePlay(me.seat, k, added, kind === "bet" ? amountTo : null);
    try { haptic(k === "allin" ? 30 : 12); } catch {}
    controls();
    const ok = await act(action, extra);
    if (!ok) window.PokerFx?.unPlay(pre);
  }
  // Réglage : refus du serveur = la valeur revient et la phrase s'affiche sous la ligne (jamais de toast).
  async function sendSet(settings, k) {
    try {
      const gm = await gapi(`/api/games/${myGame}`, { guest_id: guestId, name: guestName, action: "pkset", settings });
      setErr = null;
      if (gm) renderGame(gm);
    } catch (e) { setErr = { k, text: e.message || "Réglage refusé" }; if (sheetOpen) openSheet(sheetOpen); }
  }
  function onClick(ev) {
    if (!root) return;
    const b = ev.target.closest("[data-pk]");
    if (!b || b.disabled) return;
    if (b.dataset.pk === "tuto") { ev.preventDefault(); document.querySelector("#rulesModal:not(.hidden) [data-rules-close]")?.click(); closeDrawer?.(); return openTuto(tutoDeck(true)); }
    if (!root.contains(b) && !b.closest(".pk-sheet, #gDrawer")) return;
    if (b.closest("#gDrawer")) closeDrawer?.();  // sa feuille s'ouvre sur la table, jamais sous le menu
    const a = b.dataset.pk, p = g?.poker, me = p?.me || {};
    if (!p) return;
    if (a === "decor") return openSheet("decor", sheetOpen === "tables" ? "tables" : "");
    if (a === "decor-pick") {
      const d = decors.find(item => item.id === b.dataset.id);
      if (!d) return;
      const back = b.closest(".pk-sheet").dataset.arg;
      setDecor(d);
      try { localStorage.setItem(decorKey,d.id); } catch {}
      closeSheet();
      if (back === "tables" && g.phase === "lobby") openSheet("tables");
      return;
    }
    if (a === "aheadopen") { aheadOpen = true; controls(); return; }
    // Un raccourci ou ✕ du réglage ouvert n'envoie rien : jamais retenu par son armement (« Relancer » puis « Tapis » part).
    const armed = performance.now() >= armUntil || (raise && ["preset", "raisex"].includes(a) && performance.now() >= turnArm);
    const turnActs = ["fold", "check", "call", "raise", "flraise", "allinraise", "preset", "send", "minus", "plus"];
    // Jamais de coup sur les cartes de la main d'avant : la scène doit montrer celles que le serveur m'a données.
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
    if (a === "flraise") return play("bet", me.min_to);
    if (a === "raise") { raise = { to: me.min_to, preset: -1 }; armUntil = performance.now() + 200; return controls(); }
    if (a === "raisex") { raise = null; confirm = null; return controls(); }
    if (a === "preset") {
      const ps = me.presets?.[+b.dataset.i]; if (!ps) return;
      raise = { to: ps.to, preset: +b.dataset.i }; confirm = null; return controls();
    }
    if (a === "minus" || a === "plus") { if (held) { held = false; return; } step(a === "plus" ? 1 : -1); return; }
    if (a === "send") {
      if (raise.to >= allOf(p, me) && p.table.confirm_allin && confirm?.kind !== "send") { confirm = { kind: "send", until: performance.now() + 3000, mine: 1 }; armUntil = performance.now() + 350; return controls(); }
      return play("bet", raise.to);
    }
    if (a === "pick") { pick = pick === b.dataset.card ? null : b.dataset.card; try { haptic(10); } catch {} draw(view || window.PokerFx?.view); return controls(); }
    if (a === "discard") {
      if (!pick) return;
      const c = pick; thrown = c; pick = null;
      draw(view || window.PokerFx?.view); controls();
      setTimeout(() => { if (thrown === c) thrown = null; }, 900);
      return act("pkdiscard", { target: c, ...tokenX() });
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
    if (a === "sitany") {  // la place libre la plus proche de moi (celle du bas d'abord)
      const n = p.table.size, i = [...Array(n)].map((_, k) => (bottomSeat(p) + k) % n).find((k) => !p.seats[k] || p.seats[k].empty && !p.seats[k].offered);
      if (i == null) return flash("Plus aucune place libre");
      return g.phase === "lobby" ? act("pksit", { amount: i }) : openSheet("sit", i);
    }
    if (a === "sitoffer") return act("pksit", { amount: me.offer.seat, target: p.table.entry || "post" });
    if (a === "sit") {
      const i = +b.dataset.seat;
      // Animateur qui peut ajouter un bot (assis ou non) : la feuille propose aussi « Asseoir un bot ici » ; sinon on
      // s'assoit d'un toucher, comme avant.
      if (g.phase === "lobby" && !botSeat()) return act(me.seat != null ? "pkmove" : "pksit", { amount: i });
      return openSheet("sit", i);
    }
    if (a === "who") {
      const i = +b.dataset.seat;
      // Libre quand le doigt s'est posé, ou prise il y a moins d'une seconde : jamais la fiche de celui qui vient de s'asseoir.
      if (downOn === `sit:${i}` || performance.now() - (b.closest(".pk-seat")?._takenAt || 0) < 900) return flash("Cette place vient d'être prise");
      const pl = g.players.find(q => q.pid === p.seats[i]?.pid);
      if (pl?.bot && g.is_host) return openBotSheet(pl.pid);
      if (i !== me.seat) openSheet("who", i); return;
    }
    if (a === "skip") return openSheet("skip", +b.dataset.seat);
    if (a === "ranks") return openSheet("ranks");
    if (a === "rank") return openSheet("rank");
    if (a === "tables") { closeDrawer?.(); setErr = null; return openSheet(g.is_host && g.phase === "lobby" ? "tables" : "info"); }
    if (a === "perso") { setErr = null; return openSheet("perso"); }
    if (a === "info") { closeDrawer?.(); return openSheet("info"); }
    if (a === "settings") { closeDrawer?.(); setErr = null; return openSheet(g.phase === "lobby" ? "tables" : "settings"); }
    if (a === "table") {
      const P = PRESETS.find((x) => x.id === b.dataset.id);
      if (!P) return openSheet("perso");
      try { haptic(10); } catch {}
      return sendSet(presetSend(P), "table:" + P.id);
    }
    if (a === "standafter") { closeDrawer?.(); return act("pkstandafter", { target: me.stand_after ? "off" : "on" }); }
    if (a === "stand") return openSheet("stand");
    if (a === "last") { closeDrawer?.(); return act("pklast"); }
    if (a === "finish") return openSheet("finish");
    if (a === "move") { closeDrawer?.(); return flash("Touche une place libre (＋) pour changer de place"); }
    if (a === "x") return closeSheet();
    if (a === "go") return sheetGo(b);
    if (a === "tutonext") return tutoStep(1);
    if (a === "tutoskip") return closeTuto();
    if (a === "set") {
      if (b.getAttribute("role") === "radio" && b.getAttribute("aria-checked") === "true") return;
      const k = b.dataset.k, raw = b.dataset.v, t = p.table;
      const val = /^\d+$/.test(raw) && k !== "blinds" ? +raw : raw === "true" ? true : raw === "false" ? false : raw;
      const s = { [k]: val };
      // Salle d'attente : changer les blindes garde le même tapis en grosses blindes (sinon le serveur remet 100 GB).
      if (k === "blinds" && g.phase === "lobby") { const m = t.start_stack / t.blinds.bb, bb = +String(val).split("/")[1]; if ([50, 100, 200].includes(m) && bb) s.start_stack = m * bb; }
      try { haptic(8); } catch {}
      return sendSet(s, k);
    }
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
  let downOn = "";  // ce que le doigt a touché en se posant (la page se relit chaque seconde sous lui)
  document.addEventListener("pointerdown", (e) => { const t = e.target.closest?.(".pk-seat [data-pk]"); downOn = t ? `${t.dataset.pk}:${t.dataset.seat}` : ""; }, true);

  // ── Didacticiel (SPEC-v3 § 8) : une fois par appareil, passable, relançable ; jamais à mon tour ──────────
  const TK = { main: "vp-poker-tuto", plo: "vp-poker-tuto-omaha", pine: "vp-poker-tuto-pine", fl: "vp-poker-tuto-fl", host: "vp-poker-tuto-host", tip: "vp-poker-table-tip" };
  const seen = (k) => { try { return !!localStorage.getItem(k); } catch { return true; } };
  const mark = (k) => { try { localStorage.setItem(k, "1"); } catch {} };
  const mini = (id, cls = "", d = 0) => cardHtml(id, `pk-tc ${cls}`, `style="--td:${d}s"`);
  const ILLO = {
    // Une main, carte par carte, chaque tour nommé sous ses cartes (3 s en tout ; mouvement réduit : fondus, même ordre).
    tours: `<div class="pk-tstage pk-tdeal"><div class="pk-trow">${[["AS", 0.8], ["KD", 1], ["7C", 1.2], ["JH", 2], ["2S", 2.8]].map(([c, d]) => mini(c, "", d)).join("")}</div>
      <div class="pk-tlab" aria-hidden="true"><span style="--td:1.3s">Flop</span><span style="--td:2.1s">Turn</span><span style="--td:2.9s">River</span></div>
      <div class="pk-trow pk-thole">${mini("QS", "", 0)}${mini("QH", "", 0.25)}</div></div>`,
    // Qui gagne ? Deux brelans font un full : les 5 cartes du Full aux Rois par les 7 se lèvent, les 2 autres s'éteignent.
    full: `<div class="pk-tstage pk-twin"><div class="pk-trow">${["7D", "KC", "KH", "KS", "2D"].map((c) => mini(c, c === "7D" || c === "2D" ? "pk-toff" : "pk-ton")).join("")}</div>
      <div class="pk-trow pk-thole">${mini("7S", "pk-ton")}${mini("7H", "pk-ton")}</div><span class="pk-tname">Full aux Rois par les 7</span></div>`,
  };
  function tutoDeck(all) {
    const t = g.poker.table, host = g.is_host, out = [], tourney = t.format !== "libre", main = all || !seen(TK.main);
    const extra = (k) => all || !seen(TK[k]);
    if (main) {
      out.push({ k: TK.main, title: "Le but", text: "Fais la meilleure main de 5 cartes avec tes 2 cartes et les 5 du milieu. Ou fais coucher tout le monde : celui qui reste ramasse le pot. Les jetons sont fictifs et n'ont aucune valeur." });
      out.push({ k: TK.main, title: "Une main, 4 tours", illo: ILLO.tours, text: "Tes 2 cartes, puis le flop (3 cartes au milieu), le turn (1 de plus) et la river (la dernière). À chaque tour, chacun parle à son tour. Avant chaque main, deux joueurs mettent d'office une petite et une grosse mise de départ : les blindes." });
    }
    if (t.variant === "plo" && extra("plo")) out.push({ k: TK.plo, title: "Omaha", text: "Omaha : 4 cartes en main, mais ta main se fait avec exactement 2 d'entre elles et 3 du milieu. Party le calcule pour toi." });
    if (t.variant === "pine" && extra("pine")) out.push({ k: TK.pine, title: vshort(t), text: t.discard_at === "preflop" ? "Pineapple : 3 cartes en main. Avant le flop, tu en jettes une : touche-la, puis « Jeter ». Ensuite, on joue comme au Hold'em." : "Crazy Pineapple : 3 cartes en main. Après le flop, tu en jettes une : touche-la, puis « Jeter ». Ensuite, on joue comme au Hold'em." });
    if (isFL(t) && extra("fl")) out.push({ k: TK.fl, title: "Limite fixe", text: `À cette table, chaque mise a une taille fixe : ${fmt(t.limit?.small ?? t.blinds.bb)} avant le flop et au flop, ${fmt(t.limit?.big ?? 2 * t.blinds.bb)} ensuite. 4 mises au plus par tour. Pas de tapis d'un coup.` });
    if (main) {
      out.push({ k: TK.main, title: "Tes 5 gestes", text: "Parole : tu ne mets rien, s'il n'y a rien à suivre. Suivre : tu mets autant que la mise. Miser / Relancer : tu mets plus. Tapis : tous tes jetons. Se coucher : tu abandonnes la main." });
      out.push({ k: TK.main, title: "Qui gagne ?", illo: ILLO.full, text: "La meilleure combinaison de 5 cartes gagne. De la plus forte à la plus faible : quinte flush, carré, full, couleur, quinte, brelan, double paire, paire, carte haute. Deux brelans ? Ça fait un full : ton meilleur brelan et une paire de l'autre. Égalité : on partage." });
    }
    // Pas au premier lancement (4 cartes, puis on joue) : dans « ? › Comment on joue ».
    if (all) {
      out.push({ k: TK.main, title: "Ta main en direct", text: t.help === "serious" ? "À cette table, le nom de ta main est coupé. L'ordre des mains reste sous « ? », à tout moment." : "Sous tes cartes, Party écrit ce que tu as : “Paire de Rois”. Touche-le pour voir l'ordre des mains, à tout moment (le jeu ne s'arrête pas)." });
      out.push({ k: TK.main, title: "Lever, revenir", text: (tourney ? "Besoin de t'absenter ? ☰ › “Je me lève” : ta place t'attend, mais tes blindes continuent d'être payées et ta main est couchée pour toi." : "Besoin de t'absenter ? ☰ › “Je me lève” : ta place et tes jetons t'attendent, tu ne paies aucune blinde pendant ton absence.")
        + (t.rebuy_max && !CAP[t.format] ? " Plus de jetons ? “Recharger” te redonne des jetons fictifs, gratuits, quelques fois par partie." : "") });
    }
    if (host && (all || !seen(TK.host))) out.push({ k: TK.host, title: "Tu animes la table", text: "Choisis une table toute prête, ou « Personnaliser » pour tout régler. En partie, ☰ › Réglages : blindes, places, temps et aides comptent dès la main suivante, et tout le monde est prévenu. La variante, le format et le tapis restent ceux du départ. Pour finir une partie : ☰ › Dernier tour." });
    if (all) out.push({ k: "", title: "Choisir d'avance", text: "Tu sais déjà ce que tu feras ? Pendant que les autres jouent, « Choisir mon coup d'avance » : ton choix part tout seul à ton tour, pour ce tour de cartes seulement." });
    if (out.length && all) out.push({ k: "", title: "Ce soir", big: summary(t), text: `${t.format === "libre" ? rebuyFact(t) : speedTxt(t)} ${timeFact(t)}`, last: true });
    return out;
  }
  const calm = () => g && g.poker && !g.poker.me?.my_turn && !window.PokerFx?.busy && (g.phase === "lobby" || (g.phase === "play" && ["between", "idle"].includes(g.poker.street)));
  function maybeTuto() {
    if (!root || !g?.me || sheetOpen || !calm() || document.querySelector(".pk-sheet:not([hidden])")) return;
    if (tutoResume?.length) { const d = tutoResume; tutoResume = null; return openTuto(d); }
    const deck = tutoDeck(false);
    if (deck.length) return openTuto(deck);
    if (g.is_host && g.phase === "lobby" && !seen(TK.tip)) { mark(TK.tip); openSheet("tables"); }
  }
  function openTuto(deck) {
    if (!deck.length || !root) return;
    deck.forEach((c) => c.k && mark(c.k));  // clé posée dès l'ouverture
    tuto = { deck, i: 0 };
    sheetOpen = "tuto";
    renderTuto();
  }
  function renderTuto() {
    const sh = document.querySelector(".pk-sheet"), c = tuto.deck[tuto.i], n = tuto.deck.length, last = c.last || tuto.i === n - 1;
    sh.classList.add("pk-dlg");
    sh.innerHTML = nb(`<div class="pk-sheet-panel pk-tuto" role="dialog" aria-modal="true" aria-labelledby="pkTutoT">
      <button type="button" class="pk-sheet-x" data-pk="tutoskip" aria-label="Passer le didacticiel">✕</button>
      <div class="pk-tbody">${c.illo || ""}${c.big ? `<p class="pk-bigsum pk-num">${esc(c.big)}</p>` : ""}<h3 id="pkTutoT">${c.title}</h3><p>${c.text}</p></div>
      <div class="pk-dots" role="img" aria-label="Carte ${tuto.i + 1} sur ${n}">${tuto.deck.map((_, k) => `<i class="${k === tuto.i ? "pk-on" : ""}"></i>`).join("")}</div>
      <div class="pk-tnav">${last ? "" : `<button type="button" class="pk-tskip" data-pk="tutoskip">Passer</button>`}<button type="button" class="pk-tgo" data-pk="tutonext">${last ? "C'est parti" : "Suivant"}</button></div></div>`);
    sh.hidden = false;
    sh.onclick = (e) => { if (e.target === sh) closeTuto(); };
    sh.querySelector(".pk-tgo")?.focus({ preventScroll: true });
  }
  function tutoStep(d) { if (!tuto) return; tuto.i += d; if (tuto.i >= tuto.deck.length) return closeTuto(); renderTuto(); }
  function closeTuto() {
    tuto = null; tutoResume = null; closeSheet();
    if (g?.is_host && g.phase === "lobby" && !seen(TK.tip)) { mark(TK.tip); openSheet("tables"); }
  }

  // 🤖 L'animateur peut asseoir un bot sur une place libre (addbot + amount = la place ; bouton [data-botadd] de games.js).
  function botSeat() { return !!(g.is_host && g.bots_ok && g.poker.registration_open !== false && g.players.filter((q) => q.bot).length < (g.bots_max || 5)); }
  // ── Feuilles maison ──────────────────────────────────────────────────────────────────────────────────────
  function openSheet(kind, arg) {
    const p = g.poker, me = p.me || {}, sh = document.querySelector(".pk-sheet");
    if (!sh) return;
    let h = "", cls = "";
    const x = `<button type="button" class="pk-sheet-x" data-pk="x" aria-label="Fermer">✕</button>`;
    if (kind === "decor") { h = decorHtml(); }
    else if (kind === "sit") {
      const j = p.seats[arg]?.joins || { post: "next", wait: 0 };
      const txt = p.table.format !== "libre" ? "Tu rejoins le tournoi sans payer de blinde d’entrée."
        : p.table.entry === "wait" ? "Tu attends ta grosse blinde sans payer de blinde d’entrée."
        : j.post === "bb" ? `La grosse blinde arrive sur cette place dans ${j.wait} donne${j.wait > 1 ? "s" : ""} : tu attends gratuitement.`
        : j.post === "button" ? "Tu attends le passage du bouton, puis tu joues."
        : "Tu joues dès la prochaine donne en posant une grosse blinde (ou gratuitement si la table reprend).";
      const move = me.seat != null, lobby = g.phase === "lobby";
      const mine = me.can_sit || (move && (lobby || p.street === "between" || p.street === "idle"));
      // Un seul choix mis en avant (m'asseoir / changer de place) ; le bot en second, Annuler discret (relecture du 02.01).
      const bot = botSeat() ? `<button type="button" class="pk-b ${mine ? "pk-soft" : "pk-go"}" data-pk="x" data-botadd data-seat="${arg}" aria-label="Asseoir un bot à cette place">🤖 Asseoir un bot ici</button>` : "";
      h = `<h3>${bot || !mine ? "Place libre" : (move ? "Changer de place" : "S'asseoir ici") + " ?"}</h3>${mine && !lobby ? `<p>${txt}</p>` : bot && !lobby ? "<p>Un bot assis pendant une main joue dès la donne suivante.</p>" : ""}${mine ? btn("pk-go", "go", move ? "Changer de place" : "M'asseoir ici", "", `data-go="${move ? "move" : "sit"}" data-seat="${arg}"`) : ""}${bot}${btn(bot ? "pk-quiet" : "", "x", "Annuler")}`;
    } else if (kind === "who") {
      const s = p.seats[arg], pl = g.players.find((q) => q.pid === s.pid);
      h = `<h3>${esc(s.name)}</h3><p>${fmt(s.stack)} jetons${s.rebuys ? ` · ${s.rebuys} recharge${s.rebuys > 1 ? "s" : ""}` : ""}</p>
        ${pl && !pl.bot && !pl.name_reported ? `<button type="button" class="pk-b" data-gact="nreport" data-target="${esc(pl.pid)}" data-name="${esc(pl.name)}">🚩 Signaler ce prénom</button>` : ""}${btn("", "x", "Fermer")}`;
    } else if (kind === "skip") {
      const s = p.seats[arg], free = !(p.current_bet > (s?.bet || 0));
      h = s?.online === false ? `<h3>${esc(s.name)} est hors ligne</h3><p>${free ? "Il ou elle fait parole" : "Il ou elle se couche"} tout de suite.</p>${btn("pk-go", "go", "Jouer pour la table", "", 'data-go="skip"')}${btn("", "x", "Attendre")}`
        : `<h3>Lancer la pendule sur ${esc(s?.name)} ?</h3><p>${esc(s?.name)} aura 30 s, puis ${free ? "fera <b>parole</b> (rien à suivre)" : `se couchera (${fmt(p.current_bet - (s?.bet || 0))} à suivre)`}.</p>
          <label class="pk-opt" style="display:flex;align-items:center;gap:10px;min-height:44px"><input type="checkbox" class="switch" data-skip-away> <span>et marquer ${esc(s?.name)} absent·e</span></label>
          ${btn("pk-go", "go", "Lancer la pendule", "", 'data-go="skip"')}${btn("", "x", "Attendre")}`;
    } else if (kind === "ranks") {
      const cat = view?.made?.cat;
      h = `<h3>Ordre des mains</h3><p>De la plus forte à la plus faible. On garde les 5 meilleures cartes.${p.table.variant === "plo" ? " En Omaha, ta main = exactement <b>2</b> de tes 4 cartes + <b>3</b> du tableau." : ""}</p>
        ${view?.advice?.full ? `<p><b>${esc(view.advice.full)}</b></p>` : ""}
        ${handsList(cat)}
        <button type="button" class="pk-linkb" data-pk="tuto"><b>Comment on joue</b><span aria-hidden="true">›</span></button>${btn("", "x", "Fermer")}`;
    } else if (kind === "rank") {
      // Tournoi : la place compte, pas un solde (les jetons d'un abandon sortent du jeu : le vainqueur pouvait finir à « −85 »).
      // On montre le tapis de qui est encore en jeu (tapis de départ × entrées + net), « Éliminé·e » pour les autres.
      const tour = p.table.format !== "libre", start = p.table.start_stack || 0;
      const row = (r) => {
        const stack = r.net + start * (1 + (r.rebuys || 0)), out = tour && !(stack > 0);
        const right = !tour ? `${r.net >= 0 ? "+" : ""}${fmt(r.net)}` : out ? "Éliminé·e" : `${fmt(stack)} jetons`;
        const more = !r.rebuys ? "" : tour ? `Revenu·e ${r.rebuys} fois` : `${r.rebuys} recharge${r.rebuys > 1 ? "s" : ""}`;
        return `<li class="${r.me ? "pk-mine" : ""}"><b>${r.place}. ${esc(r.name)}</b><span class="pk-num${out ? " pk-out" : ""}">${right}</span>${more ? `<small>${more}</small>` : ""}</li>`; };
      h = `<h3>Classement</h3><ol class="pk-ranks">${(p.ranking || []).map(row).join("")}</ol><p>Jetons fictifs, sans valeur.</p>${btn("", "x", "Fermer")}`;
    } else if (kind === "tables") {
      if (g.phase !== "lobby" || !g.is_host) return openSheet(g.is_host ? "settings" : "info");
      h = tablesHtml(p.table); cls = "pk-big";
    } else if (kind === "perso") {
      if (g.phase !== "lobby" || !g.is_host) return openSheet(g.is_host ? "settings" : "info");
      h = `<div class="pk-navbar"><button type="button" class="pk-back" data-pk="tables">‹ Tables</button></div><h3>Personnaliser</h3>${persoHtml(p.table)}${legal}`; cls = "pk-big pk-push";
    } else if (kind === "settings") {
      if (g.phase === "lobby") return openSheet("tables");
      h = `<h3>Réglages de la table</h3><p class="pk-sub pk-num">${esc(summary(p.table))}</p>${inPlayHtml(p.table)}${legal}`; cls = "pk-big";
    } else if (kind === "info") {
      h = `<h3>Cette table</h3><p class="pk-bigsum pk-num">${esc(summary(p.table))}</p><ul class="pk-facts">${facts(p.table).map((f) => `<li>${f}</li>`).join("")}</ul>
        <button type="button" class="pk-linkb" data-pk="tuto"><b>Comment on joue</b><span aria-hidden="true">›</span></button>${legal}`; cls = "pk-big";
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
    const html = nb(`<div class="pk-sheet-panel ${cls}" role="dialog" aria-modal="true" aria-label="${esc(kind === "tables" ? "Choisis ta table" : kind === "perso" ? "Personnaliser" : kind === "info" ? "Cette table" : kind === "settings" ? "Réglages de la table" : "Poker")}">${x}${h}</div>`);
    const panel = sh.querySelector(".pk-sheet-panel");
    // Même feuille : mise à jour sur place (défilement et focus gardés) ; sinon une feuille neuve.
    if (sheetOpen === kind && panel && !sh.hidden && sh.dataset.kind === kind) { if (sh._pk !== html) { morph(sh, html); sh._pk = html; } return; }
    sheetOpen = kind;
    sh.classList.remove("pk-dlg");
    sh.innerHTML = html; sh._pk = html;
    sh.dataset.arg = arg ?? ""; sh.dataset.kind = kind;
    sh.hidden = false;
    sh.onclick = (e) => { if (e.target === sh) closeSheet(); };
    sh.querySelector('[aria-checked="true"], .pk-sheet-x')?.focus({ preventScroll: true });
  }
  function closeSheet() { const sh = document.querySelector(".pk-sheet"); if (sh) { sh.hidden = true; sh.innerHTML = ""; sh._pk = ""; sh.dataset.kind = ""; sh.classList.remove("pk-dlg"); } sheetOpen = ""; tuto = null; }
  async function sheetGo(b) {
    const go = b.dataset.go, p = g.poker;
    const away = !!document.querySelector("[data-skip-away]")?.checked;
    closeSheet();
    if (go === "sit") return act("pksit", g.phase === "lobby" ? { amount: +b.dataset.seat } : { amount: +b.dataset.seat, target: p.table.entry || "post" });
    if (go === "move") return act("pkmove", { amount: +b.dataset.seat });
    if (go === "skip") return act("pkskip", { target: away ? "away" : "", ...tokenX() });
    if (go === "stand") { closeDrawer?.(); return act("pkstand"); }
    if (go === "finish") { closeDrawer?.(); return act("pkfinish"); }
    if (go === "leave" || go === "away") { closeDrawer?.(); if (go === "away") { if (!await gameAction("leave")) return; setGame(""); return renderGame(null); } return gameAction("leave"); }
  }
  // « Arrêter de jouer » / « Quitter la partie » du menu générique : la feuille du poker, jamais confirm().
  function exit(how) {
    if (!root || !g?.poker || !["leave", "away"].includes(how) || !g.me) return false;
    openSheet("exit", how);
    return true;
  }

  // Entrées du poker en tête du menu ☰ (le « Je me lève » générique reste juste au-dessus) : le résumé de la table d'abord.
  function drawer(gm) {
    const p = gm.poker; if (!p || !gm.me) return "";
    const me = p.me || {}, seated = me.seat != null, between = ["between", "idle"].includes(p.street), inHand = seated && p.seats[me.seat]?.cards > 0 && !between;
    const it = (pk, t, sub = "", extra = "") => `<button type="button" class="secondary g-exit" data-pk="${pk}" ${extra}>${t}${sub ? ` <small>${sub}</small>` : ""}</button>`;
    const lv = p.table.level, sum = summary(p.table, gm.phase) + (lv?.secs_left != null && gm.phase === "play" ? ` · montée ${lvlIn(p.table, gm.paused)}` : "");
    return `<div class="pk-drawer" style="display:grid;gap:6px;margin:0 0 10px">
      <button type="button" class="secondary g-exit pk-sumd" data-pk="${gm.is_host && gm.phase === "lobby" ? "tables" : "info"}"><span class="pk-num">${esc(sum)}</span> <small>Cette table ›</small></button>
      ${inHand ? it("standafter", me.stand_after ? "✓ Je me lève après cette main" : "Je me lève après cette main") : ""}
      ${it("decor", "Décor de la table")}
      ${it("ranks", "Ordre des mains")}${it("tuto", "Revoir le didacticiel")}
      ${seated && between && gm.phase === "play" ? it("move", "Changer de place") : ""}
      ${!seated && (me.can_wait || me.waitlist_rank) ? it("wait", me.waitlist_rank ? `Liste d'attente · ${me.waitlist_rank}e` : "Liste d'attente", "", me.waitlist_rank ? 'data-off="1"' : "") : ""}
      ${seated ? it("stand", "Quitter la table", "rester spectateur") : ""}
      ${gm.is_host ? `${it("settings", "⚙ Réglages de la table")}${gm.phase === "play" ? it("last", p.table.last_round ? "✓ Dernier tour annoncé" : "Dernier tour") : ""}${gm.phase === "play" && p.next_ok ? it("next", "Donne suivante") : ""}${gm.phase === "play" ? it("finish", "Terminer la partie", "classement affiché") : ""}` : ""}
    </div>`;
  }
  function key(e) {
    const sh = document.querySelector(".pk-sheet:not([hidden])");
    if (root && sh) {
      // Feuille ouverte : Échap ferme, Tab reste dedans.
      if (e.key === "Escape") { e.preventDefault(); return sheetOpen === "tuto" ? closeTuto() : closeSheet(); }
      if (e.key === "Tab") {
        const f = [...sh.querySelectorAll("button:not([disabled]), [href], input, [tabindex]:not([tabindex='-1'])")];
        if (f.length && (e.shiftKey ? document.activeElement === f[0] : document.activeElement === f[f.length - 1])) { e.preventDefault(); (e.shiftKey ? f[f.length - 1] : f[0]).focus(); }
        if (f.length && !sh.contains(document.activeElement)) { e.preventDefault(); f[0].focus(); }
      }
      return;
    }
    if (!root || !g?.poker?.me?.my_turn || e.target.closest?.("input, textarea")) return;
    const map = { f: "fold", c: g.poker.me.can_check ? "check" : "call", r: isFL(g.poker.table) ? "flraise" : "raise", a: "allinraise", enter: raise ? "send" : "", escape: raise ? "raisex" : "" };
    const a = map[e.key.toLowerCase()]; if (!a) return;
    const b = root.querySelector(`.pk-actions [data-pk="${a}"]`) || (a === "allinraise" && root.querySelector('.pk-actions [data-pk="raise"]'));
    if (b && !b.disabled) { e.preventDefault(); b.click(); }
  }
  document.addEventListener("click", onClick);
  document.addEventListener("keydown", key);
  document.addEventListener("input", (e) => { if (e.target.classList?.contains("pk-range") && raise) { raise.to = +e.target.value; raise.preset = -1; controls(); } });

  return { icon, rules: rules.replace("<p><button", `<h3 class="pk-hands-t">Ordre des mains</h3>${handsList()}<p><button`), mount, stop, accept, draw, exit, drawer, card, cardHtml, fmt, slots, handWords, summary, PRESETS,
    get g() { return g; }, get root() { return root; } };
})();

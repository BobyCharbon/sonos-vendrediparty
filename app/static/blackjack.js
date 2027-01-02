// Le serveur tranche immédiatement. Les animations accompagnent la vue courante
// sans retarder les commandes ni deviner la carte cachée du croupier.
window.Blackjack = (() => {
  let root, stage, observer, lastHtml, sounded, payoutFrame;
  const reduced = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
  const wins = h => ["win", "blackjack"].includes(h?.result);

  function fan(cards, round, small = false) {
    if (!cards.length) return '<div class="bj-fan bj-slots" aria-hidden="true"><i></i><i></i></div>';
    // Un sabot comporte six jeux. Le rang et le symbole seuls ne sont pas une clé unique.
    const n = cards.length;
    return `<div class="bj-fan" style="--step:${Math.min(.83, (small ? 1.65 : 2.1) / Math.max(1, n - 1))}">${cards.map((c, i) => {
      const tilt = n === 1 ? 0 : (2 * i / (n - 1) - 1) * (small ? 5 : 8);
      return `<span class="bj-card" data-key="${round}-${i}-${esc(c)}" style="--tilt:${tilt}deg;--delay:${i * 80}ms">${Poker.cardHtml(c === "??" ? null : c)}</span>`;
    }).join("")}</div>`;
  }
  function total(h) {
    if (!h?.cards.length) return "";
    const hard = h.cards.reduce((sum,c) => sum + (c[0] === "A" ? 1 : Number(c[0]) || 10), 0);
    return h.status === "playing" && hard < h.total ? `${hard} ou ${h.total}` : h.total;
  }
  function outcome(g, h) {
    if (!h?.result) return "";
    const special = h.result === "win" && h.total === 21
      ? (h.cards.length === 3 && h.cards.every(c => c[0] === "7") ? "Triple 7" : `21 en ${h.cards.length} cartes`) : "";
    const name = h.status === "bust" ? "Plus de 21" : special || { win:"Gagné", blackjack:"Blackjack", push:"Égalité", lose:"Perdu" }[h.result];
    const delta = drinks(g) ? h.sips : h.delta;
    const gain = drinks(g) ? (delta > 0 ? "Distribue " : "Bois ") + sipWord(Math.abs(delta))
      : (delta > 0 ? "+" : "") + delta + " jetons";
    return `${name} · ${delta ? gain : drinks(g) ? "Personne ne boit" : "Mise rendue"}`;
  }
  function seat(g, x, mine = false) {
    const h = x.hand, p = g.players.find(y => y.pid === x.pid);
    const active = g.bj.turn === x.pid, amount = h && (drinks(g) ? h.sips : h.delta);
    // Bot : la tête de robot remplace le 🤖 du prénom ; « en panne » tant qu'il ne joue plus (l'animateur passe son tour).
    const bot = !mine && p?.bot, name = bot ? x.name.replace(/ 🤖$/u, "") : x.name;
    const state = bot && p.bot_stuck ? "Bot en panne" : p?.away ? "Absent" : !h ? (g.phase === "bet" ? "Mise…" : g.phase === "lobby" ? "À table" : "En attente")
      : h.result ? (amount ? (amount > 0 ? "+" : "") + amount + (drinks(g) ? " gorg." : "") : "Égalité")
      : h.status === "blackjack" ? "Blackjack" : h.status === "bust" ? "Sauté" : h.status === "stand" ? "Reste" : "";
    const bet = h ? `${h.doubled ? "Doublée à" : "Mise"} ${h.bet}` : "";
    return `<div class="bj-seat ${mine ? "bj-mine" : "bj-other"} ${active ? "bj-active pk-turn" : ""} ${wins(h) ? "bj-winner pk-win" : ""} ${bot ? "bj-bot" : ""}" data-pid="${esc(x.pid)}" data-key="${esc(x.pid)}">
      ${h?.cards.length || mine ? fan(h?.cards || [], g.round, !mine) : ""}
      <div class="bj-tag">${bot ? avatar(p, "bj-bot-i") : ""}<strong${bot ? ` aria-label="${esc(name)}, bot"` : ""}>${mine ? "Toi" : esc(name)}</strong>${h?.cards.length ? `<b>${total(h)}</b>` : ""}</div>
      <small>${mine ? bet || state : state || bet}</small></div>`;
  }
  function actions(g, x) {
    if (!x) return '<button data-gact="join">S’asseoir à la table</button>';
    if (g.phase === "bet") {
      const hi = Math.min(x.chips, g.bj.max_bet);
      if (!drinks(g) && hi < g.bj.min_bet) return `<button data-gact="rebuy">Recharger ${g.bj.start_chips} jetons</button>`;
      const bets = drinks(g) ? Array.from({length:g.bj.max_bet}, (_,i) => i+1) : [...new Set([5,10,25,50,hi].filter(n => n <= hi))];
      return `<div class="bj-bets">${bets.map((n,i) => `<button data-gact="bet" data-amount="${n}" aria-pressed="${n === x.hand?.bet}" aria-label="Miser ${drinks(g) ? sipWord(n) : n + " jetons"}" style="--chip:${drinks(g) ? ["#9a293d","#205eb0","#13765c","#493280","#272530"][i%5] : PokerFx.chipColor(n)}">${!drinks(g) && n === x.chips ? "<small>Tapis</small>" : ""}${n}</button>`).join("")}</div>`;
    }
    const h = x.hand;
    if (g.bj.my_turn && h) return `<div class="bj-actions"><button data-gact="hit">Carte</button><button data-gact="stand">Rester</button>
      ${h.cards.length === 2 && (drinks(g) || x.chips >= h.bet) ? '<button data-gact="double">Doubler</button>' : ""}</div>`;
    if (h?.result) return `<div role="status" class="bj-result ${h.result}" data-key="pay-${g.round}">${outcome(g,h)}</div>`;
    if (h?.status === "bust") return "Plus de 21 · tu as sauté";
    if (h?.status === "blackjack") return "Blackjack · en attente du croupier";
    if (g.phase === "play" && !h) return "Tu joues à la prochaine main.";
    return "";
  }
  function html(g) {
    const b = g.bj, mine = b.seats.find(x => x.pid === g.me?.pid), h = mine?.hand;
    const others = b.seats.filter(x => x !== mine);
    const current = others.find(x => x.pid === b.turn);
    // À plus de sept, on garde le joueur actif visible. La liste complète reste sous le tapis.
    if (others.indexOf(current) >= 6) others[5] = current;
    const visible = others.slice(0,6);
    const banner = {
      lobby: g.is_host ? "Prêt à ouvrir la table ?" : "En attente de l’ouverture",
      bet: h ? "Mise enregistrée · modifiable" : mine ? "Choisis ta mise" : "Faites vos jeux",
      play: b.my_turn ? "À toi de jouer" : `Au tour de ${esc(current?.name || "…")}`,
      results: b.dealer_total > 21 ? "Le croupier dépasse 21" : b.dealer_total === 21 && b.dealer.length === 2 ? "Blackjack du croupier" : "Résultats de la main"
    }[g.phase];
    const bank = !mine ? "" : drinks(g) ? `Bues ${g.me.drink || 0} · Données ${g.me.give || 0}` : `<b data-bump="bj-bank">${mine.chips}</b> jetons`;
    const side = i => visible.filter((_, n) => n%2 === i).map(x => seat(g,x)).join("");
    const log = (b.log || []).slice(-3).reverse();
    return `<div class="bj-banner ${b.my_turn ? "bj-go" : ""}" role="status">${banner}</div>
      <div class="bj-table ${visible.length > 4 ? "bj-crowd" : ""}">
        <div class="bj-felt"></div>
        <div class="bj-dealer"><div class="bj-tag">Croupier ${b.dealer.length ? `<b>${b.dealer_total ?? b.dealer_up + " + ?"}</b>` : ""}</div>
          ${fan(b.dealer,g.round)}</div>
        <div class="bj-side">${side(0)}</div><div class="bj-side bj-right">${side(1)}</div>
        <div class="bj-mark"><img src="/static/poker-crest.svg" alt=""><strong>BLACKJACK</strong><small>${drinks(g) ? "Distribue le triple" : "Paie 3 pour 2"}</small>
          ${g.phase === "lobby" ? `<img class="bj-qr" src="/qr/game/${esc(g.room || g.code)}.svg" alt="Scanner pour rejoindre la table">` : ""}
          ${h ? `<span class="bj-stack" style="--chip:${PokerFx.chipColor(h.bet)}" data-amount="${h.bet}" data-gain="${Math.max(0,h.delta || h.sips || 0)}" aria-hidden="true"></span>` : ""}</div>
        ${mine ? seat(g,mine,true) : ""}
      </div>
      <div class="bj-bank"><span>${g.round ? "Main " + g.round : "Table " + esc(g.room || g.code)}${others.length > 6 ? " · +" + (others.length-6) + " places ↓" : ""}</span><span>${bank}</span></div>
      <div class="bj-controls">${actions(g,mine)}</div>
      ${log.length ? `<details class="bj-history" data-keep="open"><summary>${esc(log[0].name)} ${esc(log[0].text)}</summary>${log.slice(1).map(l => `<div>${esc(l.name)} ${esc(l.text)}</div>`).join("")}</details>` : ""}`;
  }
  function paint(pay = false) {
    cancelAnimationFrame(payoutFrame);
    if (!stage) return;
    const table = root.querySelector(".bj-table").getBoundingClientRect();
    const piles = Array.from(root.querySelectorAll(".bj-stack")).filter(el => el.offsetWidth).map(el => {
      const r = el.getBoundingClientRect();
      const chips = PokerFx.chipsOf(+el.dataset.amount).slice(-5);
      return { x:r.left+r.width/2-table.left, y:r.top+r.height*.7-table.top, chips, alpha:1 };
    });
    stage.focus();
    const win = root.querySelector(".bj-result.win, .bj-result.blackjack");
    if (!win || !piles.length) return stage.draw(piles, []);
    // La mise reste en place. La banque pousse les gains depuis le croupier.
    const bet = piles[0], from = root.querySelector(".bj-dealer").getBoundingClientRect();
    const startY = from.bottom - table.top;
    const chips = PokerFx.chipsOf(+root.querySelector(".bj-stack").dataset.gain).slice(-5);
    const start = performance.now() + 260;
    if (pay) stage.draw(piles, []);
    function frame(now) {
      if (pay && now < start) { payoutFrame = requestAnimationFrame(frame); return; }
      const t = pay ? Math.max(0, Math.min(1, (now - start) / 560)) : 1;
      const ease = 1 - (1 - t) ** 3;
      const x = bet.x + 17 * ease;
      const y = startY + (bet.y - startY) * ease;
      stage.draw([{...bet, x:bet.x - 17 * ease}, {x, y, chips, alpha:t, lift:14 * Math.sin(Math.PI * t)}], []);
      if (t < 1) payoutFrame = requestAnimationFrame(frame);
    }
    frame(performance.now());
  }
  async function scene(el) {
    const table = el.querySelector(".bj-table"), canvas = el.querySelector("canvas");
    function fallback() {
      if (el !== root) return;
      cancelAnimationFrame(payoutFrame);
      observer?.disconnect();
      stage?.dispose();
      stage = null;
      el.classList.remove("bj-3d");
    }
    try {
      if (!canvas.getContext("webgl2", {antialias:true, alpha:true, powerPreference:"high-performance"})) return;
      const {createScene} = await import("/static/poker-scene.js?v=8");
      if (el !== root) return;
      const sc = await createScene(canvas, table, el.querySelector(".bj-felt"), {
        lost:fallback, cornerRadius:96, player:".bj-mine", winners:".bj-other.bj-winner", active:".bj-other.bj-active", anchor:".bj-tag"
      });
      if (!sc || el !== root) { sc?.dispose(); return; }
      stage = sc;
      el.classList.add("bj-3d");
      observer = new ResizeObserver(() => {
        if (el !== root || !stage || !table.clientWidth) return;
        stage.layout();
        paint();
      });
      observer.observe(table);
      paint();
    } catch (error) {
      fallback();
      console.info("Blackjack · tapis 2D", error.message);
    }
  }
  function stop() {
    if (!root) return;
    cancelAnimationFrame(payoutFrame);
    observer?.disconnect();
    stage?.dispose();
    window.CardVictory?.stop(root.querySelector(".bj-table"));
    root.remove();
    root = stage = observer = lastHtml = null;
    document.body.classList.remove("bj-full");
  }
  function mount(g) {
    if (!root?.isConnected || root.dataset.game !== String(g.id)) {
      stop();
      document.body.classList.add("bj-full");
      const game = document.getElementById("game");
      game.dataset.html = "";
      game.innerHTML = '<div class="bj-root"><canvas aria-hidden="true"></canvas><div class="bj-view"></div></div>';
      root = game.firstElementChild;
      root.dataset.game = g.id;
    }
    const next = html(g);
    if (lastHtml === next) return;
    const fresh = !lastHtml;
    if (g.phase !== "results") window.CardVictory?.stop(root.querySelector(".bj-table"));
    morph(root.querySelector(".bj-view"), next);
    lastHtml = next;
    const h = g.bj.seats.find(x => x.pid === g.me?.pid)?.hand;
    const key = g.id + ":" + g.round;
    if (fresh) scene(root);
    else paint(wins(h) && !reduced() && !document.hidden && sounded !== key && g.bj.finished_age < 3);
    if (h && (h.result || h.status === "bust") && sounded !== key) {
      sounded = key;
      if (document.hidden || g.bj.finished_age > 12) return;
      if (!fresh && wins(h) && g.bj.finished_age < 3) {
        window.CardVictory?.play(root.querySelector(".bj-table"), window.CardVictory.blackjack(h));
      }
      GameAudio.play(wins(h) ? "win" : h.result === "push" ? "reveal" : "lose");
      if (!reduced()) {
        haptic(wins(h) ? [80,60,80] : 50);
        if (wins(h)) stage?.warm(950);
      }
    }
  }
  return {mount,stop};
})();

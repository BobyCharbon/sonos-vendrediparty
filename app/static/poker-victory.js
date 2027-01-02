// Les deux tables partagent une seule piste lumineuse, indépendante du rythme du serveur.
window.CardVictory = (() => {
  const running = new WeakMap();
  const colors = ["#efffee", "#ffd993", "#ffbe66", "#fb9757", "#58ffd2",
    "#58dfff", "#b69aff", "#ff7297", "#54fff5", "#ffbb39"];
  const durations = [400, 520, 670, 790, 950, 1110, 1310, 1510, 1770, 2000];
  const tau = 2 * Math.PI;
  const clamp = x => Math.max(0, Math.min(1, x));

  function blackjack(h) {
    if (h?.result === "blackjack") return 5;
    if (h?.result !== "win") return null;
    if (h.total !== 21) return 0;
    if (h.cards.length === 3 && h.cards.every(c => c[0] === "7")) return 9;
    return h.cards.length >= 6 ? 9 : h.cards.length === 5 ? 8 : h.cards.length === 4 ? 6 : 3;
  }

  function stop(table) { running.get(table)?.(); }

  function play(table, level, speed = 1) {
    stop(table);
    const motion = matchMedia("(prefers-reduced-motion: reduce)");
    if (!table || !durations[level] || document.hidden || motion.matches) return;
    const {width:w, height:h, left, top} = table.getBoundingClientRect();
    if (!w || !h) return;
    const canvas = document.createElement("canvas"), g = canvas.getContext("2d");
    if (!g) return;
    const dpr = Math.min(devicePixelRatio, 3, 2300 / Math.max(w,h));
    canvas.width = Math.round(w*dpr);
    canvas.height = Math.round(h*dpr);
    canvas.setAttribute("aria-hidden", "true");
    canvas.dataset.victory = level;
    canvas.style.cssText = "display:block;position:absolute;inset:0;width:100%;height:100%;pointer-events:none;z-index:4";
    if (table.matches(".bj-table")) canvas.style.zIndex = "-1";
    table.append(canvas);
    g.scale(dpr,dpr);
    const s = Math.min(w,h), cx = w/2, cy = h/2, hue = colors[level];
    const gold = "#ffda78", pearl = "#fffbe1";
    const start = performance.now(), duration = durations[level] / speed;
    let id;
    function finish() {
      cancelAnimationFrame(id);
      canvas.remove();
      running.delete(table);
      document.removeEventListener("visibilitychange", finish);
    }
    running.set(table,finish);
    document.addEventListener("visibilitychange", finish);

    // Les reflets restent sur les bords. Le centre du tapis, les cartes et le verdict restent lisibles.
    const halo = g.createRadialGradient(0,0,.54,0,0,1.08);
    halo.addColorStop(0,hue+"00");
    halo.addColorStop(.68,hue+"b0");
    halo.addColorStop(1,hue+"00");
    const protect = Array.from(table.querySelectorAll(
      ".pk-nm, .pk-st, .pk-did, .pk-line, .pk-pot, .pk-table .pk-card"
    ), el => el.getBoundingClientRect()).filter(r => r.width && r.height);
    function star(x,y,r,angle) {
      g.save();
      g.translate(x,y);
      g.rotate(angle);
      g.fillStyle = pearl;
      g.beginPath();
      for (let i=0; i<8; i++) {
        const a = i*tau/8, k = i%2 ? r*.18 : r;
        g.lineTo(k*Math.cos(a), k*Math.sin(a));
      }
      g.fill();
      g.restore();
    }

    // Étincelles balistiques avec traînées. Les salves du carré partent des quatre coins.
    const shells = [];
    function shell(x,y,delay,color,count,radius) {
      const sparks = Array.from({length:count}, (_,i) => {
        const a = tau*i/count + Math.random()*.09;
        const v = s*radius*(.54 + Math.random()*.46);
        return {dx:v*Math.cos(a), dy:v*Math.sin(a), width:.8+Math.random()*1.7};
      });
      shells.push({x:w*x,y:h*y,delay,color,sparks});
    }
    if (level >= 3) {
      const count = [0,0,0,1,2,2,3,4,6,9][level];
      for (let k=0;k<count;k++) {
        const left = k%2 === 0;
        const x = level === 3 ? .5 : left ? .19 : .81;
        const y = k < 2 ? .22 : k < 4 ? .78 : k < 6 ? .5 : .16;
        shell(x,y,.06 + .55*k/count, k%3 === 0 ? hue : k%3 === 1 ? gold : pearl,
          6 + 3*level, .085 + .017*level);
      }
    }
    function burst(b,t) {
      const u = (t-b.delay)/.42;
      if (u<0 || u>=1) return;
      const travel = 1-(1-u)**3, tail = 1-(1-Math.max(0,u-.095))**3;
      const fall = s*.095*u*u;
      g.globalAlpha = (1-u)**.75;
      g.strokeStyle = b.color;
      for (const p of b.sparks) {
        const x = b.x+p.dx*travel, y = b.y+p.dy*travel+fall;
        g.beginPath();
        g.moveTo(b.x+p.dx*tail,b.y+p.dy*tail+fall*(1-.18*u));
        g.lineTo(x,y);
        g.lineWidth = p.width;
        g.stroke();
      }
      star(b.x,b.y,13*(1-u)**4, u);
    }
    function frame(now) {
      const t = clamp((now-start)/duration);
      if (t >= 1 || !canvas.isConnected || motion.matches) return finish();
      const power = Math.sin(Math.PI*t);
      g.clearRect(0,0,w,h);
      g.lineCap = "round";
      g.globalCompositeOperation = "lighter";
      g.save();
      g.translate(cx,cy);
      g.scale(w*.49,h*.49);
      g.globalAlpha = power*(.08+.035*level);
      g.fillStyle = halo;
      g.fillRect(-1.04,-1.04,2.08,2.08);
      g.restore();

      // Une lueur, deux pour la paire, deux duos opposés pour la double paire.
      const lights = level < 3 ? 2**level : level+1;
      for (let i=0;i<lights;i++) {
        const a = -Math.PI/2 + tau*i/lights + (.28+level*.045)*tau*t;
        const rx = w*.456, ry = h*.465;
        g.globalAlpha = power*.88;
        g.strokeStyle = i%2 ? gold : hue;
        g.lineWidth = 1.1 + level*.15;
        g.beginPath();
        g.ellipse(cx,cy,rx,ry,0,a-.15-level*.024,a);
        g.stroke();
        star(cx+rx*Math.cos(a),cy+ry*Math.sin(a),power*(5+level*.6),a*2);
      }
      if (level >= 4) {
        // La quinte balaie les deux côtés, la couleur laisse des facettes en suspension.
        for (let i=0;i<level*5;i++) {
          const u = (t*1.35+i*.618)%1, side = i%2 ? 1 : -1;
          const x = cx + side*w*(.31+.15*Math.sin(i*31+u*2));
          const y = h*(1-u);
          g.globalAlpha = power*Math.sin(u*Math.PI)*.82;
          if (level === 4 || i%3 === 0) star(x,y,2+i%4,u*4);
          else {
            g.save();
            g.translate(x,y); g.rotate(i+u*8);
            g.fillStyle = i%2 ? hue : gold;
            g.fillRect(-2,-4,4*Math.cos(u*14+i),8);
            g.restore();
          }
        }
      }
      shells.forEach(b => burst(b,t));
      if (level >= 8) {
        // Éventail de lumière au ras du rail, double pour la royale.
        for (let side=0;side<level-7;side++) {
          g.save();
          g.translate(cx,side ? h : 0);
          if (side) g.rotate(Math.PI);
          const beam = g.createLinearGradient(0,0,0,s*.34);
          beam.addColorStop(0,pearl); beam.addColorStop(1,hue+"00");
          g.fillStyle = beam;
          g.globalAlpha = power*.36;
          for (let i=-7;i<=7;i++) {
            g.save(); g.rotate(i*.18+.09*Math.sin(t*tau));
            g.beginPath(); g.moveTo(0,0); g.lineTo(-s*.013,s*.34); g.lineTo(s*.013,s*.34); g.fill();
            g.restore();
          }
          g.restore();
        }
      }
      // Atténuer les particules devant les informations de jeu, sans toucher à la table.
      g.globalCompositeOperation = "destination-out";
      g.globalAlpha = .9;
      g.fillStyle = "#000";
      for (const r of protect) {
        g.beginPath();
        g.roundRect(r.left-left,r.top-top,r.width,r.height,5);
        g.fill();
      }
      id = requestAnimationFrame(frame);
    }
    id = requestAnimationFrame(frame);
  }
  return {play, stop, blackjack};
})();

// 🂡 Poker, scène 3D (30.12) : feutrine, rebord en cuir et liseré de bois, lampe basse, vraies piles de jetons (épaisseur,
// reflets) et cartes en vol. Le plateau HTML fait foi par-dessus : la scène ne dessine que la matière, calée sur lui.
// Calage : le contour du tapis DOM (pilule) est relevé en pixels puis projeté sur le plan de la table (rayons depuis la
// caméra) : la table 3D tombe exactement sous le plateau HTML, à toute taille d'écran. Rendu à la demande seulement.
import * as THREE from "./vendor/three/three.module.min.js";
import { renderBudget } from "./render-budget.js";

const COLORS = { gold: ["#d99a2b", "#fff7e0"], black: ["#1f1f25", "#d99a2b"], blue: ["#1d4e89", "#f3efe4"], red: ["#b3263a", "#f3efe4"], ivory: ["#ece6d6", "#b9ae95"] };
const SUIT = { H: "♥", D: "♦", S: "♠", C: "♣" };

export async function createScene(canvas, table, felt, opts = {}) {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: "high-performance" });
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.05;
  renderer.setClearColor(0x000000, 0);
  renderer.shadowMap.enabled = true;  // vraies ombres douces : rebord sur le tapis, piles, cartes (rendu à la demande)
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  const budget = renderBudget(renderer, 1.5);
  const scene = new THREE.Scene();
  const disposables = [];
  const keep = (x) => (disposables.push(x), x);

  // Environnement fait main (aucun fichier) : une pièce sombre et une lampe au plafond, pour les reflets du cuir et des jetons.
  {
    const env = new THREE.Scene();
    const room = new THREE.Mesh(new THREE.SphereGeometry(10, 16, 8), new THREE.MeshBasicMaterial({ color: 0x1b2a24, side: THREE.BackSide }));
    const lampM = new THREE.Mesh(new THREE.PlaneGeometry(6, 6), new THREE.MeshBasicMaterial({ color: 0xfff1d6 }));
    lampM.material.color.multiplyScalar(6); lampM.position.set(0, 8, 2); lampM.rotation.x = Math.PI / 2;
    const side = new THREE.Mesh(new THREE.PlaneGeometry(4, 8), new THREE.MeshBasicMaterial({ color: 0x8a6a48 }));
    side.position.set(-8, 3, 0); side.rotation.y = Math.PI / 2;
    env.add(room, lampM, side);
    const pm = new THREE.PMREMGenerator(renderer);
    scene.environment = keep(pm.fromScene(env, 0.04).texture);
    pm.dispose();
    env.traverse((o) => { o.geometry?.dispose(); o.material?.dispose(); });
  }
  scene.environmentIntensity = 0.55;
  const lamp = new THREE.DirectionalLight(0xfff1d6, 2.3);
  lamp.position.set(1.4, 9, 3.2);
  lamp.castShadow = true;
  lamp.shadow.mapSize.set(1024, 1024);
  lamp.shadow.bias = -0.0004; lamp.shadow.normalBias = 0.015; lamp.shadow.radius = 5;
  scene.add(lamp, lamp.target, new THREE.HemisphereLight(0x9fd6bf, 0x2a160c, 0.35));

  const camera = new THREE.PerspectiveCamera(30, 1, 0.1, 100);
  camera.position.set(0, 10.2, 7.8);
  camera.lookAt(0, 0, 0.4);

  const canvasTex = (w, h, paint, srgb = true) => {
    const c = document.createElement("canvas"); c.width = w; c.height = h; paint(c.getContext("2d"), w, h);
    const t = keep(new THREE.CanvasTexture(c)); if (srgb) t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4; return t;
  };

  // ── Matières peintes dans la page (0 ko à télécharger) ──
  const feltTex = canvasTex(1024, 512, (g, w, h) => {
    g.fillStyle = "#105548"; g.fillRect(0, 0, w, h);
    const weave = [0, 4, 4, 0, -4, -4];
    const img = g.getImageData(0, 0, w, h), d = img.data;
    for (let i = 0; i < d.length; i += 4) { const n = (Math.random() - 0.5) * 27 + weave[(i / 4 + 2 * Math.floor(i / (4 * w))) % 6]; d[i] += n; d[i + 1] += n; d[i + 2] += n; }
    g.putImageData(img, 0, 0);
    const pool = g.createRadialGradient(w * 0.5, h * 0.44, 10, w / 2, h / 2, w * 0.56);
    pool.addColorStop(0, "rgba(47,153,119,.62)"); pool.addColorStop(0.46, "rgba(0,0,0,0)"); pool.addColorStop(1, "rgba(5,24,18,.75)");
    g.fillStyle = pool; g.fillRect(0, 0, w, h);
  });
  const feltMat = keep(new THREE.MeshStandardMaterial({ map: feltTex, roughness: 1, metalness: 0 }));
  const repeat = (t, x, y) => { t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(x, y); return t; };
  const grain = repeat(canvasTex(256, 256, (g, w, h) => {
    g.fillStyle = "#808080"; g.fillRect(0, 0, w, h);
    for (let i = 0; i < 2600; i++) { const v = 100 + Math.random() * 60 | 0; g.fillStyle = `rgba(${v},${v},${v},.55)`; g.beginPath(); g.arc(Math.random() * w, Math.random() * h, 0.6 + Math.random() * 1.6, 0, 7); g.fill(); }
  }, false), 3, 3);
  const leatherTex = repeat(canvasTex(256, 256, (g, w, h) => {
    g.fillStyle = "#211c20"; g.fillRect(0, 0, w, h);
    for (let i = 0; i < 900; i++) { g.fillStyle = Math.random() < 0.5 ? "rgba(0,0,0,.12)" : "rgba(120,60,40,.10)"; g.beginPath(); g.arc(Math.random() * w, Math.random() * h, 2 + Math.random() * 6, 0, 7); g.fill(); }
      // Surpiqûre en fil de lin dans une gorge sombre.
    g.fillStyle = "#100e12"; g.fillRect(0, 76, w, 14);
    g.fillStyle = "#b99464";
    for (let x = 0; x < w; x += 64) g.fillRect(x + 6, 79, 45, 7);
  }), 1, 1);
  const leather = keep(new THREE.MeshStandardMaterial({ map: leatherTex, bumpMap: grain, bumpScale: 0.12, roughness: 0.42, metalness: 0, envMapIntensity: 1.6 }));
  const woodTex = repeat(canvasTex(512, 64, (g, w, h) => {
    const lg = g.createLinearGradient(0, 0, 0, h); lg.addColorStop(0, "#4a2a12"); lg.addColorStop(0.5, "#7a4d26"); lg.addColorStop(1, "#43250f");
    g.fillStyle = lg; g.fillRect(0, 0, w, h);
    for (let i = 0; i < 40; i++) { const y = Math.random() * h; g.strokeStyle = `rgba(${40 + Math.random() * 30 | 0},20,8,${0.15 + Math.random() * 0.25})`; g.lineWidth = 0.6 + Math.random() * 1.6;
      g.beginPath(); g.moveTo(0, y); for (let x = 0; x <= w; x += 32) g.lineTo(x, y + Math.sin(x / 60 + i) * 3); g.stroke(); }
      g.fillStyle = "#edc57d"; g.fillRect(0, 5, w, 8); g.fillRect(0, 52, w, 4);
  }), 1, 1);
  const wood = keep(new THREE.MeshPhysicalMaterial({ map: woodTex, roughness: 0.38, metalness: 0, clearcoat: 0.8, clearcoatRoughness: 0.18 }));
  const ink = keep(new THREE.MeshBasicMaterial({ color: 0xe9cc8a, transparent: true, opacity: 0.46, depthWrite: false }));
  const shadowTex = canvasTex(128, 128, (g, w) => {
    const r = g.createRadialGradient(w / 2, w / 2, 3, w / 2, w / 2, w / 2);
    r.addColorStop(0, "rgba(0,0,0,.6)"); r.addColorStop(0.55, "rgba(0,0,0,.26)"); r.addColorStop(1, "rgba(0,0,0,0)");
    g.fillStyle = r; g.fillRect(0, 0, w, w);
  }, false);
  const shadowMat = keep(new THREE.MeshBasicMaterial({ map: shadowTex, transparent: true, depthWrite: false }));

  // Jetons : cylindre de 28 côtés (rayon et hauteur 1, mis à l'échelle par instance), tranche à plots, face à anneau ;
  // une InstancedMesh par couleur (5 appels de dessin pour toutes les piles).
  const chipGeo = keep(new THREE.CylinderGeometry(1, 1, 1, 32, 1));
  const MAX = 260, chipMesh = {};
  for (const [k, [base, spot]] of Object.entries(COLORS)) {
    const sideT = canvasTex(512, 32, (g, w, h) => {
      g.fillStyle = base; g.fillRect(0, 0, w, h);
      for (let i = 0; i < 8; i++) { g.fillStyle = spot; g.fillRect(i * w / 8 + 22, 0, 20, h); }
      g.fillStyle = "rgba(255,255,255,.2)"; g.fillRect(0, 2, w, 2); g.fillStyle = "rgba(0,0,0,.28)"; g.fillRect(0, h - 4, w, 4);
    });
    const topT = canvasTex(256, 256, (g, w) => {
      const c = w / 2; g.fillStyle = base; g.fillRect(0, 0, w, w);
      g.fillStyle = spot; for (let i = 0; i < 8; i++) { g.save(); g.translate(c, c); g.rotate((i + 0.5) * Math.PI / 4); g.fillRect(-16, -c, 32, 36); g.restore(); }
      g.beginPath(); g.arc(c, c, c * 0.62, 0, 7); g.fillStyle = "rgba(0,0,0,.18)"; g.fill();
      g.beginPath(); g.arc(c, c, c * 0.56, 0, 7); g.fillStyle = spot; g.fill();
      g.beginPath(); g.arc(c, c, c * 0.48, 0, 7); g.fillStyle = base; g.fill();
      g.strokeStyle = "rgba(255,255,255,.25)"; g.lineWidth = 3; g.beginPath(); g.arc(c, c, c * 0.4, 0, 7); g.stroke();
      g.fillStyle = spot; g.font = "bold 84px serif"; g.textAlign = "center"; g.fillText("♠", c, c + 28);
    });
    const mSide = keep(new THREE.MeshStandardMaterial({ map: sideT, roughness: 0.38 })), mTop = keep(new THREE.MeshStandardMaterial({ map: topT, roughness: 0.32 }));
    const m = new THREE.InstancedMesh(chipGeo, [mSide, mTop, mTop], MAX); m.count = 0; m.frustumCulled = false; m.castShadow = true; scene.add(m); chipMesh[k] = m;
  }
  const shadows = new THREE.InstancedMesh(keep(new THREE.PlaneGeometry(1, 1).rotateX(-Math.PI / 2)), shadowMat, 64);
  shadows.count = 0; shadows.frustumCulled = false; scene.add(shadows);

  // Cartes en vol : plan arrondi, face et dos peints (seules les faces publiques ou les miennes passent ici), tranche ivoire.
  const rr = new THREE.Shape(); { const w = 0.5, h = 0.7, r = 0.07; rr.moveTo(-w + r, -h); rr.lineTo(w - r, -h); rr.quadraticCurveTo(w, -h, w, -h + r);
    rr.lineTo(w, h - r); rr.quadraticCurveTo(w, h, w - r, h); rr.lineTo(-w + r, h); rr.quadraticCurveTo(-w, h, -w, h - r); rr.lineTo(-w, -h + r); rr.quadraticCurveTo(-w, -h, -w + r, -h); }
  const faceGeo = keep(new THREE.ShapeGeometry(rr, 4)); remapUV(faceGeo, 0.5, 0.7);
  const edgeGeo = keep(new THREE.ExtrudeGeometry(rr, { depth: 0.02, bevelEnabled: false, curveSegments: 4 })); edgeGeo.translate(0, 0, -0.01);
  const backTex = canvasTex(256, 358, (g, w, h) => {
    g.fillStyle = "#fbf5e6"; g.fillRect(0, 0, w, h); g.fillStyle = "#5b1d24"; g.fillRect(12, 12, w - 24, h - 24);
    g.strokeStyle = "rgba(243,216,140,.35)"; g.lineWidth = 2;
    for (let i = -h; i < w + h; i += 18) { g.beginPath(); g.moveTo(i, 12); g.lineTo(i + h, h - 12); g.stroke(); }
    g.strokeStyle = "rgba(243,216,140,.6)"; g.lineWidth = 3; g.strokeRect(20, 20, w - 40, h - 40);
  });
  const backMat = keep(new THREE.MeshStandardMaterial({ map: backTex, roughness: 0.55 }));
  const edgeMat = keep(new THREE.MeshStandardMaterial({ color: 0xe8dfc8, roughness: 0.6 }));
  const faces = new Map();
  const faceMat = (id) => {
    if (faces.has(id)) return faces.get(id);
    const s = id.slice(-1), r = id.slice(0, -1) === "T" ? "10" : id.slice(0, -1), red = s === "H" || s === "D";
    const t = canvasTex(256, 358, (g, w, h) => {
      g.fillStyle = "#fbf5e6"; g.fillRect(0, 0, w, h); g.fillStyle = red ? "#b3263a" : "#16241f";
      g.font = '800 92px "Bricolage Grotesque", system-ui, sans-serif'; g.textAlign = "center"; g.fillText(r, 70, 96);
      g.font = "56px system-ui, sans-serif"; g.fillText(SUIT[s] || "", 70, 152);  // index rang + couleur
      g.font = "130px system-ui, sans-serif"; g.textAlign = "right"; g.fillText(SUIT[s] || "", w - 18, h - 26);
    });
    // Un peu de lumière propre : une face en vol a l'éclat de la même carte posée (DOM), pas 80 % (flash au retournement).
    const m = keep(new THREE.MeshStandardMaterial({ map: t, roughness: 0.5, emissive: 0xffffff, emissiveMap: t, emissiveIntensity: 0.28 }));
    faces.set(id, m); return m;
  };
  const cardPool = [];
  function cardAt(i) {
    while (cardPool.length <= i) {
      const holder = new THREE.Group(), tilt = new THREE.Group(), flip = new THREE.Group();
      const face = new THREE.Mesh(faceGeo, backMat); face.position.z = 0.011;
      const back = new THREE.Mesh(faceGeo, backMat); back.rotation.y = Math.PI; back.position.z = -0.011;
      face.castShadow = back.castShadow = true;
      flip.add(face, back, new THREE.Mesh(edgeGeo, edgeMat)); tilt.rotation.x = -Math.PI / 2; tilt.add(flip); holder.add(tilt);
      const sh = new THREE.Mesh(shadows.geometry, shadowMat); sh.frustumCulled = false; scene.add(sh);
      holder.userData = { face, flip, sh }; scene.add(holder); cardPool.push(holder);
    }
    return cardPool[i];
  }

  // ── Calage : pixels du plateau → plan de la table ──
  const ray = new THREE.Raycaster(), plane = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0), ndc = new THREE.Vector2(), hit = new THREE.Vector3();
  let W = 1, H = 1, wpp = 0.01, tableMeshes = [];
  function toWorld(x, y) {
    ndc.set((x / W) * 2 - 1, 1 - (y / H) * 2);
    ray.setFromCamera(ndc, camera);
    return ray.ray.intersectPlane(plane, hit) ? hit.clone() : new THREE.Vector3();
  }
  function toScreen(v) { const p = v.clone().project(camera); return { x: (p.x + 1) / 2 * W, y: (1 - p.y) / 2 * H }; }
  // Contour d'une pilule (rectangle aux bouts ronds) en pixels → points du plan (forme Three.js : x, -z).
  function pill(r, inset) {
    const x0 = r.x + inset, y0 = r.y + inset, w = r.w - 2 * inset, h = r.h - 2 * inset, rad = Math.min(h, w) / 2, pts = [];
    const arc = (cx, cy, a0, a1) => { for (let k = 0; k <= 14; k++) { const a = a0 + (a1 - a0) * (k / 14); pts.push([cx + rad * Math.cos(a), cy + rad * Math.sin(a)]); } };
    arc(x0 + w - rad, y0 + h - rad, 0, Math.PI / 2);
    arc(x0 + rad, y0 + h - rad, Math.PI / 2, Math.PI);
    arc(x0 + rad, y0 + rad, Math.PI, Math.PI * 1.5);
    arc(x0 + w - rad, y0 + rad, Math.PI * 1.5, Math.PI * 2);
    return pts.map(([x, y]) => { const p = toWorld(x, y); return new THREE.Vector2(p.x, -p.z); });
  }
  function layout() {
    W = Math.max(1, table.clientWidth); H = Math.max(1, table.clientHeight);
    renderer.setSize(W, H, false);
    camera.aspect = W / H; camera.updateProjectionMatrix(); camera.updateMatrixWorld();
    const t = table.getBoundingClientRect(), f = felt.getBoundingClientRect();
    const r = { x: f.left - t.left, y: f.top - t.top, w: f.width, h: f.height };
    const c = toWorld(r.x + r.w / 2, r.y + r.h / 2), c1 = toWorld(r.x + r.w / 2 + 1, r.y + r.h / 2);
    wpp = c.distanceTo(c1);
    tableMeshes.forEach((m) => { scene.remove(m); m.geometry.dispose(); });
    const shape = (pts) => new THREE.Shape(pts);
    // Balayage d'un profil autour du tapis. U suit la longueur du bord,
    // V suit le profil. Le veinage et la couture tournent avec les coins.
    function band(profile, period) {
      const rows = profile.map(([inset]) => pill(r, inset));
      const n = rows[0].length, stride = n + 1;
      const pos = [], uv = [], idx = [], dist = [0];
      for (let i = 1; i <= n; i++) dist.push(dist[i-1] + rows[0][i-1].distanceTo(rows[0][i % n]));
      const repeats = Math.max(1, Math.round(dist[n] / (period * wpp)));
      rows.forEach((row, j) => {
        for (let i = 0; i <= n; i++) {
          const p = row[i % n], a = j * stride + i;
          pos.push(p.x, profile[j][1] * wpp, -p.y);
          uv.push(dist[i] / dist[n] * repeats, 1 - profile[j][2]);
          if (j && i) idx.push(a-stride-1, a-1, a, a-stride-1, a, a-stride);
        }
      });
      const geo = new THREE.BufferGeometry();
      geo.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
      geo.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
      geo.setIndex(idx); geo.computeVertexNormals();
      return geo;
    }
    const feltG = new THREE.ShapeGeometry(shape(pill(r, 20)));
    feltG.rotateX(-Math.PI / 2); remapUVxz(feltG);
    const woodG = band([[9,0,0],[11,2,0.06],[20,2,0.94],[22,0,1]], 108);
    const railG = band([[-11,-2,0],[-11,5,0.1],[-10,9,0.17],[-8,11,0.23],
      [-5,12.5,0.31],[0,13,0.46],[5,12.5,0.62],[8,11,0.73],[10,8,0.83],
      [11,5,0.9],[11,0,1]], 30);
    const feltM = new THREE.Mesh(feltG, feltMat), woodM = new THREE.Mesh(woodG, wood), railM = new THREE.Mesh(railG, leather);
    feltM.receiveShadow = woodM.receiveShadow = true; railM.castShadow = woodM.castShadow = true;
    tableMeshes = [feltM, woodM, railM];
    const line = Math.min(42, Math.min(r.w, r.h) * 0.18);
    if (line > 23) {
      const print = band([[line,0.07,0],[line+1.3,0.07,1]], 100);
      tableMeshes.push(new THREE.Mesh(print, ink));
    }
    // ombres calées sur la table (boîte de la lampe)
    const box = new THREE.Box3().setFromObject(railM), cx = (box.min.x + box.max.x) / 2, cz = (box.min.z + box.max.z) / 2;
    const half = Math.max(box.max.x - box.min.x, box.max.z - box.min.z) * 0.62, sc2 = lamp.shadow.camera;
    lamp.target.position.set(cx, 0, cz); lamp.position.set(cx + 1.4, 9, cz + 3.2);
    Object.assign(sc2, { left: -half, right: half, top: half, bottom: -half, near: 1, far: 20 }); sc2.updateProjectionMatrix();
    tableMeshes.forEach((m) => scene.add(m));
    render();
  }

  // ── Dessin à la demande ──
  const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), up = new THREE.Vector3(0, 1, 0), sc = new THREE.Vector3(), pv = new THREE.Vector3();
  let piles = [], flying = [], cw = 40;
  function draw(p, cs, cardPx) {
    piles = p; flying = cs; cw = cardPx || cw;
    for (const k in chipMesh) chipMesh[k].count = 0;
    shadows.count = 0;
    const R = 13 * wpp, Hc = 3.5 * wpp;
    piles.forEach((pile, si) => {
      if (pile.alpha <= 0.02) return;
      const w = toWorld(pile.x, pile.y), lift = (pile.lift || 0) * wpp, n = pile.chips.length;
      pile.chips.forEach((col, c) => {
        const mesh = chipMesh[col]; if (mesh.count >= MAX) return;
        const jx = Math.sin(si * 7 + c * 3.1) * 0.06 * R, jz = Math.cos(si * 5 + c * 2.3) * 0.06 * R;
        const lag = lift * (c / Math.max(1, n)) * 0.3;  // la pile s'étire un peu en glissant : on sent la poussée
        q.setFromAxisAngle(up, si * 1.3 + c * 0.7);
        m4.compose(pv.set(w.x + jx, Hc / 2 + c * Hc + lift + lag, w.z + jz), q, sc.set(R, Hc * 0.96, R));
        mesh.setMatrixAt(mesh.count++, m4);
      });
      if (shadows.count < 64) {
        const s = 1 - Math.min(0.35, (pile.lift || 0) / 40);
        q.identity(); m4.compose(pv.set(w.x, 0.003, w.z), q, sc.set(R * 3.2 * s, 1, R * 3.2 * s));
        shadows.setMatrixAt(shadows.count++, m4);
      }
    });
    for (const k in chipMesh) chipMesh[k].instanceMatrix.needsUpdate = true;
    shadows.instanceMatrix.needsUpdate = true;
    cardPool.forEach((h) => { h.visible = false; h.userData.sh.visible = false; });
    flying.forEach((c, i) => {
      const h = cardAt(i), w = toWorld(c.x, c.y), s = (cw * c.scale) * wpp;
      h.visible = c.alpha > 0.02;
      h.position.set(w.x, 0.02 + (c.lift || 0) * wpp, w.z);
      h.rotation.y = -(c.rot || 0) * Math.PI / 180;
      h.scale.setScalar(s);
      h.userData.face.material = c.face ? faceMat(c.face) : backMat;
      h.userData.flip.rotation.y = Math.PI * (1 - (c.face ? c.flip : 0));
      const sh = h.userData.sh; sh.visible = h.visible; sh.position.set(w.x, 0.003, w.z + 0.05 * s); sh.scale.set(s * 1.6, 1, s * 2);
    });
    render();
  }
  function render() { budget(performance.now()); renderer.render(scene, camera); }
  function warm(ms) {
    lamp.color.set(0xffe2b0); lamp.intensity = 2.6; render();
    setTimeout(() => { lamp.color.set(0xfff1d6); lamp.intensity = 2.3; render(); }, ms);
  }

  canvas.addEventListener("webglcontextlost", (e) => { e.preventDefault(); opts.lost?.(); });
  layout();
  // Appareil lent : 12 images d'essai ; médiane > 24 ms → repli 2D (la 3D n'est que l'habillage).
  const times = [];
  for (let i = 0; i < 12; i++) { const t0 = performance.now(); renderer.render(scene, camera); renderer.getContext().finish?.(); times.push(performance.now() - t0); }
  times.sort((a, b) => a - b);
  if (times[6] > 24) { dispose(); return null; }
  if (times[6] > 20) renderer.setPixelRatio(1);
  function dispose() {
    tableMeshes.forEach((m) => m.geometry.dispose());
    Object.values(chipMesh).forEach((m) => m.dispose());
    shadows.dispose();
    disposables.forEach((d) => d.dispose?.());
    renderer.dispose();
  }
  // Contrôle du calage (tests) : un point du plateau, projeté sur la table puis reprojeté à l'écran.
  const probe = (x, y) => toScreen(toWorld(x, y));
  const info = () => ({ calls: renderer.info.render.calls, triangles: renderer.info.render.triangles, dpr: renderer.getPixelRatio() });
  return { draw, layout, warm, dispose, probe, info };
}

function remapUV(geo, hw, hh) {
  const p = geo.attributes.position, uv = geo.attributes.uv;
  for (let i = 0; i < uv.count; i++) uv.setXY(i, (p.getX(i) + hw) / (2 * hw), (p.getY(i) + hh) / (2 * hh));
  uv.needsUpdate = true;
}
function remapUVxz(geo) {
  geo.computeBoundingBox();
  const b = geo.boundingBox, p = geo.attributes.position, uv = geo.attributes.uv;
  for (let i = 0; i < uv.count; i++) uv.setXY(i, (p.getX(i) - b.min.x) / (b.max.x - b.min.x), 1 - (p.getZ(i) - b.min.z) / (b.max.z - b.min.z));
  uv.needsUpdate = true;
}

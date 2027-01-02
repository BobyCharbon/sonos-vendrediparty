// 🂡 Poker, scène 3D (30.12) : feutrine, rebord en cuir et liseré de bois, lampe basse, vraies piles de jetons (épaisseur,
// reflets) et cartes en vol. Le plateau HTML fait foi par-dessus : la scène ne dessine que la matière, calée sur lui.
// Calage : le contour du tapis DOM (pilule) est relevé en pixels puis projeté sur le plan de la table (rayons depuis la
// caméra) : la table 3D tombe exactement sous le plateau HTML, à toute taille d'écran. Rendu à la demande seulement.
import * as THREE from "./vendor/three/three.module.min.js";
import { renderBudget } from "./render-budget.js";

const SUIT = { H: "♥", D: "♦", S: "♠", C: "♣" };

export async function createScene(canvas, table, felt, opts = {}) {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: "high-performance" });
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.05;
  renderer.setClearColor(0x000000, 0);
  renderer.shadowMap.enabled = true;  // vraies ombres douces : rebord sur le tapis, piles, cartes (rendu à la demande)
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  // Densité native jusqu'à 3× sur iPhone, 2× sur un bureau 1920 × 1080.
  // Plafond UHD en nombre de pixels, indépendant du format et du sens de l'écran.
  let budget, lastDensity = 0;
  function resolution(w, h) {
    const cap = Math.min(3, Math.sqrt(3840 * 2160 / (w * h)), renderer.capabilities.maxTextureSize / Math.max(w, h));
    const density = Math.min(devicePixelRatio || 1, cap);
    if (density !== lastDensity) {
      lastDensity = density;
      budget = renderBudget(renderer, density);
    }
  }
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

  // Un projecteur au-dessus du joueur actif, puis du gagnant. Pour un partage
  // on éclaire le centre, sans privilégier une place.
  const keyLight = new THREE.PointLight(0x58ffca, 0);
  scene.add(keyLight);
  function focus() {
    const wins = table.querySelectorAll(opts.winners || ".pk-seat.pk-win");
    const me = table.parentElement.querySelector(opts.player || ".pk-who");
    const won = wins.length || me?.classList.contains("pk-win");
    const local = me?.classList.contains(won ? "pk-win" : "pk-turn");
    const seat = won ? wins[0] : table.querySelector(opts.active || ".pk-seat.pk-turn");
    if (!local && !seat) { keyLight.intensity = 0; return; }
    const split = wins.length + Number(!!me?.classList.contains("pk-win")) > 1;
    const t = table.getBoundingClientRect(), f = felt.getBoundingClientRect();
    const x = f.left - t.left + f.width / 2, y = f.top - t.top + f.height / 2;
    const a = seat?.querySelector(opts.anchor || ".pk-av").getBoundingClientRect();
    const target = split ? toWorld(x, y) : local ? toWorld(x, y + f.height * .38)
      : toWorld(x * .24 + (a.left - t.left + a.width / 2) * .76, y * .24 + (a.top - t.top + a.height / 2) * .76);
    const h = Math.max(.25, wpp * Math.min(f.width, f.height) * .24);
    keyLight.position.set(target.x, h, target.z);
    keyLight.distance = 2.25 * h;
    keyLight.intensity = 2.4 * h * h;
    keyLight.color.set(won || local ? 0xffc457 : 0x58ffca);
  }

  const camera = new THREE.PerspectiveCamera(30, 1, 0.1, 100);
  camera.position.set(0, 10.2, 7.8);
  camera.lookAt(0, 0, 0.4);

  const canvasTex = (w, h, paint, srgb = true) => {
    const c = document.createElement("canvas"); c.width = w; c.height = h; paint(c.getContext("2d"), w, h);
    const t = keep(new THREE.CanvasTexture(c)); if (srgb) t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4; return t;
  };

  // ── Matières peintes dans la page (0 ko à télécharger) ──
  const feltTex = canvasTex(1024, 1024, (g, w, h) => {
    g.fillStyle = "#0d5046"; g.fillRect(0, 0, w, h);
    const img = g.getImageData(0, 0, w, h), d = img.data;
    for (let i = 0; i < d.length; i += 4) { const n = (Math.random() - 0.5) * 16; d[i] += n; d[i + 1] += n; d[i + 2] += n; }
    g.putImageData(img, 0, 0);
    const pool = g.createRadialGradient(w * 0.5, h * 0.44, 10, w / 2, h / 2, w * 0.56);
    pool.addColorStop(0, "rgba(47,158,134,.48)"); pool.addColorStop(0.5, "rgba(0,0,0,0)"); pool.addColorStop(1, "rgba(5,24,18,.75)");
    g.fillStyle = pool; g.fillRect(0, 0, w, h);
    // Un fin jacquard dans le tissu. Les filets du tapis suivent le contour projeté,
    // plutôt que le rectangle de la texture, déformé sur les téléphones en portrait.
    g.strokeStyle = "rgba(146,228,191,.055)";
    g.beginPath();
    for (let x = -h; x < w + h; x += 38) {
      g.moveTo(x, 0); g.lineTo(x + h, h);
      g.moveTo(x, 0); g.lineTo(x - h, h);
    }
    g.stroke();
  });

  const repeat = (t, x, y) => { t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(x, y); return t; };
  const grain = repeat(canvasTex(256, 256, (g, w, h) => {
    g.fillStyle = "#808080"; g.fillRect(0, 0, w, h);
    for (let i = 0; i < 2600; i++) { const v = 100 + Math.random() * 60 | 0; g.fillStyle = `rgba(${v},${v},${v},.55)`; g.beginPath(); g.arc(Math.random() * w, Math.random() * h, 0.6 + Math.random() * 1.6, 0, 7); g.fill(); }
  }, false), 3, 3);
  // La trame répétée garde un grain fin même sur une table de 3840 pixels.
  const feltMat = keep(new THREE.MeshStandardMaterial({ map: feltTex, bumpMap: grain, bumpScale: .055, roughness: .93 }));
  const leatherTex = repeat(canvasTex(256, 256, (g, w, h) => {
    g.fillStyle = "#211e21"; g.fillRect(0, 0, w, h);
    for (let i = 0; i < 900; i++) { g.fillStyle = Math.random() < 0.5 ? "rgba(0,0,0,.12)" : "rgba(120,96,72,.09)"; g.beginPath(); g.arc(Math.random() * w, Math.random() * h, 2 + Math.random() * 6, 0, 7); g.fill(); }
  }), 3, 3);
  const leather = keep(new THREE.MeshStandardMaterial({ map: leatherTex, bumpMap: grain, bumpScale: 0.6, roughness: 0.42, metalness: 0, envMapIntensity: 1.6 }));
  const woodTex = repeat(canvasTex(512, 64, (g, w, h) => {
    const lg = g.createLinearGradient(0, 0, 0, h); lg.addColorStop(0, "#4a2a12"); lg.addColorStop(0.5, "#7a4d26"); lg.addColorStop(1, "#43250f");
    g.fillStyle = lg; g.fillRect(0, 0, w, h);
    for (let i = 0; i < 40; i++) { const y = Math.random() * h; g.strokeStyle = `rgba(${40 + Math.random() * 30 | 0},20,8,${0.15 + Math.random() * 0.25})`; g.lineWidth = 0.6 + Math.random() * 1.6;
      g.beginPath(); g.moveTo(0, y); for (let x = 0; x <= w; x += 32) g.lineTo(x, y + Math.sin(x / 60 + i) * 3); g.stroke(); }
  }), 4, 4);
  const wood = keep(new THREE.MeshPhysicalMaterial({ map: woodTex, roughness: 0.38, metalness: 0, clearcoat: 0.8, clearcoatRoughness: 0.18 }));
  const thread = keep(new THREE.LineDashedMaterial({ color:0xdebc81, transparent:true, opacity:.72 }));
  const brass = keep(new THREE.MeshStandardMaterial({ color: 0xf2c77a, metalness: .55, roughness: .32 }));
  const inlay = keep(new THREE.MeshBasicMaterial({ color: 0xe7d28d, transparent: true, opacity: .46 }));
  const shadowTex = canvasTex(128, 128, (g, w) => {
    const r = g.createRadialGradient(w / 2, w / 2, 3, w / 2, w / 2, w / 2);
    r.addColorStop(0, "rgba(0,0,0,.6)"); r.addColorStop(0.55, "rgba(0,0,0,.26)"); r.addColorStop(1, "rgba(0,0,0,0)");
    g.fillStyle = r; g.fillRect(0, 0, w, w);
  }, false);
  const shadowMat = keep(new THREE.MeshBasicMaterial({ map: shadowTex, transparent: true, depthWrite: false }));

  // Céramique teintée, six inserts et médaillon gravé. Un lot d'instances par couleur.
  const chipGeo = keep(new THREE.CylinderGeometry(1,1,1,64,1));
  const MAX = 260, chipMesh = {};
  for (const [k,[base,spot]] of Object.entries(window.PokerFx.colors)) {
    const sideT = canvasTex(768,64,(g,w,h) => {
      g.fillStyle = base; g.fillRect(0,0,w,h);
      for (let i=0;i<6;i++) {
        g.fillStyle = spot; g.fillRect(i*128+37,0,54,h);
        g.fillStyle = base; g.fillRect(i*128+59,0,10,h);
      }
      const sheen = g.createLinearGradient(0,0,0,h);
      sheen.addColorStop(0,"#ffffffaa"); sheen.addColorStop(.24,"#ffffff12");
      sheen.addColorStop(.65,"#00000035"); sheen.addColorStop(1,"#070311da");
      g.fillStyle=sheen; g.fillRect(0,0,w,h);
    });
    const topT = canvasTex(512,512,(g,w) => {
      const c=w/2;
      g.translate(c,c);
      const disk=(r,fill) => {
        g.beginPath(); g.arc(0,0,r,0,2*Math.PI); g.fillStyle=fill; g.fill();
      };
      const metal=g.createLinearGradient(-165,-165,160,160);
      ["#a85b1a","#ffe198","#fff6d2","#b06c20","#ffe6a1"].forEach((v,i)=>metal.addColorStop(i/4,v));
      disk(c,base);
      for(let j=0;j<6;j++) {
        g.rotate(Math.PI/3);
        g.fillStyle=spot;
        g.fillRect(-53,-c,106,82);
        g.fillStyle=base;
        g.fillRect(-9,-c,18,66);
        g.fillStyle=metal;
        g.fillRect(-9,-c+10,18,45);
        g.beginPath(); g.arc(107,-186,11,0,Math.PI*2); g.fill();
      }
      const bevel=g.createRadialGradient(0,0,226,0,0,c);
      bevel.addColorStop(0,"#fff0"); bevel.addColorStop(.6,"#fff4"); bevel.addColorStop(1,"#100923c0");
      disk(c,bevel);
      disk(181,"#120e24"); disk(170,metal); disk(152,base); disk(133,"#0b0d20");
      // Pique dessiné à la main pour que le centre reste lisible sur une petite mise.
      g.fillStyle=metal;
      g.beginPath(); g.moveTo(0,-100);
      g.bezierCurveTo(21,-62,85,-33,85,10);
      g.bezierCurveTo(85,58,39,66,16,34);
      g.quadraticCurveTo(16,69,55,96);
      g.lineTo(-55,96); g.quadraticCurveTo(-16,69,-16,34);
      g.bezierCurveTo(-39,66,-85,58,-85,10);
      g.bezierCurveTo(-85,-33,-21,-62,0,-100); g.fill();
      const glint=g.createLinearGradient(-c,-c,c,c);
      glint.addColorStop(0,"#ffffff7a"); glint.addColorStop(.45,"#ffffff00"); glint.addColorStop(1,"#10052855");
      disk(c,glint);
    });
    const mSide = keep(new THREE.MeshStandardMaterial({map:sideT,roughness:.48}));
    const mTop = keep(new THREE.MeshStandardMaterial({map:topT,roughness:.55,metalness:.09}));
    const m = new THREE.InstancedMesh(chipGeo,[mSide,mTop,mTop],MAX);
    m.count=0; m.frustumCulled=false; m.castShadow=true; scene.add(m); chipMesh[k]=m;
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
    const x0 = r.x + inset, y0 = r.y + inset, w = r.w - 2 * inset, h = r.h - 2 * inset, rad = Math.min(Math.min(h, w) / 2, (opts.cornerRadius || Infinity) - inset), pts = [];
    const steps = Math.max(24, Math.ceil(Math.sqrt(rad * renderer.getPixelRatio()) * 1.8));
    const arc = (cx, cy, a0, a1) => { for (let k = 0; k <= steps; k++) { const a = a0 + (a1 - a0) * (k / steps); pts.push([cx + rad * Math.cos(a), cy + rad * Math.sin(a)]); } };
    arc(x0 + w - rad, y0 + h - rad, 0, Math.PI / 2);
    arc(x0 + rad, y0 + h - rad, Math.PI / 2, Math.PI);
    arc(x0 + rad, y0 + rad, Math.PI, Math.PI * 1.5);
    arc(x0 + w - rad, y0 + rad, Math.PI * 1.5, Math.PI * 2);
    return pts.map(([x, y]) => { const p = toWorld(x, y); return new THREE.Vector2(p.x, -p.z); });
  }
  function layout() {
    W = Math.max(1, table.clientWidth); H = Math.max(1, table.clientHeight);
    resolution(W, H);
    renderer.setSize(W, H, false);
    camera.aspect = W / H; camera.updateProjectionMatrix(); camera.updateMatrixWorld();
    const t = table.getBoundingClientRect(), f = felt.getBoundingClientRect();
    const r = { x: f.left - t.left, y: f.top - t.top, w: f.width, h: f.height };
    const c = toWorld(r.x + r.w / 2, r.y + r.h / 2), c1 = toWorld(r.x + r.w / 2 + 1, r.y + r.h / 2);
    wpp = c.distanceTo(c1);
    tableMeshes.forEach((m) => { scene.remove(m); m.geometry.dispose(); });
    const shape = (pts) => new THREE.Shape(pts);
    const ring = (o, i) => { const sh = shape(pill(r, o)); sh.holes.push(new THREE.Path(pill(r, i))); return sh; };
    const rail = Math.min(2.4, Math.max(1, Math.min(r.w, r.h) / 490));
    grain.repeat.set(Math.max(2, W / 125), Math.max(2, H / 125));
    const inner = pill(r, 18 * rail);
    const feltG = new THREE.ShapeGeometry(shape(inner)); feltG.rotateX(-Math.PI / 2); remapUVxz(feltG);
    // liseré de bois verni, à peine en relief, entre le tapis et le coussin
    const woodG = new THREE.ExtrudeGeometry(ring(2 * rail, 21.5 * rail), { depth: 1.6 * wpp, bevelEnabled: true, bevelThickness: 0.8 * wpp, bevelSize: 0.6 * wpp, bevelSegments: 2, curveSegments: 4 });
    woodG.rotateX(-Math.PI / 2);
    if (opts.decor) remapUVxz(woodG);
    // coussin de cuir : haut, bombé (biseau arrondi), il déborde du plateau comme une vraie table
    const b = 5 * wpp * rail;
    const railG = new THREE.ExtrudeGeometry(ring(-4 * rail, 7 * rail), { depth: 5 * wpp * rail, bevelEnabled: true, bevelThickness: b, bevelSize: b, bevelSegments: 6, curveSegments: 5 });
    railG.rotateX(-Math.PI / 2);
    const feltM = new THREE.Mesh(feltG, feltMat), woodM = new THREE.Mesh(woodG, wood), railM = new THREE.Mesh(railG, leather);
    feltM.receiveShadow = woodM.receiveShadow = true; railM.castShadow = woodM.castShadow = true;
    const trim = (outer, width, height, material) => {
      const mesh = new THREE.Mesh(new THREE.ShapeGeometry(ring(outer, outer + width)), material);
      mesh.rotation.x = -Math.PI / 2;
      mesh.position.y = height * wpp;
      return mesh;
    };
    const seam = pill(r, 2 * rail).map(pt => new THREE.Vector3(pt.x, 10.1 * wpp * rail, -pt.y));
    seam.push(seam[0]);
    thread.dashSize = 3.2 * wpp * rail;
    thread.gapSize = 2.1 * wpp * rail;
    const stitches = new THREE.Line(new THREE.BufferGeometry().setFromPoints(seam), thread);
    stitches.computeLineDistances();
    tableMeshes = [feltM, woodM, railM, stitches, trim(19.8 * rail, 2 * rail, 2.6, brass),
      trim(30 * rail, 1.1 * rail, .1, inlay), trim(33 * rail, .45 * rail, .1, inlay)];
    // ombres calées sur la table (boîte de la lampe)
    const box = new THREE.Box3().setFromObject(railM), cx = (box.min.x + box.max.x) / 2, cz = (box.min.z + box.max.z) / 2;
    const half = Math.max(box.max.x - box.min.x, box.max.z - box.min.z) * 0.62, sc2 = lamp.shadow.camera;
    lamp.target.position.set(cx, 0, cz); lamp.position.set(cx + 1.4, 9, cz + 3.2);
    Object.assign(sc2, { left: -half, right: half, top: half, bottom: -half, near: 1, far: 20 }); sc2.updateProjectionMatrix();
    tableMeshes.forEach((m) => scene.add(m));
    focus();
    render();
  }

  // ── Dessin à la demande ──
  const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), up = new THREE.Vector3(0, 1, 0), sc = new THREE.Vector3(), pv = new THREE.Vector3();
  let piles = [], flying = [], cw = 40;
  function draw(p, cs, cardPx) {
    piles = p; flying = cs; cw = cardPx || cw;
    for (const k in chipMesh) chipMesh[k].count = 0;
    shadows.count = 0;
    const R = (opts.decor ? Math.min(20, Math.max(14.5, W / 45)) : 13) * wpp, Hc = R * .29;
    piles.forEach((pile, si) => {
      if (pile.alpha <= 0.02) return;
      const w = toWorld(pile.x, pile.y), lift = (pile.lift || 0) * wpp, n = pile.chips.length;
      pile.chips.forEach((col, c) => {
        const mesh = chipMesh[col]; if (mesh.count >= MAX) return;
        const jx = Math.sin(si * 7 + c * 3.1) * 0.06 * R, jz = Math.cos(si * 5 + c * 2.3) * 0.06 * R;
        const lag = lift * (c / Math.max(1, n)) * 0.3;  // la pile s'étire un peu en glissant : on sent la poussée
        // En vol, les jetons du haut tournent un peu plus que ceux du bas.
        q.setFromAxisAngle(up, (c === n-1 ? Math.PI/2 : si * 1.3 + c * .7) + (pile.lift || 0) * (.045 + .005 * c));
        m4.compose(pv.set(w.x + jx, Hc / 2 + c * Hc + lift + lag, w.z + jz), q, sc.set(R, Hc * 0.96, R));
        mesh.setMatrixAt(mesh.count++, m4);
      });
      if (shadows.count < 64) {
        const s = 1 - Math.min(0.35, (pile.lift || 0) / 40);
        q.identity(); m4.compose(pv.set(w.x+R*.12, 0.003, w.z+R*.23), q, sc.set(R * 3.2 * s, 1, R * 3.2 * s));
        shadows.setMatrixAt(shadows.count++, m4);
      }
    });
    for (const k in chipMesh) chipMesh[k].instanceMatrix.needsUpdate = true;
    shadows.instanceMatrix.needsUpdate = true;
    cardPool.forEach((h) => { h.visible = false; h.userData.sh.visible = false; });
    flying.forEach((c, i) => {
      const h = cardAt(i), w = toWorld(c.x, c.y), s = (cw * c.scale) * wpp;
      h.visible = c.alpha > 0.02;
      // Soulever le centre de la demi-largeur projetée pendant le retournement.
      // Sans cette correction, le bord inférieur traverse la feutrine à mi-course.
      const rise = .5 * s * Math.sin(Math.PI * c.flip);
      const lift = (c.lift || 0) * wpp + rise;
      h.position.set(w.x, .02 + lift, w.z);
      h.rotation.x = Math.min(.17, (c.lift || 0) * .014);
      h.rotation.y = -(c.rot || 0) * Math.PI / 180;
      h.scale.setScalar(s);
      h.userData.face.material = c.face ? faceMat(c.face) : backMat;
      h.userData.flip.rotation.y = Math.PI * (1 - (c.face ? c.flip : 0));
      const sh = h.userData.sh; sh.visible = h.visible; sh.position.set(w.x - .14 * lift, .003, w.z - .3 * lift);
      sh.rotation.y = h.rotation.y;
      sh.scale.set(s * (1.6 - .85 * Math.sin(Math.PI * c.flip)), 1, s * 2);
    });
    render();
  }
  function render() { budget(performance.now()); renderer.render(scene, camera); }
  let warmTimer;
  function warm(ms) {
    clearTimeout(warmTimer);
    lamp.color.set(0xffe2b0); lamp.intensity = 2.6; render();
    warmTimer = setTimeout(() => { lamp.color.set(0xfff1d6); lamp.intensity = 2.3; render(); }, ms);
  }

  canvas.addEventListener("webglcontextlost", (e) => { e.preventDefault(); opts.lost?.(); });
  layout();
  // Appareil lent : 12 images d'essai ; médiane > 24 ms → repli 2D (la 3D n'est que l'habillage).
  const times = [];
  // Ne pas bloquer les touchers pendant les douze mesures GPU.
  for (let i = 0; i < 12; i++) {
    await new Promise(resolve => requestAnimationFrame(resolve));
    if (!canvas.isConnected || renderer.getContext().isContextLost()) { dispose(); return null; }
    const t0 = performance.now();
    renderer.render(scene, camera);
    renderer.getContext().finish?.();
    times.push(performance.now() - t0);
  }
  times.sort((a, b) => a - b);
  // Mesurer à nouveau à densité réduite avant de renoncer à la 3D.
  if (times[6] > 20 && renderer.getPixelRatio() > 1) {
    budget = renderBudget(renderer, 1);
    const start = performance.now();
    renderer.render(scene, camera);
    renderer.getContext().finish?.();
    if (performance.now() - start > 40) { dispose(); return null; }
  } else if (times[6] > 24) { dispose(); return null; }
  function dispose() {
    clearTimeout(warmTimer);
    tableMeshes.forEach((m) => m.geometry.dispose());
    Object.values(chipMesh).forEach((m) => m.dispose());
    shadows.dispose();
    disposables.forEach((d) => d.dispose?.());
    renderer.dispose();
  }
  // Contrôle du calage (tests) : un point du plateau, projeté sur la table puis reprojeté à l'écran.
  const probe = (x, y) => toScreen(toWorld(x, y));
  const info = () => ({ calls: renderer.info.render.calls, triangles: renderer.info.render.triangles, dpr: renderer.getPixelRatio() });
  // On réutilise les tampons et la scène en cours, même pendant une distribution.
  function setDecor(d) {
    if (!d) return;
    const c = feltTex.image, g = c.getContext("2d"), w = c.width, h = c.height;
    const pool = g.createRadialGradient(w*.5,h*.43,0,w*.5,h*.5,w*.61);
    pool.addColorStop(0,d.light); pool.addColorStop(.52,d.base); pool.addColorStop(1,d.dark);
    g.fillStyle = pool;
    g.fillRect(0,0,w,h);
    g.save();
    g.strokeStyle = d.trim;
    g.globalAlpha = d.id === "diamond" ? .105 : .055;
    g.lineWidth = 1.5;
    g.beginPath();
    for (let x = -w; x < w*2; x += d.id === "diamond" ? 64 : 40) {
      if (d.id === "royal") {
        for (let y = -40; y <= h; y += 80) {
          g.moveTo(x,y); g.bezierCurveTo(x+52,y+30,x-52,y+50,x,y+80);
          g.bezierCurveTo(x+52,y+50,x-52,y+30,x,y);
        }
      } else if (d.neon) {
        g.moveTo(w/2,h/2); g.lineTo(x,0);
        g.moveTo(w/2,h/2); g.lineTo(x,h);
      } else {
        g.moveTo(x,0); g.lineTo(x+h,h);
        g.moveTo(x,0); g.lineTo(x-h,h);
      }
    }
    g.stroke();
    g.globalAlpha = .15;
    g.globalCompositeOperation = "overlay";
    for (let x=0;x<w;x+=256) for (let y=0;y<h;y+=256) g.drawImage(grain.image,x,y);
    g.restore();
    feltTex.needsUpdate = true;

    const wc = woodTex.image, wg = wc.getContext("2d");
    woodTex.repeat.set(1,1);
    const gloss = wg.createLinearGradient(0,0,d.neon ? 22 : 0,wc.height);
    gloss.addColorStop(0,d.dark); gloss.addColorStop(.44,d.rail);
    gloss.addColorStop(.55,d.neon ? "#9ba8cd" : d.rail); gloss.addColorStop(1,d.dark);
    wg.fillStyle = gloss; wg.fillRect(0,0,wc.width,wc.height);
    wg.strokeStyle = d.neon ? "#ffffff24" : "#1d070744";
    for (let i=0;i<42;i++) {
      const y = Math.random()*wc.height;
      wg.beginPath(); wg.moveTo(0,y);
      for (let x=0;x<=wc.width;x+=16) wg.lineTo(x,y+(d.neon ? 0 : Math.sin(x/56+i)*3));
      wg.stroke();
    }
    woodTex.needsUpdate = true;
    wood.metalness = d.neon ? .68 : .04;
    leather.color.set(d.id === "royal" ? "#ff7070" : d.id === "monte" ? "#ffbb87" : "#edefff");
    brass.color.set(d.trim); thread.color.set(d.trim); inlay.color.set(d.trim);
    brass.emissive.set(d.trim); brass.emissiveIntensity = d.neon ? 1.8 : .09;
    inlay.opacity = d.neon ? .87 : .54;
    thread.opacity = d.neon ? .98 : .72;
  }
  return { draw, layout, focus, warm, dispose, probe, info, setDecor };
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

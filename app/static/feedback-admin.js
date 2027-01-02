// 💬 Avis — « Boîte de réception » (maquette 1 choisie par l'admin le 02.12) : partagée par l'app (Réglages › Retours d'un
// compte admin) et /admin. Les étapes à gauche (large) ou en pastilles (téléphone), la liste au milieu, le détail à
// droite (large) ou en panneau plein écran (téléphone). Un toucher par étape, aucun menu.
// 8 étapes (STAGES de app/feedback.py, « meta ») ; chaque étape regroupe des statuts qui ne changent jamais (la liste est
// gardée par la production). L'invité ne voit que Envoyé, En cours, Terminé ou Pas retenu.
// « ＋ Nouvel avis » : le texte de l'admin mis au propre par l'IA (POST /api/admin/feedback/ai, accord demandé une fois),
// puis l'étape, la priorité, le type et la zone choisis d'un toucher ; « Ajouter tel quel » sans l'IA.
// Usage : FeedbackAdmin.mount(élément, { onCount(n) }) ; FeedbackAdmin.load() pour rafraîchir ;
// FeedbackAdmin.classifyHtml() / readClassify() / create() pour le formulaire « Mon avis » de l'admin (index.html).
(function () {
  const escape = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const notify = (msg, kind) => (typeof toast === "function" ? toast(msg, kind) : alert(msg));
  const KIND_ICON = { idea: "💡", bug: "🐞", other: "💬" };
  const PRIOS = [["high", "🔥", "Urgent"], ["medium", "🟠", "Normal"], ["low", "⚪", "Bas"]];
  const START = ["inbox", "todo", "decide", "study", "later"];  // étapes proposées à la création
  const Speech = window.SpeechRecognition || window.webkitSpeechRecognition;
  const stored = (key, fallback) => { try { return localStorage.getItem(key) || fallback; } catch { return fallback; } };
  const keep = (key, value) => { try { localStorage.setItem(key, value); } catch { /* navigation privée */ } };

  let root = null, onCount = () => {}, items = [], kinds = {}, meta = null, claudeReady = false;
  let f = { stage: stored("fbStage", "mine"), kind: "", hot: false, area: "", q: "" };
  let sel = "", confirmDel = "", closing = "", compose = null, rec = null;
  let metaWaiters = [], moreOpen = false;
  const cmtDrafts = {};  // message pour Claude en cours d'écriture, par avis (gardé aux rafraîchissements)

  // --- Étapes ------------------------------------------------------------------------------------------------
  const stages = () => meta?.stages || [];
  const stageByKey = (k) => stages().find((s) => s.key === k);
  const stageOf = (i) => stages().find((s) => s.statuses.includes(i.status)) || { key: "inbox", label: i.status, icon: "", color: "#fff" };
  const mineStatuses = () => meta?.mine || ["new", "questions", "verify"];
  const statusOf = (key) => meta?.statuses.find((s) => s.key === key) || { key, label: key, icon: "", color: "" };
  const pendingCount = () => items.filter((i) => mineStatuses().includes(i.status)).length;
  const sc = (color) => `--sc:${escape(color)}`;
  const byId = (id) => items.find((i) => i.id === id);
  const title = (i) => i.context?.ai?.title || i.text;
  const areaLabel = (k) => meta?.areas?.[k] || "";
  const when = (t) => new Date(t * 1000).toLocaleString("fr-CH", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
  const short = (t) => {
    const d = new Date(t * 1000), now = new Date();
    return d.toDateString() === now.toDateString() ? d.toLocaleTimeString("fr-CH", { hour: "2-digit", minute: "2-digit" })
      : d.toLocaleDateString("fr-CH", { day: "numeric", month: "short" });
  };
  const wide = () => !!root?.classList.contains("fbx-w2");
  function fit() {  // la place de la Boîte décide de la mise en page (/admin, app, iPad, Duo déplié)
    const w = root.getBoundingClientRect().width, was = wide();
    root.classList.toggle("fbx-w2", w >= 820);
    root.classList.toggle("fbx-w3", w >= 1100);
    if (was !== wide()) render();
  }

  async function call(path, body) {
    const r = await fetch(path, body === undefined ? { credentials: "same-origin" }
      : { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Erreur, réessaie");
    return data;
  }

  function take(r) {
    items = r.items; kinds = r.kinds || kinds; claudeReady = !!r.claude_ready;
    const first = !meta && r.meta;
    if (r.meta) meta = r.meta;
    if (first) { metaWaiters.forEach((w) => w(meta)); metaWaiters = []; }
    render();
  }

  let sent = 0, applied = 0;  // chaque réponse est la liste entière : une réponse plus ancienne n'écrase jamais une plus récente
  async function load(body) {
    const n = ++sent;
    try {
      const r = await call("/api/admin/feedback", body);
      if (n > applied) { applied = n; take(r); }
      return true;
    } catch (e) { notify(e.message, "err"); return false; }
  }

  // --- Formulaire « Mon avis » de l'admin (index.html) : inchangé ---------------------------------------------
  const optionList = (pairs, value, empty) => (empty === undefined ? "" : `<option value="">${escape(empty)}</option>`)
    + pairs.map(([k, label]) => `<option value="${escape(k)}" ${k === value ? "selected" : ""}>${escape(label)}</option>`).join("");
  function classifyHtml(v = {}, opts = {}) {
    if (!meta) return "";
    const pairs = (meta.statuses || []).filter((s) => !s.technical && !(opts.creating && ["done", "declined"].includes(s.key))).map((s) => [s.key, `${s.icon} ${s.label}`]);
    return `<div class="fb-classify">
      <label class="fb-field"><span>Étape</span><select data-fbc="status">${optionList(pairs, v.status || "new")}</select></label>
      <label class="fb-field"><span>Priorité</span><select data-fbc="priority">${optionList(PRIOS.map(([k, ic, l]) => [k, `${ic} ${l}`]), v.priority || "", "Sans")}</select></label>
      <label class="fb-field"><span>Zone</span><select data-fbc="area">${optionList(Object.entries(meta.areas), v.area || "", opts.creating ? "Selon l'onglet" : undefined)}</select></label>
    </div>`;
  }
  function readClassify(el) {
    const val = (k) => el.querySelector(`[data-fbc="${k}"]`)?.value ?? undefined;
    const out = { status: val("status"), priority: val("priority"), area: val("area") };
    if (!out.area) delete out.area;
    Object.keys(out).forEach((k) => out[k] === undefined && delete out[k]);
    return out;
  }

  // --- Filtres --------------------------------------------------------------------------------------------------
  const passStage = (i, st) => st === "all" || (st === "mine" ? mineStatuses().includes(i.status) : stageOf(i).key === st);
  function passOther(i) {
    if (f.kind && i.kind !== f.kind) return false;
    if (f.hot && i.priority !== "high") return false;
    if (f.area && i.area !== f.area) return false;
    const q = f.q.trim().toLowerCase().replace(/^#/, "");
    return !q || [i.text, i.context?.ai?.title, i.note, i.name, i.id, i.reply, ...(i.tags || [])].some((s) => String(s || "").toLowerCase().includes(q));
  }
  const prioRank = (i) => ({ high: 0, medium: 1, low: 2 }[i.priority] ?? 3);
  const sortOf = (a, b) => (f.stage === "all" || f.stage === "closed" ? 0 : prioRank(a) - prioRank(b)) || b.at - a.at;
  const shown = () => items.filter((i) => passStage(i, f.stage) && passOther(i)).sort(sortOf);
  const count = (st) => items.filter((i) => passStage(i, st) && passOther(i)).length;

  function stageButtons(cls) {
    const b = (st, label, color) => `<button type="button" class="${cls} ${f.stage === st ? "on" : ""}" style="${sc(color)}" data-fbs="${st}"
      aria-pressed="${f.stage === st}"><span class="dot"></span><span class="l">${escape(label)}</span><span class="c">${count(st)}</span></button>`;
    return b("mine", "🙋 À toi d'agir", "#ff4f9a") + stages().map((s) => b(s.key, `${s.icon} ${s.label}`, s.color)).join("") + b("all", "Tout", "#f4f1fa");
  }
  function kindButtons(cls) {
    return [["", "Tous"], ["bug", "🐞 Bugs"], ["idea", "💡 Idées"], ["other", "💬 Autres"]].map(([v, l]) =>
      `<button type="button" class="${cls} ${f.kind === v ? "on" : ""}" style="${sc("#8fb4ff")}" data-fbk="${v}" aria-pressed="${f.kind === v}"><span class="l">${l}</span></button>`).join("")
      + `<button type="button" class="${cls} ${f.hot ? "on" : ""}" style="${sc("#ff6b6b")}" data-fbhot aria-pressed="${f.hot}"><span class="l">🔥 Urgents</span></button>`;
  }

  // --- Liste ------------------------------------------------------------------------------------------------------
  function flags(i) {
    const out = [], st = stageOf(i);
    out.push(`<span class="fbx-st" style="${sc(st.color)}">${escape(st.icon)} ${escape(st.key === "closed" ? statusOf(i.status).label : st.label)}</span>`);
    if (i.priority === "high") out.push(`<span class="fbx-flag warn">🔥 Urgent</span>`);
    if (i.status === "blocked") out.push(`<span class="fbx-flag warn">⛔ Bloqué</span>`);
    if (i.claude?.state === "pending") out.push(`<span class="fbx-flag bot">🤖 Claude travaille · #${escape(i.claude.number)}</span>`);
    if (i.claude?.state === "failed") out.push(`<span class="fbx-flag warn">⚠️ Échec de Claude</span>`);
    if (i.claude?.state === "fixed" && i.status === "verify") out.push(`<span class="fbx-flag ok">🤖 Corrigé par Claude</span>`);
    if (i.comments?.length) out.push(`<span class="fbx-flag">💬 ${i.comments.length}</span>`);
    (i.platforms || []).forEach((p) => out.push(`<span class="fbx-flag">${escape(meta?.platforms?.[p] || p)}</span>`));
    if (i.context?.site === "Test") out.push(`<span class="fbx-flag">🧪 site de test</span>`);
    return out.join("");
  }
  function rowHtml(i) {
    const ai = i.context?.ai?.title;
    return `<div class="fbx-row ${sel === i.id ? "sel" : ""}" role="button" tabindex="0" data-fbopen="${escape(i.id)}" style="${sc(stageOf(i).color)}">
      <span class="fbx-av" aria-hidden="true">${escape(KIND_ICON[i.kind] || "💬")}</span>
      <div class="fbx-main"><div class="fbx-t">${escape(title(i))}</div>
        <div class="fbx-s">${escape(i.name)} · ${escape(areaLabel(i.area))}${ai ? ` · ${escape(i.text)}` : ""}</div>
        <div class="fbx-flags">${flags(i)}</div></div>
      <span class="fbx-when">${short(i.at)}</span></div>`;
  }
  function emptyHtml() {
    if (f.stage === "mine" && !f.q && !f.kind && !f.hot && !f.area) return `<div class="fbx-empty"><b>Rien à faire de ton côté 🎉</b>Les nouveaux avis, les questions et les tests à faire arrivent ici.</div>`;
    return `<div class="fbx-empty"><b>Aucun avis ici</b>Change d'étape ou retire un filtre.</div>`;
  }

  // --- Détail -----------------------------------------------------------------------------------------------------
  function banner(i) {
    const id = escape(i.id), st = stageOf(i).key;
    const b = (stage, label, cls = "") => `<button type="button" class="fbx-btn ${cls}" data-fbstage="${stage}" data-id="${id}">${label}</button>`;
    // Sans l'accord IA de l'auteur (claude_ok), rien ne part chez Claude : ni envoi, ni prompt, ni demande d'étude.
    const noAi = i.claude_ok === false ? `<p class="fbx-muted">🔒 L'auteur n'a pas accepté l'IA : cet avis reste chez toi, il ne part pas chez Claude.</p>` : "";
    const claude = (label = "🤖 Envoyer à Claude", cls = "") => i.claude_ok === false ? "" : `<button type="button" class="fbx-btn ${cls}" data-fbclaude="${id}" ${claudeReady && i.claude?.state !== "pending" ? "" : "disabled"}>${label}</button>`;
    const box = (stage, head, text, btns) => `<div class="fbx-banner" style="${sc(stageByKey(stage)?.color || "#fff")}"><b>${head}</b>${text ? `<p>${text}</p>` : ""}${btns ? `<div class="fbx-btns">${btns}</div>` : ""}</div>`;
    if (st === "inbox") return box("inbox", "📥 Nouvel avis : que veux-tu en faire ?", "", b("todo", "🟢 À faire") + b("decide", "❓ À décider") + b("study", "🔬 À étudier") + claude() + b("later", "⏳ Plus tard", "ghost"));
    if (st === "decide") return box("decide", "❓ À décider", "Pose ta question dans la discussion en bas, ou tranche maintenant.", b("todo", "🟢 On le fait") + b("study", "🔬 À étudier") + b("later", "⏳ Plus tard", "ghost") + `<button type="button" class="fbx-btn ghost" data-fbout="declined" data-id="${id}">🚫 Pas retenu</button>`);
    if (st === "study") return box("study", "🔬 Idée à étudier", i.claude_ok === false ? "Note tes pistes dans les instructions." + noAi : "Note tes pistes dans les instructions. « Demande d'étude » l'écrit dans la discussion : Claude la lit quand il reprend les avis (étude des options, du coût, de la conformité Apple, sans rien coder) et y répond.", (i.claude_ok === false ? "" : `<button type="button" class="fbx-btn pri" data-fbstudy="${id}">📝 Demande d'étude pour Claude</button>`) + b("todo", "🟢 On le fait") + b("later", "⏳ Plus tard", "ghost") + `<button type="button" class="fbx-btn ghost" data-fbout="declined" data-id="${id}">🚫 Pas retenu</button>`);
    if (st === "todo") return box("todo", "🟢 Prêt à faire", i.status === "blocked" ? "⛔ Marqué bloqué : il attend quelque chose avant d'être fait." : i.claude_ok === false ? "Fais-le toi-même." + noAi : "Confie-le à Claude, ou fais-le toi-même.", claude("🤖 Envoyer à Claude", "pri") + b("doing", "🔧 Je m'en occupe"));
    if (st === "later") return box("later", "⏳ Gardé pour plus tard", "Il ne t'encombre plus, mais il reste ici. Ressors-le quand tu veux.", b("todo", "🟢 Le faire maintenant") + b("study", "🔬 À étudier") + `<button type="button" class="fbx-btn ghost" data-fbout="declined" data-id="${id}">🚫 Pas retenu</button>`);
    if (st === "doing" && i.claude?.state === "pending") return box("doing", `🤖 Claude y travaille · <a href="${escape(i.claude.url)}" target="_blank" rel="noopener">issue #${escape(i.claude.number)}</a>`, "Il passera tout seul « À vérifier » quand sa correction sera sur develop.", "");
    if (st === "check") {
      const mig = i.claude?.migrations?.length ? `</p><div class="fbx-warn"><b>⚠️ Migration Supabase à appliquer d'abord</b><pre>${i.claude.migrations.map(escape).join("\n")}</pre>
        <small>Sur la base de test avant de tester ; la prod seulement après ton accord.</small></div><p>` : "";
      return box("check", "🧪 À vérifier sur le site de test", `${i.claude?.state === "fixed" ? "Claude a mis sa correction sur develop." : "La correction est sur le site de test."} Teste, puis :${mig}`,
        `<button type="button" class="fbx-btn ok" data-fbout="done" data-id="${id}">✅ C'est corrigé</button>` + b("todo", "↩︎ Pas corrigé"));
    }
    return "";
  }

  function detailHtml(i) {
    if (!i) return `<div class="fbx-det"><div class="fbx-empty"><b>Choisis un avis</b>Son détail s'ouvre ici, sans quitter la liste.</div></div>`;
    const id = escape(i.id), st = stageOf(i), ai = i.context?.ai;
    const seg = (attr, pairs, cur, color) => pairs.map(([k, ic, l]) => `<button type="button" class="${cur === k ? "on" : ""}" style="${color ? sc(color(k)) : ""}" ${attr}="${escape(k)}" data-id="${id}" aria-pressed="${cur === k}"><em>${ic}</em>${escape(l)}</button>`).join("");
    const aiRows = ai ? [["Description", ai.description], ["Étapes", (ai.steps || []).join(" → ")], ["Attendu", ai.expected], ["Constaté", ai.actual],
      ["Besoin", ai.need], ["Proposition", ai.proposal], ["Appareil", ai.device]].filter(([, v]) => v).map(([k, v]) => `<div><b>${k} :</b> ${escape(v)}</div>`).join("") : "";
    const who = { admin: "Toi", claude: "🤖 Claude" };
    const thread = (i.comments || []).map((c) => `<div class="fbx-msg ${escape(c.by)}"><small>${escape(who[c.by] || c.by)} · ${when(c.at)}</small>${escape(c.text)}</div>`).join("")
      || `<small class="fbx-muted">Aucun message. Une question pour Claude, ou sa réponse, s'écrit ici.</small>`;
    const history = (i.history || []).slice().reverse().map((h) => {
      const label = (v) => (Array.isArray(v) ? v.join(", ") || "—" : (h.field === "status" ? statusOf(v).label : v) || "—");
      const change = h.field === "created" ? `créé (${escape(statusOf(h.to).label)})` : "to" in h ? `${escape(h.field)} : ${escape(label(h.from))} → ${escape(label(h.to))}` : `${escape(h.field)} modifié`;
      return `<li>${when(h.at)} · ${escape(who[h.by] || h.by)} · ${change}</li>`;
    }).join("");
    const failed = i.claude?.state === "failed" ? `<div class="fbx-warn"><b>⚠️ Claude n'a pas réussi</b><pre>${escape(i.claude.error || "Raison en cours de récupération…")}</pre>
      <small>Corrige la cause (réglage, instructions plus précises…), puis renvoie-le à Claude.</small></div>` : "";
    return `<div class="fbx-det" data-fbdet="${id}">
      <div class="fbx-det-h"><button type="button" class="fbx-back" data-fbclose aria-label="Retour à la liste">‹ Avis</button>
        <span class="fbx-st" style="${sc(st.color)}">${escape(st.icon)} ${escape(st.key === "closed" ? statusOf(i.status).label : st.label)}</span>
        <button type="button" class="fbx-id" data-fbcopy="${id}" aria-label="Copier le numéro ${id}">#${id}</button></div>
      <h3 class="fbx-title">${escape(title(i))}</h3>
      <div class="fbx-meta">${escape(kinds[i.kind] || i.kind)} · ${escape(i.name)} · ${when(i.at)}${i.context?.game ? ` · jeu : ${escape(i.context.game)}` : ""}${i.context?.site === "Test" ? " · 🧪 site de test" : ""}</div>
      <blockquote class="fbx-quote">${escape(i.text)}<small>Texte de ${escape(i.name)}, tel qu'écrit</small></blockquote>
      ${aiRows ? `<details class="fbx-ai"><summary>✨ Version de l'IA</summary>${aiRows}</details>` : ""}
      ${failed}${banner(i)}
      <div class="fbx-fl"><span>Étape</span><div class="fbx-seg fbx-seg4">${stages().map((s) => `<button type="button" class="${st.key === s.key ? "on" : ""}" style="${sc(s.color)}"
        ${s.key === "closed" ? `data-fbclosing="${id}"` : `data-fbstage="${escape(s.key)}" data-id="${id}"`} title="${escape(s.hint)}" aria-pressed="${st.key === s.key}"><em>${s.icon}</em>${escape(s.label)}</button>`).join("")}</div></div>
      ${st.key === "closed" || closing === i.id ? `<div class="fbx-fl"><span>Résultat <small>(l'auteur est prévenu)</small></span><div class="fbx-seg">
        <button type="button" class="${i.status === "done" ? "on" : ""}" style="${sc("#7be0a6")}" data-fbout="done" data-id="${id}"><em>✅</em>Terminé</button>
        <button type="button" class="${i.status === "declined" ? "on" : ""}" style="${sc("#c9c3dc")}" data-fbout="declined" data-id="${id}"><em>🚫</em>Pas retenu</button></div></div>` : ""}
      <div class="fbx-fl"><span>Priorité</span><div class="fbx-seg">${seg("data-fbprio", PRIOS, i.priority || "", (k) => (k === "high" ? "#ff6b6b" : "#ff4f9a"))}</div></div>
      <div class="fbx-fl"><span>Type</span><div class="fbx-seg">${seg("data-fbkind", Object.entries(kinds).map(([k, l]) => [k, l.split(" ")[0], l.split(" ").slice(1).join(" ")]), i.kind)}</div></div>
      <label class="fbx-fl"><span>Zone de l'app</span><select data-fbarea="${id}">${optionList(Object.entries(meta?.areas || {}), i.area)}</select></label>
      <div class="fbx-fl"><span>Plateformes</span><div class="fbx-toggles">${Object.entries(meta?.platforms || {}).map(([k, l]) =>
        `<button type="button" class="fbx-chip ${(i.platforms || []).includes(k) ? "on" : ""}" data-fbplat="${escape(k)}" data-id="${id}" aria-pressed="${(i.platforms || []).includes(k)}">${escape(l)}</button>`).join("")}
        ${st.key === "todo" ? `<button type="button" class="fbx-chip ${i.status === "blocked" ? "on" : ""}" style="${sc("#ff6b6b")}" data-fbblocked="${id}" aria-pressed="${i.status === "blocked"}">⛔ Bloqué</button>` : ""}</div></div>
      <label class="fbx-fl"><span>${st.key === "study" ? "Pistes et instructions pour Claude" : "Instructions pour Claude"}</span>
        <textarea rows="3" data-fbtext="note" data-id="${id}" maxlength="2000" placeholder="${st.key === "study" ? "Ce qu'il faut creuser, les questions, les options…" : "Ce qu'il faut faire, ce qu'il ne faut pas toucher…"}">${escape(i.note || "")}</textarea></label>
      ${i.claude_ok === false ? `<small class="fbx-muted">🔒 L'auteur n'a pas accepté l'IA : cet avis ne part pas chez Claude (ni envoi, ni prompt).</small>` : `<div class="fbx-btns"><button type="button" class="fbx-btn" data-fbclaude="${id}" ${claudeReady && i.claude?.state !== "pending" ? "" : "disabled"}>🤖 Envoyer à Claude</button>
        <button type="button" class="fbx-btn ghost" data-fbprompt="${id}">📋 Copier le prompt</button></div>
      ${claudeReady ? "" : `<small class="fbx-muted">GitHub n'est pas configuré sur le serveur : copie le prompt pour le donner à Claude toi-même.</small>`}`}
      <label class="fbx-fl"><span>Mot pour ${escape(i.name)}</span>
        <textarea rows="2" data-fbtext="reply" data-id="${id}" maxlength="500" placeholder="Visible par l'auteur quand l'avis est Terminé ou Pas retenu">${escape(i.reply || "")}</textarea>
        <small class="fbx-muted">L'auteur voit seulement : Envoyé, En cours, Terminé ou Pas retenu.</small></label>
      <div class="fbx-fl"><span>Discussion avec Claude</span><div class="fbx-thread">${thread}</div>
        <div class="fbx-cmt"><textarea rows="1" data-fbcmtbox="${id}" maxlength="1000" placeholder="Écrire à Claude…" aria-label="Message pour Claude"></textarea><button type="button" class="fbx-btn" data-fbcmt="${id}">Envoyer</button></div></div>
      <details class="fbx-more"><summary>Liens, effort, étiquettes</summary>
        <label class="fbx-fl"><span>Avis liés <small>(#numéros, virgules)</small></span><input type="text" data-fblink="related" data-id="${id}" value="${escape((i.related || []).join(", "))}"></label>
        <label class="fbx-fl"><span>Doublon de</span><input type="text" data-fblink="duplicate_of" data-id="${id}" value="${escape(i.duplicate_of || "")}" placeholder="#numéro"></label>
        <label class="fbx-fl"><span>Bloqué par</span><input type="text" data-fblink="blocked_by" data-id="${id}" value="${escape(i.blocked_by || "")}" placeholder="#numéro"></label>
        <label class="fbx-fl"><span>Effort</span><select data-fbeffort="${id}">${optionList(Object.entries(meta?.efforts || {}), i.effort || "", "Pas estimé")}</select></label>
        <label class="fbx-fl"><span>Étiquettes <small>(virgules)</small></span><input type="text" data-fbtags="${id}" maxlength="220" value="${escape((i.tags || []).join(", "))}"></label>
        ${history ? `<div class="fbx-fl"><span>Historique</span><ul class="fbx-hist">${history}</ul></div>` : ""}
      </details>
      ${confirmDel === i.id ? `<div class="fbx-confirm"><p><b>Supprimer cet avis ?</b> Il disparaît aussi de « Mes avis » de ${escape(i.name)}. Ce n'est pas réversible.</p>
        <div class="fbx-btns"><button type="button" class="fbx-btn danger" data-fbdelyes="${id}">Supprimer</button><button type="button" class="fbx-btn" data-fbdelno>Annuler</button></div></div>` : ""}
      <div class="fbx-foot"><button type="button" class="fbx-btn danger ghost" data-fbdel="${id}">🗑 Supprimer</button></div>
    </div>`;
  }

  // --- Nouvel avis (avec l'IA) ---------------------------------------------------------------------------------
  const blankCompose = () => ({ text: "", kind: "idea", prio: "", area: "", stage: "inbox", step: "write", turns: [], draft: null, question: "", busy: false });
  function draftHtml(d) {
    const rows = [];
    if (d.description) rows.push(`<p>${escape(d.description)}</p>`);
    if (d.steps?.length) rows.push(`<div class="fbx-k">Étapes</div><ol>${d.steps.map((s) => `<li>${escape(s)}</li>`).join("")}</ol>`);
    [["expected", "Attendu"], ["actual", "Ce qui se passe"], ["need", "Le besoin"], ["proposal", "La proposition"]]
      .forEach(([k, l]) => { if (d[k]) rows.push(`<div class="fbx-k">${l}</div><p>${escape(d[k])}</p>`); });
    return `<div class="fbx-draft"><h4>${escape(d.title)}</h4>${rows.join("")}</div>`;
  }
  function composeHtml() {
    const c = compose;
    const seg = (attr, pairs, cur) => pairs.map(([k, ic, l]) => `<button type="button" class="${cur === k ? "on" : ""}" ${attr}="${escape(k)}" aria-pressed="${cur === k}"><em>${ic}</em>${escape(l)}</button>`).join("");
    const settings = `<div class="fbx-fl"><span>Commencer à l'étape</span><div class="fbx-seg">${seg("data-fbnstage", START.map((k) => stageByKey(k)).filter(Boolean).map((s) => [s.key, s.icon, s.label]), c.stage)}</div></div>
      <div class="fbx-fl"><span>Priorité</span><div class="fbx-seg">${seg("data-fbnprio", PRIOS, c.prio)}</div></div>
      <div class="fbx-fl"><span>Type</span><div class="fbx-seg">${seg("data-fbnkind", Object.entries(kinds).map(([k, l]) => [k, l.split(" ")[0], l.split(" ").slice(1).join(" ")]), c.kind)}</div></div>
      <label class="fbx-fl"><span>Zone de l'app</span><select data-fbnarea>${optionList(Object.entries(meta?.areas || {}), c.area, c.draft ? undefined : "Selon l'IA (ou Général)")}</select></label>`;
    let body;
    if (c.step === "consent") {
      body = `<div class="fbx-banner" style="${sc("#ff9ad5")}"><b>✨ Mettre ton avis au propre avec l'IA ?</b>
        <p>Ton texte part chez Anthropic (Claude), qui en fait un avis clair : titre, description, étapes. Rien d'autre n'est envoyé. Tu ne réponds qu'une fois.</p>
        <div class="fbx-btns"><button type="button" class="fbx-btn pri" data-fbnconsent="1">J'accepte</button><button type="button" class="fbx-btn ghost" data-fbnconsent="0">Sans l'IA</button></div></div>`;
    } else if (c.step === "loading") {
      body = `<p class="fbx-muted fbx-loading">✨ L'IA met ton avis au propre…</p>`;
    } else if (c.step === "review" || c.step === "question" || c.step === "correct") {
      body = `${c.draft ? draftHtml(c.draft) : ""}
        <blockquote class="fbx-quote">${escape(c.turns.join(" · "))}<small>Ton texte, gardé tel quel avec l'avis</small></blockquote>
        ${c.step === "question" ? `<p class="fbx-q">${escape(c.question)}</p>` : c.step === "review" ? `<p class="fbx-q">C'est bien ça ?</p>` : ""}
        ${c.step !== "review" ? `<div class="fbx-cmt"><textarea rows="2" data-fbnmore maxlength="400" placeholder="${c.step === "question" ? "Ta réponse" : "Ce qui n'est pas juste, ou ce qui manque"}" aria-label="Ta précision">${escape(c.more || "")}</textarea>
          <button type="button" class="fbx-btn" data-fbnagain>Reformuler</button></div>` : ""}
        ${settings}
        <div class="fbx-btns">${c.draft ? `<button type="button" class="fbx-btn pri" data-fbnsave="ai" ${c.busy ? "disabled" : ""}>✓ Ajouter l'avis</button>` : ""}
          ${c.step === "review" ? `<button type="button" class="fbx-btn" data-fbnfix>Corriger</button>` : ""}
          <button type="button" class="fbx-btn ghost" data-fbnsave="raw" ${c.busy ? "disabled" : ""}>Ajouter mon texte tel quel</button>
          <button type="button" class="fbx-btn ghost" data-fbnback>Reprendre mon texte</button></div>`;
    } else {
      body = `<div class="fbx-write"><textarea rows="4" data-fbntext maxlength="1000" placeholder="Ton idée, le bug, ce qu'il faut retravailler… Écris comme ça vient : l'IA le met au propre." aria-label="Ton avis">${escape(c.text)}</textarea>
          ${Speech ? `<button type="button" class="fbx-mic ${rec ? "on" : ""}" data-fbnmic aria-pressed="${!!rec}">${rec ? "⏹ Je t'écoute… touche pour finir" : "🎙️ Dicter"}</button>` : ""}</div>
        ${settings}
        <div class="fbx-btns"><button type="button" class="fbx-btn pri" data-fbnai ${c.busy ? "disabled" : ""}>✨ Mettre au propre avec l'IA</button>
          <button type="button" class="fbx-btn" data-fbnsave="raw" ${c.busy ? "disabled" : ""}>Ajouter tel quel</button>
          <button type="button" class="fbx-btn ghost" data-fbncancel>Annuler</button></div>`;
    }
    return `<div class="fbx-compose" role="dialog" aria-label="Nouvel avis"><div class="fbx-compose-h"><h3>＋ Nouvel avis</h3>
      <button type="button" class="fbx-x" data-fbncancel aria-label="Fermer">✕</button></div>${body}</div>`;
  }
  function closeCompose() { rec?.stop(); compose = null; renderCompose(); }
  function renderCompose() {
    const box = root?.querySelector(".fbx-composer");
    if (!box) return;
    box.innerHTML = compose ? composeHtml() : "";
    box.classList.toggle("open", !!compose);
  }
  function readCompose() {
    if (!compose) return;
    const t = root.querySelector("[data-fbntext]");
    if (t) compose.text = t.value;
    const a = root.querySelector("[data-fbnarea]");
    if (a) compose.area = a.value;
    const m = root.querySelector("[data-fbnmore]");
    if (m) compose.more = m.value;
  }
  async function aiCall(extra) {
    return call("/api/admin/feedback/ai", { turns: compose.turns, context: { tab: "feedback", platform: "web" }, ...extra });
  }
  async function rewrite(extra = {}) {
    compose.step = "loading"; compose.busy = true; renderCompose();
    let r;
    try { r = await aiCall(extra); } catch (e) { compose.busy = false; compose.step = "write"; renderCompose(); return notify(e.message, "err"); }
    compose.busy = false;
    if (r.status === "consent") { compose.step = "consent"; return renderCompose(); }
    if (r.status === "unavailable") {
      compose.step = "write"; renderCompose();
      return notify(`${r.message || "L'IA n'est pas disponible"} : ajoute ton texte tel quel.`, "err");
    }
    compose.draft = r.draft || compose.draft;
    if (compose.draft) {
      if (compose.draft.kind && kinds[compose.draft.kind]) compose.kind = compose.draft.kind;
      if (!compose.areaChosen && compose.draft.area && meta?.areas?.[compose.draft.area]) compose.area = compose.draft.area;
    }
    compose.question = r.question || "";
    compose.step = r.status === "needs_info" ? "question" : "review";
    renderCompose();
    root.querySelector("[data-fbnmore]")?.focus();
  }
  async function saveCompose(useAi) {
    readCompose();
    const text = (compose.turns.length ? compose.turns.join(" · ") : compose.text).trim().slice(0, 1000);  // 1000 au plus (serveur)
    if (text.length < 5) return notify("Écris ton avis (5 caractères au moins)", "err");
    const stage = stageByKey(compose.stage);
    const fields = { status: stage?.status || "new", priority: compose.prio };
    if (compose.area) fields.area = compose.area;
    compose.busy = true; renderCompose();
    try {
      const item = await create({ kind: compose.kind, text, name: typeof guestName === "string" ? guestName : "",
        guest_id: typeof guestId === "string" ? guestId : "", context: { tab: "feedback" }, fields, ...(useAi && compose.draft ? { ai: compose.draft } : {}) });
      closeCompose();
      f.stage = stageOf(item).key; keep("fbStage", f.stage);
      sel = item.id; render();
      notify(`＋ Avis ajouté dans « ${stage?.label || "À trier"} »`, "ok");
    } catch (e) { compose.busy = false; renderCompose(); notify(e.message, "err"); }
  }
  function dictate() {
    if (rec) { rec.stop(); return; }
    rec = new Speech();
    rec.lang = "fr-CH"; rec.interimResults = true; rec.continuous = true;
    const base = (compose.text || "").trim();
    rec.onresult = (ev) => {
      if (!compose) return;
      const heard = Array.from(ev.results).map((r) => r[0].transcript).join(" ").replace(/\s+/g, " ").trim();
      compose.text = [base, heard].filter(Boolean).join(" ").slice(0, 1000);
      const t = root.querySelector("[data-fbntext]");
      if (t) t.value = compose.text;
    };
    rec.onerror = (ev) => { if (ev.error === "not-allowed" || ev.error === "service-not-allowed") notify("Autorise le micro pour dicter, ou écris ton avis.", "err"); };
    rec.onend = () => { rec = null; renderCompose(); };
    try { rec.start(); } catch { rec = null; notify("Le micro n'a pas pu démarrer : écris ton avis.", "err"); }
    renderCompose();
  }

  // --- Rendu ------------------------------------------------------------------------------------------------------
  function render() {
    if (!root || !meta) return;
    root.querySelector(".fbx-mine b").textContent = pendingCount();
    root.querySelector(".fbx-side").innerHTML = `${stageButtons("fbx-sitem")}<h4>Type</h4>${kindButtons("fbx-sitem")}`;
    root.querySelector(".fbx-pills").innerHTML = `<div class="fbx-scroll">${stageButtons("fbx-pill")}</div><div class="fbx-scroll">${kindButtons("fbx-pill")}</div>`;
    const area = root.querySelector("[data-fbfarea]");
    if (area && area.dataset.ready !== "1") {
      area.innerHTML = optionList(Object.entries(meta.areas), f.area, "🧭 Toutes les zones"); area.dataset.ready = "1";
    }
    const list = shown();
    root.querySelector(".fbx-items").innerHTML = list.length ? list.map(rowHtml).join("") : emptyHtml();
    if (sel && !byId(sel)) sel = "";
    if (!sel && wide() && list.length) sel = list[0].id;
    // Une saisie en cours dans le détail n'est jamais effacée par un rafraîchissement de la liste.
    const det = root.querySelector(".fbx-detail");
    const typing = det.contains(document.activeElement) && document.activeElement.matches("textarea, input, select");
    if (!typing && (sel || wide())) {
      const box = det.querySelector("[data-fbcmtbox]"), more = det.querySelector(".fbx-more");
      if (box) cmtDrafts[box.dataset.fbcmtbox] = box.value;
      if (more) moreOpen = more.open;
      det.innerHTML = detailHtml(byId(sel));
      const box2 = det.querySelector("[data-fbcmtbox]"), more2 = det.querySelector(".fbx-more");
      if (box2) box2.value = cmtDrafts[box2.dataset.fbcmtbox] || "";
      if (more2) more2.open = moreOpen;
    }  // fermé sur téléphone : le panneau glisse avec son avis
    root.classList.toggle("fbx-open", !!sel && !wide());
    onCount(pendingCount());
  }

  // --- Actions ----------------------------------------------------------------------------------------------------
  async function edit(id, fields, done) {
    const ok = await load({ ids: [id], action: "edit", fields });
    if (ok && done) notify(done, "ok");
    return ok;
  }
  async function setStage(id, key) {
    const s = stageByKey(key), i = byId(id);
    if (!s || !i) return;
    closing = "";
    if (stageOf(i).key === key) return;
    await edit(id, { status: s.status }, `${s.icon} ${s.label}`);
  }
  async function setOutcome(id, status) {
    const i = byId(id);
    if (!i) return;
    const box = root.querySelector(`[data-fbtext="reply"][data-id="${CSS.escape(id)}"]`);
    const reply = (box?.value ?? i.reply ?? "").trim();
    if (status === "declined" && !reply) {
      sel = id; closing = id; render();
      root.querySelector(`[data-fbtext="reply"][data-id="${CSS.escape(id)}"]`)?.focus();
      return notify(`Écris d'abord un mot pour ${i.name} : il verra pourquoi ce n'est pas retenu`, "err");
    }
    if (!confirm(status === "done" ? `Marquer « Terminé » ? ${i.name} sera prévenu.` : `Marquer « Pas retenu » ? ${i.name} verra ton mot.`)) return;
    closing = "";
    if (await edit(id, { status, ...(reply !== (i.reply || "") ? { reply } : {}) })) {
      notify(status === "done" ? "✅ Terminé : l'auteur est prévenu" : "🚫 Pas retenu : l'auteur voit ton mot", "ok");
    }
  }
  async function sendToClaude(id, btn) {
    const i = byId(id);
    if (!i || !confirm("Confier cet avis à Claude ? Il corrige selon tes instructions et commite sur develop.")) return;
    btn.disabled = true;
    try {
      const note = root.querySelector(`[data-fbtext="note"][data-id="${CSS.escape(id)}"]`)?.value;
      if (note !== undefined && note !== (i.note || "") && !await edit(id, { note })) return;
      take(await call(`/api/admin/feedback/${encodeURIComponent(id)}/claude`, {}));
      notify("🤖 Envoyé à Claude : il passe « En cours »", "ok");
    } catch (e) { notify(e.message, "err"); } finally { btn.disabled = false; }
  }
  async function askStudy(id) {
    const text = "Claude, étudie cette idée : les options possibles, le coût, la conformité Apple et Google, ce que tu conseilles. Ne code rien.";
    if (await load({ ids: [id], action: "comment", text, status: "think", study: true })) notify("📝 Demande d'étude notée dans la discussion", "ok");
  }
  async function copyPrompt(id) {
    try {
      const { prompt } = await call(`/api/admin/feedback/${encodeURIComponent(id)}/prompt`);
      await navigator.clipboard.writeText(prompt);
      notify("📋 Prompt copié", "ok");
    } catch (e) { notify(e.message || "Copie impossible", "err"); }
  }
  const linkIds = (v) => String(v || "").split(",").map((s) => s.trim().replace(/^#/, "")).filter(Boolean);

  function onClick(ev) {
    const t = ev.target.closest("button, [data-fbopen]");
    if (!t || !root.contains(t)) return;
    const d = t.dataset;
    if (d.fbtip !== undefined) { keep("party-fbx-tip-off", "1"); return t.closest(".fbx-tip")?.remove(); }
    if (d.fbs !== undefined) { f.stage = d.fbs; keep("fbStage", f.stage); sel = wide() ? "" : sel; return render(); }
    if (d.fbk !== undefined) { f.kind = d.fbk; return render(); }
    if (d.fbhot !== undefined) { f.hot = !f.hot; return render(); }
    if (d.fbopen) { sel = d.fbopen; confirmDel = ""; closing = ""; render(); return root.querySelector(".fbx-detail")?.scrollTo?.(0, 0); }
    if (d.fbclose !== undefined) { sel = ""; return render(); }
    if (d.fbstage) return setStage(d.id, d.fbstage);
    if (d.fbclosing) { closing = closing === d.fbclosing ? "" : d.fbclosing; return render(); }
    if (d.fbout) return setOutcome(d.id, d.fbout);
    if (d.fbprio !== undefined) { const i = byId(d.id); return edit(d.id, { priority: i?.priority === d.fbprio ? "" : d.fbprio }); }
    if (d.fbkind) return edit(d.id, { kind: d.fbkind });
    if (d.fbplat) { const i = byId(d.id), p = i.platforms || []; return edit(d.id, { platforms: p.includes(d.fbplat) ? p.filter((x) => x !== d.fbplat) : [...p, d.fbplat] }); }
    if (d.fbblocked) { const i = byId(d.fbblocked); return edit(d.fbblocked, { status: i.status === "blocked" ? "ready" : "blocked" }, i.status === "blocked" ? "Débloqué" : "⛔ Marqué bloqué"); }
    if (d.fbclaude) return sendToClaude(d.fbclaude, t);
    if (d.fbstudy) return askStudy(d.fbstudy);
    if (d.fbprompt) return copyPrompt(d.fbprompt);
    if (d.fbcmt) {
      const box = root.querySelector(`[data-fbcmtbox="${CSS.escape(d.fbcmt)}"]`), text = (box?.value || "").trim();
      if (!text) return notify("Écris d'abord ton message", "err");
      return load({ ids: [d.fbcmt], action: "comment", text }).then((ok) => {
        if (!ok) return;
        delete cmtDrafts[d.fbcmt];
        const b = root.querySelector(`[data-fbcmtbox="${CSS.escape(d.fbcmt)}"]`);
        if (b) b.value = "";
        notify("💬 Message envoyé", "ok");
      });
    }
    if (d.fbcopy) return navigator.clipboard.writeText(d.fbcopy).then(() => notify(`📋 #${d.fbcopy} copié`, "ok"), () => notify(`Numéro : #${d.fbcopy}`, ""));
    if (d.fbdel) { confirmDel = d.fbdel; return render(); }
    if (d.fbdelno !== undefined) { confirmDel = ""; return render(); }
    if (d.fbdelyes) { const id = d.fbdelyes; confirmDel = ""; sel = ""; return load({ ids: [id], action: "delete" }).then((ok) => ok && notify("🗑 Avis supprimé", "ok")); }
    // Nouvel avis
    if (d.fbnew !== undefined) { compose = compose || blankCompose(); renderCompose(); return root.querySelector("[data-fbntext]")?.focus(); }
    if (!compose) return;
    readCompose();
    if (d.fbncancel !== undefined) return closeCompose();
    if (d.fbnstage) { compose.stage = d.fbnstage; return renderCompose(); }
    if (d.fbnprio !== undefined) { compose.prio = compose.prio === d.fbnprio ? "" : d.fbnprio; return renderCompose(); }
    if (d.fbnkind) { compose.kind = d.fbnkind; return renderCompose(); }
    if (d.fbnmic !== undefined) return dictate();
    if (d.fbnai !== undefined) {
      rec?.stop();
      const text = compose.text.replace(/\s+/g, " ").trim();
      if (text.length < 8) return notify("Dis-en un peu plus (8 caractères au moins)", "err");
      compose.turns = [text]; compose.draft = null;
      return rewrite();
    }
    if (d.fbnconsent !== undefined) {
      if (d.fbnconsent === "1") return rewrite({ accept: true });
      call("/api/admin/feedback/ai", { turns: [], accept: false }).catch(() => {});
      compose.step = "write"; renderCompose();
      return notify("D'accord : ton avis s'ajoute tel quel, sans l'IA.", "");
    }
    if (d.fbnfix !== undefined) { compose.step = "correct"; renderCompose(); return root.querySelector("[data-fbnmore]")?.focus(); }
    if (d.fbnagain !== undefined) {
      const extra = (root.querySelector("[data-fbnmore]")?.value || "").replace(/\s+/g, " ").trim();
      if (!extra) return notify("Écris ta précision", "err");
      if (compose.turns.length >= 4) return notify("Ajoute ton texte tel quel, puis complète les instructions dans l'avis.", "err");
      compose.turns = [...compose.turns, extra]; compose.more = "";
      return rewrite();
    }
    if (d.fbnback !== undefined) { compose.text = compose.turns.join(" · ") || compose.text; compose.turns = []; compose.draft = null; compose.step = "write"; return renderCompose(); }
    if (d.fbnsave) return saveCompose(d.fbnsave === "ai");
  }

  function onChange(ev) {
    const t = ev.target, d = t.dataset;
    if (d.fbfarea !== undefined) { f.area = t.value; return render(); }
    if (d.fbnarea !== undefined && compose) { compose.area = t.value; compose.areaChosen = true; return; }
    if (d.fbarea) return edit(d.fbarea, { area: t.value });
    if (d.fbeffort) return edit(d.fbeffort, { effort: t.value });
    if (d.fbtags) return edit(d.fbtags, { tags: t.value.split(",").map((s) => s.trim()).filter(Boolean) }, "Étiquettes enregistrées");
    if (d.fblink) {
      const ids = linkIds(t.value);
      return edit(d.id, { [d.fblink]: d.fblink === "related" ? ids : ids[0] || "" }, "Lien enregistré");
    }
    if (d.fbtext) {  // instructions / mot pour l'auteur : enregistrés en quittant le champ
      const i = byId(d.id);
      if (i && t.value.trim() !== (i[d.fbtext] || "").trim()) edit(d.id, { [d.fbtext]: t.value }, "💾 Enregistré");
    }
  }
  function onInput(ev) {
    const t = ev.target;
    if (t.matches("[data-fbq]")) { f.q = t.value; return render(); }
    if (t.matches("[data-fbntext]") && compose) compose.text = t.value;
  }
  function onKey(ev) {
    const row = ev.target.closest?.("[data-fbopen]");
    if (row && (ev.key === "Enter" || ev.key === " ")) { ev.preventDefault(); row.click(); }
    if (ev.key === "Escape" && compose) closeCompose();
    else if (ev.key === "Escape" && sel && !wide()) { sel = ""; render(); }
    if (ev.key === "Enter" && !ev.shiftKey && ev.target.matches?.("[data-fbcmtbox]")) { ev.preventDefault(); root.querySelector(`[data-fbcmt="${CSS.escape(ev.target.dataset.fbcmtbox)}"]`)?.click(); }
  }

  async function create(body) {
    const r = await call("/api/admin/feedback/new", body);
    take(r);
    return r.item;
  }

  window.FeedbackAdmin = {
    mount(el, opts = {}) {
      root = el;
      onCount = opts.onCount || onCount;
      root.classList.add("fbx");
      root.innerHTML = `<div class="fbx-top"><span class="fbx-mine">🙋 À toi d'agir : <b>0</b></span>
          <button type="button" class="fbx-btn pri fbx-new" data-fbnew>＋ Nouvel avis</button></div>
        ${stored("party-fbx-tip-off", "") ? "" : `<div class="fbx-tip" role="note"><b>📥 Nouveau : la Boîte de réception</b>
          <ol><li>Chaque avis passe par <b>8 étapes</b> : À trier, À décider, À étudier, À faire, En cours, À vérifier, Plus tard, Classé.</li>
            <li><b>🙋 À toi d'agir</b> rassemble ce qui attend ta décision ou ton test.</li>
            <li>Ouvre un avis et touche une étape : c'est enregistré tout de suite. Les auteurs ne voient que Envoyé, En cours, Terminé ou Pas retenu.</li>
            <li><b>＋ Nouvel avis</b> : écris comme ça vient, l'IA le met au propre.</li></ol>
          <button type="button" class="fbx-btn" data-fbtip>Compris</button></div>`}
        <div class="fbx-composer"></div>
        <div class="fbx-grid">
          <aside class="fbx-side" aria-label="Étapes"></aside>
          <div class="fbx-list">
            <div class="fbx-pills" aria-label="Étapes"></div>
            <div class="fbx-search"><label class="fbx-q"><span aria-hidden="true">🔎</span><input type="search" data-fbq placeholder="Chercher un mot, un prénom, un #numéro" aria-label="Chercher dans les avis"></label>
              <select data-fbfarea aria-label="Zone de l'app"></select></div>
            <div class="fbx-items" aria-live="polite"></div>
          </div>
          <section class="fbx-detail" aria-label="Détail de l'avis"></section>
        </div>`;
      root.addEventListener("click", onClick);
      root.addEventListener("change", onChange);
      root.addEventListener("input", onInput);
      root.addEventListener("keydown", onKey);
      if (window.ResizeObserver) new ResizeObserver(fit).observe(root);
      fit();
      return load();
    },
    load,
    create,
    classifyHtml,
    readClassify,
    /** Le serveur a envoyé meta (statuts, zones…) : le formulaire « Mon avis » de l'admin peut s'afficher. */
    whenMeta() { return meta ? Promise.resolve(meta) : new Promise((resolve) => metaWaiters.push(resolve)); },
    get pending() { return pendingCount(); },
  };
})();

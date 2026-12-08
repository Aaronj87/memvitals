"use strict";
// MemVitals frontend. All imported memory content is untrusted data:
// it is only ever inserted into the page through esc() or textContent,
// never as raw HTML, and never executed.

let state = null;          // last payload from the server
let selectedId = null;
let dismissed = new Set(); // recommendation ids dismissed in this session

const $ = (id) => document.getElementById(id);
function esc(s) {
  return String(s == null ? "" : s)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
}

async function api(path, opts) {
  const res = await fetch(path, opts);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || ("HTTP " + res.status));
  return data;
}

async function post(path, body) {
  const opts = { method: "POST" };
  if (body instanceof FormData) opts.body = body;
  else if (body !== undefined) {
    opts.headers = { "Content-Type": "application/json" };
    opts.body = JSON.stringify(body);
  }
  return api(path, opts);
}

function showError(msg) { $("errorBox").textContent = msg || ""; }

async function init() {
  const cfg = await api("/api/config");
  $("modeBadge").textContent = cfg.ai_configured
    ? "AI provider configured" : "Demo mode: no AI provider, all features work";
  $("modeBadge").className = "badge" + (cfg.ai_configured ? " ai" : "");
  const demos = await api("/api/demos");
  $("demoBtns").innerHTML = demos.map(d =>
    `<button type="button" class="ghost" data-demo="${esc(d.key)}">${esc(d.label)}</button>`).join(" ");
  document.querySelectorAll("[data-demo]").forEach(b =>
    b.addEventListener("click", () => loadDemo(b.dataset.demo)));
}

async function loadDemo(key) {
  showError("");
  try {
    state = await post("/api/demo/" + key);
    selectedId = null; dismissed = new Set();
    $("importInfo").textContent = "Loaded demo dataset: " + state.dataset.name;
    render();
  } catch (e) { showError(e.message); }
}

$("importBtn").addEventListener("click", async () => {
  const f = $("fileInput").files[0];
  if (!f) { showError("Choose a file first."); return; }
  const fd = new FormData(); fd.append("file", f);
  try {
    state = await post("/api/import", fd);
    selectedId = null; dismissed = new Set();
    const info = state.dataset.info || {};
    $("importInfo").textContent = "Imported " + state.findings.total + " memories from " +
      state.dataset.name + (info.table ? " (SQLite table: " + info.table + ")" : "");
    render();
  } catch (e) { showError(e.message); }
});

$("themeBtn").addEventListener("click", () => {
  const html = document.documentElement;
  const dark = html.dataset.theme !== "dark";
  html.dataset.theme = dark ? "dark" : "light";
  $("themeBtn").textContent = dark ? "Light mode" : "Dark mode";
});

function render() {
  if (!state) return;
  $("app").classList.remove("hidden");
  const f = state.findings;
  $("dsName").textContent = state.dataset.name;
  $("statTotal").textContent = f.total;
  $("statDup").textContent = f.duplicates.length;
  $("statContra").textContent = f.contradictions.length;
  $("statStale").textContent = f.stale.length;
  $("statPoll").textContent = f.pollution.length;

  const score = f.health.score;
  const circ = 2 * Math.PI * 62;
  const arc = $("gaugeArc");
  arc.setAttribute("stroke-dasharray", (score / 100 * circ) + " " + circ);
  arc.setAttribute("stroke", score >= 75 ? "#00a878" : score >= 50 ? "#e1a317" : "#d63031");
  $("gaugeText").textContent = score;

  $("components").innerHTML = Object.entries(f.health.components).map(([name, c]) =>
    `<div class="comp"><span>${esc(name)}: ${Math.round(c.value * 100)}% of ${c.weight} points. ${esc(c.detail)}</span>` +
    `<div class="bar"><div class="fill" style="width:${Math.round(c.value * 100)}%"></div></div></div>`).join("");

  const ds = state.dataset.id;
  $("expJson").href = `/api/datasets/${ds}/export?format=json`;
  $("expJsonl").href = `/api/datasets/${ds}/export?format=jsonl`;
  $("expCsv").href = `/api/datasets/${ds}/export?format=csv`;
  $("reportLink").href = `/api/datasets/${ds}/report`;
  $("aiBlock").classList.toggle("hidden", !state.ai_configured);

  renderTable(); renderGraph(); renderTimeline(); renderRecs(); renderContras(); renderInspector();
}

function flagsHtml(rec) {
  const flags = (state.findings.flags_by_id || {})[rec.id] || [];
  if (!flags.length) return `<span class="flag clean">no flags</span>`;
  return flags.map(x => `<span class="flag ${esc(x)}">${esc(x)}</span>`).join("");
}

function visibleRecords() {
  const q = $("searchBox").value.trim().toLowerCase();
  const cat = $("catFilter").value;
  const issue = $("issueFilter").value;
  const flags = state.findings.flags_by_id || {};
  return state.records.filter(r => {
    if (r.archived) return false;
    if (q && !(r.content || "").toLowerCase().includes(q)) return false;
    if (cat && (r.category || "") !== cat) return false;
    if (issue === "clean" && (flags[r.id] || []).length) return false;
    if (issue && issue !== "clean" && !(flags[r.id] || []).includes(issue)) return false;
    return true;
  });
}

function renderTable() {
  const cats = [...new Set(state.records.map(r => r.category).filter(Boolean))].sort();
  const cur = $("catFilter").value;
  $("catFilter").innerHTML = `<option value="">All categories</option>` +
    cats.map(c => `<option ${c === cur ? "selected" : ""}>${esc(c)}</option>`).join("");
  const rows = visibleRecords();
  $("memTable").innerHTML = rows.map(r =>
    `<tr class="mem ${r.id === selectedId ? "selected" : ""}" data-id="${esc(r.id)}">
       <td>${esc((r.content || "").slice(0, 110))}</td>
       <td>${esc(r.category || "-")}</td>
       <td>${esc((r.created_at || "-").slice(0, 10))}</td>
       <td>${flagsHtml(r)}</td></tr>`).join("") ||
    `<tr><td colspan="4" class="note">No memories match.</td></tr>`;
  document.querySelectorAll("tr.mem").forEach(tr =>
    tr.addEventListener("click", () => { selectedId = tr.dataset.id; renderTable(); renderInspector(); }));
}
["searchBox", "catFilter", "issueFilter"].forEach(id =>
  $(id).addEventListener("input", renderTable));

function renderInspector() {
  const box = $("inspector");
  const rec = state.records.find(r => r.id === selectedId);
  if (!rec) { box.innerHTML = `<p class="note">Select a memory to inspect it.</p>`; return; }
  const others = state.records.filter(r => !r.archived && r.id !== rec.id);
  box.innerHTML = `
    <p><b>${esc(rec.content)}</b></p>
    <p class="kv">ID: <b>${esc(rec.id)}</b><br>
    Category: <b>${esc(rec.category || "-")}</b> &middot; Subject: <b>${esc(rec.subject || "-")}</b><br>
    Created: <b>${esc(rec.created_at || "-")}</b> &middot; Updated: <b>${esc(rec.updated_at || "-")}</b><br>
    Source: <b>${esc(rec.source || "-")}</b> &middot; Confidence: <b>${rec.confidence == null ? "-" : esc(rec.confidence)}</b><br>
    Entities: <b>${esc((rec.entities || []).join(", ") || "-")}</b><br>
    Tags: <b>${esc((rec.tags || []).join(", ") || "-")}</b></p>
    <p>${flagsHtml(rec)}</p>
    <h4 style="margin:8px 0 4px">Edit (working copy only)</h4>
    <textarea id="editContent">${esc(rec.content)}</textarea>
    <p><input id="editCategory" placeholder="category" value="${esc(rec.category || "")}">
       <input id="editSource" placeholder="source" value="${esc(rec.source || "")}"></p>
    <p><button type="button" id="saveEdit">Save edit</button>
       <button type="button" class="ghost" id="archiveBtn">Archive</button>
       <button type="button" class="danger" id="deleteBtn">Delete</button></p>
    <h4 style="margin:8px 0 4px">Merge another memory into this one</h4>
    <p><select id="mergeSel">${others.map(o =>
      `<option value="${esc(o.id)}">${esc((o.content || "").slice(0, 60))}</option>`).join("")}</select>
       <button type="button" class="ghost" id="mergeBtn">Merge</button></p>`;
  const ds = state.dataset.id;
  $("saveEdit").addEventListener("click", async () => {
    state = await post(`/api/datasets/${ds}/memories/${encodeURIComponent(rec.id)}/edit`,
      { content: $("editContent").value, category: $("editCategory").value || null,
        source: $("editSource").value || null });
    render();
  });
  $("archiveBtn").addEventListener("click", async () => {
    state = await post(`/api/datasets/${ds}/memories/${encodeURIComponent(rec.id)}/archive`);
    selectedId = null; render();
  });
  $("deleteBtn").addEventListener("click", async () => {
    if (!confirm("Delete this memory from the working copy? The original file is not touched.")) return;
    state = await post(`/api/datasets/${ds}/memories/${encodeURIComponent(rec.id)}/delete`);
    selectedId = null; render();
  });
  $("mergeBtn").addEventListener("click", async () => {
    const drop = $("mergeSel").value;
    if (!drop || !confirm("Merge the selected memory into this one? The other copy is removed from the working copy.")) return;
    state = await post(`/api/datasets/${ds}/merge`, { keep: rec.id, drop });
    render();
  });
}

function renderRecs() {
  const applied = new Set(state.dataset.applied || []);
  const recs = state.findings.recommendations.filter(r => !dismissed.has(r.id));
  $("recommendations").innerHTML = recs.length ? recs.map(r => `
    <div class="rec"><div class="txt"><span class="flag ${esc(r.kind)}">${esc(r.kind)}</span> ${esc(r.text)}</div>
    ${r.action !== "review" && !applied.has(r.id)
      ? `<button type="button" data-apply="${esc(r.id)}">Apply</button>` : ""}
    ${applied.has(r.id) ? `<span class="badge">applied</span>` : ""}
    <button type="button" class="ghost" data-dismiss="${esc(r.id)}">Dismiss</button></div>`).join("")
    : `<p class="note">No recommendations. Nothing flagged.</p>`;
  document.querySelectorAll("[data-apply]").forEach(b => b.addEventListener("click", async () => {
    if (!confirm("Apply this change to the working copy? Originals are never modified.")) return;
    state = await post(`/api/datasets/${state.dataset.id}/cleanup/${b.dataset.apply}/apply`);
    render();
  }));
  document.querySelectorAll("[data-dismiss]").forEach(b => b.addEventListener("click", () => {
    dismissed.add(b.dataset.dismiss); renderRecs();
  }));
}

function renderContras() {
  const list = state.findings.contradictions;
  $("contradictions").innerHTML = list.length ? list.map(c => `
    <div class="finding contra"><b>${esc(c.subject || "memory")} / ${esc(c.predicate)}</b>:
    ${esc(c.value_a)} <em>vs</em> ${esc(c.value_b)}<br>
    <span class="note">${esc(c.explanation)} Basis: ${esc(c.basis)}; detection confidence: ${esc(c.detection_confidence)}.</span></div>`).join("")
    : `<p class="note">No possible contradictions found.</p>`;
}

function renderTimeline() {
  const t = state.timeline;
  const svg = $("timeline");
  const max = Math.max(1, ...t.buckets.map(b => b.count));
  const w = 560, h = 160, bw = t.buckets.length ? Math.min(46, w / t.buckets.length - 6) : 0;
  svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
  svg.innerHTML = t.buckets.map((b, i) => {
    const bh = Math.round((b.count / max) * 110);
    const x = 10 + i * (w - 20) / Math.max(1, t.buckets.length);
    return `<rect class="timeline-bar" x="${x}" y="${130 - bh}" width="${bw}" height="${bh}"></rect>
      <text x="${x}" y="146">${esc(b.month.slice(2))}</text>
      <text x="${x}" y="${122 - bh}">${b.count}</text>`;
  }).join("");
  $("undatedNote").textContent = t.undated ? t.undated + " memories have no creation date." : "";
}

function renderGraph() {
  const svg = $("graph");
  const g = state.graph;
  const W = svg.clientWidth || 560, H = 430;
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  const nodes = g.nodes.map((n, i) => ({
    ...n,
    x: W / 2 + (i % 9 - 4) * 46 + (i * 37) % 31,
    y: H / 2 + (Math.floor(i / 9) % 7 - 3) * 46 + (i * 53) % 29,
    vx: 0, vy: 0,
  }));
  const byId = Object.fromEntries(nodes.map(n => [n.id, n]));
  const edges = g.edges.filter(e => byId[e.a] && byId[e.b]);
  for (let iter = 0; iter < 160; iter++) {
    for (let i = 0; i < nodes.length; i++) for (let j = i + 1; j < nodes.length; j++) {
      const a = nodes[i], b = nodes[j];
      let dx = a.x - b.x, dy = a.y - b.y;
      let d2 = dx * dx + dy * dy || 1;
      const f = 900 / d2;
      dx *= f; dy *= f;
      a.vx += dx; a.vy += dy; b.vx -= dx; b.vy -= dy;
    }
    for (const e of edges) {
      const a = byId[e.a], b = byId[e.b];
      const dx = b.x - a.x, dy = b.y - a.y;
      a.vx += dx * 0.02; a.vy += dy * 0.02; b.vx -= dx * 0.02; b.vy -= dy * 0.02;
    }
    for (const n of nodes) {
      n.vx += (W / 2 - n.x) * 0.004; n.vy += (H / 2 - n.y) * 0.004;
      n.x = Math.max(16, Math.min(W - 16, n.x + n.vx * 0.6));
      n.y = Math.max(16, Math.min(H - 16, n.y + n.vy * 0.6));
      n.vx *= 0.82; n.vy *= 0.82;
    }
  }
  const color = { memory: "#6c5ce7", person: "#00b8a9", topic: "#e1a317", project: "#0984e3", event: "#e17055" };
  const edgeColor = { mentions: "var(--line)", duplicate: "#6c5ce7", contradiction: "#d63031" };
  svg.innerHTML =
    edges.map(e => `<line x1="${byId[e.a].x}" y1="${byId[e.a].y}" x2="${byId[e.b].x}" y2="${byId[e.b].y}"
      stroke="${edgeColor[e.kind] || "#999"}" stroke-width="${e.kind === "mentions" ? 1 : 2}"/>`).join("") +
    nodes.map(n => {
      const isEnt = n.kind !== "memory";
      const r = isEnt ? 11 : 6;
      const fill = isEnt ? (color[n.kind] || "#00b8a9") : color.memory;
      return `<g ${isEnt ? "" : `data-node="${esc(n.id.slice(4))}" style="cursor:pointer"`}>
        <circle cx="${n.x}" cy="${n.y}" r="${r}" fill="${fill}" opacity="${isEnt ? 0.95 : 0.75}"/>
        ${isEnt ? `<text class="node-label" x="${n.x + 14}" y="${n.y + 4}">${esc(n.label)}</text>` : ""}
      </g>`;
    }).join("");
  svg.querySelectorAll("[data-node]").forEach(el => el.addEventListener("click", () => {
    selectedId = el.dataset.node; renderTable(); renderInspector();
    document.getElementById("inspector").scrollIntoView({ behavior: "smooth", block: "center" });
  }));
}

$("snapBtn").addEventListener("click", async () => {
  const f = $("snapInput").files[0];
  if (!f || !state) { showError("Load a dataset and choose a snapshot file first."); return; }
  const fd = new FormData(); fd.append("file", f);
  try { renderDiff(await post(`/api/datasets/${state.dataset.id}/snapshot`, fd)); }
  catch (e) { showError(e.message); }
});

$("demoDiffBtn").addEventListener("click", async () => {
  if (!state) { showError("Load the snapshot 1 demo dataset first."); return; }
  try { renderDiff(await post(`/api/datasets/${state.dataset.id}/demo-diff`, { demo: "personal-v2" })); }
  catch (e) { showError(e.message); }
});

function renderDiff(result) {
  const d = result.diff;
  const item = (r, cls, sign) => `<div class="${cls}">${sign} ${esc((r.content || "").slice(0, 120))} <span class="kv">(${esc(r.id)})</span></div>`;
  $("diffOut").innerHTML = `
    <p><b>${d.counts.added}</b> added &middot; <b>${d.counts.changed}</b> changed &middot;
       <b>${d.counts.removed}</b> removed &middot; <b>${d.counts.unchanged}</b> unchanged</p>
    <h3 class="diff-add">Added</h3>${d.added.map(r => item(r, "diff-add", "+")).join("") || "<p class='note'>None.</p>"}
    <h3 class="diff-del">Removed</h3>${d.removed.map(r => item(r, "diff-del", "-")).join("") || "<p class='note'>None.</p>"}
    <h3 class="diff-chg">Changed</h3>${d.changed.map(c =>
      `<div class="diff-chg">~ ${esc((c.before.content || "").slice(0, 110))}<br>&nbsp;&nbsp;now: ${esc((c.after.content || "").slice(0, 110))}</div>`).join("") || "<p class='note'>None.</p>"}`;
}

$("aiBtn").addEventListener("click", async () => {
  try {
    const out = await post(`/api/datasets/${state.dataset.id}/ai-assessment`);
    $("aiOut").innerHTML = `<div class="ai-box"><b>AI-generated assessment</b>
      <p>${esc(out.assessment)}</p>
      <p class="note">This paragraph was written by the configured AI provider. All findings
      and numbers on this page are deterministic.</p></div>`;
  } catch (e) { showError(e.message); }
});

init();

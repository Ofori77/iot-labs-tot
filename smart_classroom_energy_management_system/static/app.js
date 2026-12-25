"use strict";
const ROOM_NAME = "Room B204";                      // edit to your room
const $ = s => document.querySelector(s);
const esc = s => String(s).replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const ICONS = {
  room: '<path d="M4 21V5a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v16"/><path d="M9 21v-5h6v5M8 8h.01M12 8h.01M16 8h.01M8 12h.01M12 12h.01M16 12h.01"/>',
  overview: '<rect x="3" y="3" width="7" height="7" rx="2"/><rect x="14" y="3" width="7" height="7" rx="2"/><rect x="3" y="14" width="7" height="7" rx="2"/><rect x="14" y="14" width="7" height="7" rx="2"/>',
  history: '<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5M12 7v5l3 2"/>',
  users: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/>',
  bulb: '<path d="M9 18h6M10 22h4"/><path d="M8.6 15.3A7 7 0 1 1 15.4 15.3C14.5 16 14 16.7 14 18h-4c0-1.3-.5-2-1.4-2.7Z"/>',
  shield: '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10"/><path d="m9 12 2 2 4-4"/>',
  arrow: '<path d="M5 12h14M13 6l6 6-6 6"/>',
  close: '<path d="m18 6-12 12M6 6l12 12"/>',
  logout: '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9"/>',
  system: '<path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0"/><circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="18" r="2"/>',
};
const icon = (n, size = 20) => `<svg aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${ICONS[n]}</svg>`;
const MODES = {AUTO: "AUTO", FORCE_ON: "FORCE ON", FORCE_OFF: "FORCE OFF"};
const RANGES = {"1H": {ms: 36e5, n: 12}, "Today": {n: 24}, "7D": {ms: 7 * 864e5, n: 7}};
const app = {snap: null, lastMsg: 0, ws: null, retries: 0, tab: "overview", range: "1H", hrange: "Today",
  token: sessionStorage.getItem("token") || "", dirty: false, rows: null, hrows: null, lastCount: null};

/* ---------- helpers ---------- */
const uid = () => (crypto.randomUUID ? crypto.randomUUID() : String(Date.now()) + Math.random());
const people = n => `${n} ${n === 1 ? "person" : "people"}`;
function toast(msg, err = false) {
  const el = document.createElement("div");
  el.className = "toast" + (err ? " err" : ""); el.textContent = msg;
  $("#toasts").append(el); setTimeout(() => el.remove(), 4000);
}
function fmtEnergy(kwh) {
  const wh = kwh * 1000, a = Math.abs(wh);
  return a >= 1000 ? [kwh.toFixed(2), "kWh"] : [wh.toFixed(a < 1 ? 3 : 1), "Wh"];
}
function fmtTime(d) {
  const t = d.toLocaleTimeString([], {hour: "numeric", minute: "2-digit"});
  return d.toDateString() === new Date().toDateString() ? t : `${d.toLocaleDateString([], {weekday: "short"})} ${t}`;
}

/* ---------- chrome (header, nav) ---------- */
function renderChrome() {
  $("#room").textContent = ROOM_NAME;
  $("#brand-mark").innerHTML = icon("room", 19);
  const tabs = [["overview", "Overview"], ["history", "History"], ["system", "System"]];
  $("#nav").innerHTML = tabs.map(([k, l]) =>
    `<button class="${app.tab === k ? "active" : ""}" data-a="tab" data-v="${k}"${app.tab === k ? ' aria-current="page"' : ""}>${icon(k, 17)}${l}</button>`).join("");
  $("#bnav").innerHTML = tabs.map(([k, l]) =>
    `<button class="${app.tab === k ? "active" : ""}" data-a="tab" data-v="${k}">${icon(k)}<span>${l}</span></button>`).join("")
    + (app.token ? `<button data-a="signout">${icon("logout")}<span>Sign out</span></button>` : "");
  const role = $("#role");
  role.textContent = app.token ? "Manager" : "Student";
  role.dataset.a = app.token ? "signout" : "login-open";
  role.title = app.token ? "Sign out" : "Manager sign in";
}
function showTab(k) { app.tab = k; renderChrome(); ({overview: buildOverview, history: buildHistory, system: buildSystem})[k](); }

/* ---------- overview ---------- */
function buildOverview() {
  $("#view").innerHTML = `<main>
  <div id="banner"></div>
  <div class="bento-grid">
    <section class="card hero-card" id="hero" data-tone="uncertain"><div class="hero-dots"></div><div class="hero-arc"></div>
      <div class="hero-content">
        <span class="trust-pill">${icon("shield", 14)}<span id="h-trust">—</span></span>
        <div><p class="eyebrow hero-eyebrow">ROOM STATUS</p><h1 id="h-status" aria-live="polite">CONNECTING</h1><p class="hero-note" id="h-note">Waiting for the classroom sensors.</p></div>
        <div class="people-pill">${icon("users", 17)}<strong id="h-people">— / —</strong> People</div>
      </div></section>
    <section class="card chart-card">
      <div class="card-heading"><div><p class="eyebrow">LIVE INSIGHT</p><h2>Occupancy Trend</h2></div>
        <div class="segmented" aria-label="Chart range">${Object.keys(RANGES).map(r => `<button data-a="range" data-v="${r}" class="${r === app.range ? "selected" : ""}">${r}</button>`).join("")}</div></div>
      <div class="chart-wrap"><div class="capacity-line" id="cap-line"><span id="cap-label">Capacity</span></div>
        <div class="bars" id="bars" role="img" aria-label="Occupancy trend"></div>
        <p class="empty" id="bars-empty" hidden></p><div class="axis" id="bars-axis"></div></div>
      <div class="chart-footer"><span><i class="legend-blue"></i>People count</span><strong id="now-count">— now</strong></div>
    </section>
    <section class="card metric-card">
      <div class="icon-chip">${icon("users")}</div>
      <div class="card-heading compact"><div><p class="eyebrow">CAPACITY</p><h2>Capacity &amp; Trust</h2></div><span class="danger-badge" id="over-badge" hidden>OVER CAPACITY</span></div>
      <div class="large-metric"><strong id="c-count">—</strong><span>of <span id="c-cap">—</span></span></div>
      <div class="progress" id="c-prog"><i style="width:0"></i></div>
      <div class="trust-row"><span class="trust-dot" id="t-dot">${icon("shield", 15)}</span>
        <div><strong id="t-title">—</strong><span id="t-reason"></span></div><time id="t-time"></time></div>
    </section>
    <section class="card metric-card energy-card">
      <div class="card-heading compact"><div class="icon-chip lime">${icon("bulb")}</div><span class="mode-pill" id="mode-pill">—</span></div>
      <div><p class="eyebrow">LIGHTING &amp; ENERGY</p><h2>Lamp <span id="lamp" class="lamp-off">—</span></h2><p class="muted" id="mode-note"></p></div>
      <div class="energy-stats"><div><span>Saved today</span><strong id="e-today">—</strong></div><div><span>Total saved</span><strong id="e-total">—</strong></div></div>
      <p class="muted" id="e-net"></p>
    </section>
    <div id="manager-slot" style="display:contents"></div>
  </div></main>`;
  renderManager(); if (app.snap) applySnapshot(app.snap); loadOverview(); tick();
}

function renderManager() {
  if (app.tab === "system") { buildSystem(); return; }
  const slot = $("#manager-slot"); if (!slot) return;
  slot.innerHTML = !app.token ? `<section class="card manager-card sign-in-card"><div class="manager-pattern"></div>
    <div class="icon-chip dark">${icon("shield")}</div>
    <div><p class="eyebrow">MANAGER ACCESS</p><h2>Need to make a change?</h2><p>Sign in to manage lighting overrides and reconcile the room count.</p></div>
    <button class="lime-button" data-a="login-open">Manager Sign In ${icon("arrow", 17)}</button></section>`
  : `<section class="card manager-card manager-controls">
    <div class="manager-title"><div><p class="eyebrow">MANAGER MODE</p><h2>Room controls</h2></div><span>Active</span></div>
    <div class="mode-toggle" id="modes">${Object.entries(MODES).map(([k, l]) => `<button data-a="mode" data-v="${k}">${l}</button>`).join("")}</div>
    <div class="reconcile"><label>Reconcile Count</label>
      <div class="stepper"><button data-a="minus" aria-label="Decrease count">−</button><input id="r-count" type="number" min="0" max="1000" value="0" inputmode="numeric" aria-label="People in the room"><button data-a="plus" aria-label="Increase count">+</button></div>
      <input id="r-reason" aria-label="Reason for adjustment" placeholder="Reason for adjustment" maxlength="150">
      <button class="lime-button apply-button" data-a="apply">Apply &amp; Restore Trusted</button>
      <button class="ghost-button" data-a="empty">Room is empty</button></div></section>`;
  if (app.snap) applySnapshot(app.snap);
}

function applySnapshot(s) {
  app.snap = s;
  const count = s.occupancy.count, cap = s.overCapacity.capacity, over = s.overCapacity.over;
  const trusted = s.confidence.state === "TRUSTED", free = s.isFree.free;
  let tone, label, note;
  if (free === null || free === undefined) [tone, label, note] = ["uncertain", "STATUS UNCERTAIN", trusted ? "No one counted. Confirming the room is vacant." : "We\u2019re checking conflicting sensor signals."];
  else if (free) [tone, label, note] = ["free", "FREE", "The room is ready for your next class."];
  else [tone, label, note] = [over ? "over" : "occupied", "OCCUPIED", over ? `${people(count - cap)} above the safe capacity.` : "Class is in session. Space is available."];
  document.title = `${label[0] + label.slice(1).toLowerCase()} · Smart Classroom`;
  applySystem(s);
  if (!$("#hero")) return;
  $("#hero").dataset.tone = tone;
  $("#h-trust").textContent = trusted ? "TRUSTED" : "UNCERTAIN";
  $("#h-status").textContent = label; $("#h-status").className = label.length > 10 ? "long-status" : "";
  $("#h-note").textContent = note;
  $("#h-people").textContent = `${trusted ? "" : "~"}${count} / ${cap}`;
  $("#now-count").textContent = `${count} now`;
  $("#c-count").textContent = count; $("#c-cap").textContent = cap;
  $("#c-prog").className = "progress" + (over ? " over" : "");
  $("#c-prog i").style.width = `${Math.min(count / cap, 1) * 100}%`;
  $("#over-badge").hidden = !over;
  $("#t-dot").className = "trust-dot" + (trusted ? "" : " uncertain");
  $("#t-title").textContent = trusted ? "Trusted count" : "Count uncertain";
  $("#t-reason").textContent = s.confidence.reason;
  $("#t-time").textContent = fmtTime(new Date(s.confidence.updatedAt));
  const lamp = $("#lamp"); lamp.textContent = s.lightsOn.on ? "ON" : "OFF"; lamp.className = s.lightsOn.on ? "lamp-on" : "lamp-off";
  const mode = s.mode.mode;
  $("#mode-pill").textContent = MODES[mode];
  $("#mode-note").textContent = mode === "AUTO" ? "10-minute vacancy rule is active" : "Manual override is active";
  const e = s.energySaved, [t, tu] = fmtEnergy(e.todayKWh), [a, au] = fmtEnergy(e.totalKWh);
  $("#e-today").innerHTML = `${t} <small>${tu}</small>`; $("#e-total").innerHTML = `${a} <small>${au}</small>`;
  $("#e-net").textContent = `Net of system power: ${fmtEnergy(e.netTodayKWh).join(" ")} today`;
  document.querySelectorAll("#modes button").forEach(b => b.classList.toggle("active", b.dataset.v === mode));
  const rc = $("#r-count"); if (rc && !app.dirty) rc.value = count;
  if (app.lastCount !== null && app.lastCount !== count) { clearTimeout(app.refresh); app.refresh = setTimeout(reloadHistory, 1500); }
  app.lastCount = count;
}

/* ---------- history data ---------- */
async function fetchHistory(key) {
  const now = Date.now(), n = RANGES[key].n; let t0;
  if (key === "Today") { const d = new Date(); d.setHours(0, 0, 0, 0); t0 = Math.min(d.getTime(), now - 36e5); }
  else t0 = now - RANGES[key].ms;
  const from = new Date(t0).toISOString().replace(/\.\d+Z$/, "Z");
  try {
    const r = await fetch(`/history/occupancy?from=${from}`);
    if (!r.ok) throw new Error(r.status);
    return {rows: (await r.json()).history, t0, t1: now, n, key};
  } catch { return {rows: null, t0, t1: now, n, key}; }
}
function binRows(rows, t0, t1, n) {
  const dt = (t1 - t0) / n, out = []; let i = 0, last = 0;
  const pts = rows.map(r => ({t: Date.parse(r.time), v: r.count}));
  for (let b = 0; b < n; b++) {
    const end = t0 + (b + 1) * dt; let peak = last;
    while (i < pts.length && pts[i].t < end) { last = pts[i].v; peak = Math.max(peak, last); i++; }
    out.push(peak);
  }
  return out;
}
function axisLabels(res) {
  const at = f => new Date(res.t0 + (res.t1 - res.t0) * f);
  const f = res.key === "7D" ? d => d.toLocaleDateString([], {weekday: "short"}).toUpperCase()
    : res.key === "1H" ? d => d.toLocaleTimeString([], {hour: "numeric", minute: "2-digit"})
    : d => d.toLocaleTimeString([], {hour: "numeric"});
  return [0, 0.5, 1].map(x => `<span>${f(at(x))}</span>`).join("");
}
async function loadOverview() { app.rows = await fetchHistory(app.range); renderBars(); }
function renderBars() {
  const wrap = $("#bars"), res = app.rows; if (!wrap || !res) return;
  const cap = app.snap ? app.snap.overCapacity.capacity : 30, empty = $("#bars-empty");
  const has = res.rows && res.rows.length;
  empty.hidden = !!has; empty.textContent = res.rows ? "No data in this period yet" : "History unavailable";
  $("#bars-axis").innerHTML = axisLabels(res);
  if (!has) { wrap.innerHTML = ""; return; }
  const vals = binRows(res.rows, res.t0, res.t1, res.n), max = Math.max(Math.ceil(cap * 1.2), ...vals);
  $("#cap-line").style.top = `${(1 - cap / max) * 100}%`; $("#cap-label").textContent = `Capacity ${cap}`;
  wrap.innerHTML = vals.map(v => `<div class="bar-slot"><button class="bar" style="height:${Math.max(5, v / max * 100)}%" aria-label="${people(v)}" data-value="${people(v)}"></button></div>`).join("");
}
const reloadHistory = () => app.tab === "overview" ? loadOverview() : app.tab === "history" ? loadHistory() : loadSystem();

/* ---------- history view ---------- */
function buildHistory() {
  $("#view").innerHTML = `<main class="history-view">
  <div class="page-title"><div><p class="eyebrow">${esc(ROOM_NAME.toUpperCase())}</p><h1>Activity History</h1><p>Occupancy and lighting activity over time.</p></div>
    <div class="segmented history-range">${Object.keys(RANGES).map(r => `<button data-a="hrange" data-v="${r}" class="${r === app.hrange ? "selected" : ""}">${r}</button>`).join("")}</div></div>
  <section class="card history-chart"><div class="card-heading"><div><p class="eyebrow">OCCUPANCY &amp; LIGHTING</p><h2>Room activity</h2></div>
    <div class="history-legend"><span><i class="count-dot"></i>People</span><span><i class="lamp-block"></i>Lamp ON</span></div></div>
    <div class="range-chart" id="hchart"></div></section>
  <section class="card log-card"><div class="card-heading"><div><p class="eyebrow">AUDIT TRAIL</p><h2>State log</h2></div><span class="record-count" id="rec-count">0 records</span></div>
    <div class="log-table" id="log-table"></div><div class="log-cards" id="log-cards"></div></section></main>`;
  loadHistory();
}
async function loadHistory() {
  app.hrows = await fetchHistory(app.hrange);
  const from = new Date(app.hrows.t0).toISOString().replace(/\.\d+Z$/, "Z");
  try { const r = await fetch(`/history/events?from=${from}`); app.hevents = r.ok ? (await r.json()).events : []; } catch { app.hevents = []; }
  renderHistory();
}
function buildLog(rows, events) {
  const names = {ENTRY: ["Entry detected", "Doorway to inner zone"], EXIT: ["Exit detected", "Inner zone to doorway"],
    CANCEL: ["Crossing cancelled", null], UNCERTAIN: ["Count uncertain", null], RECONCILE: ["Count reconciled", null],
    MODE: ["Mode changed", null], CONFIG: ["Setting changed", null]};
  return (events || []).slice(0, 60).map(ev => {
    const t = Date.parse(ev.time); let row = null;
    for (const r of rows) { if (Date.parse(r.time) <= t) row = r; else break; }
    const [event, fixed] = names[ev.kind] || [ev.kind, null];
    const detail = fixed || (ev.kind === "MODE" ? (MODES[ev.detail] || ev.detail) : ev.detail) || "—";
    return {t: new Date(ev.time), event, detail, on: row ? row.on : false,
      st: ev.kind === "RECONCILE" ? "RESTORED" : ev.kind === "UNCERTAIN" ? "UNCERTAIN" : (row ? row.state : "TRUSTED")};
  });
}
function renderHistory() {
  const box = $("#hchart"), res = app.hrows; if (!box || !res) return;
  const has = res.rows && res.rows.length;
  if (!has) {
    box.innerHTML = `<p class="empty">${res.rows ? "No data in this period yet" : "History unavailable"}</p>`;
    $("#log-table").innerHTML = $("#log-cards").innerHTML = ""; $("#rec-count").textContent = "0 records"; return;
  }
  const {rows, t0, t1} = res, X = t => Math.min(800, Math.max(0, (t - t0) / (t1 - t0) * 800));
  const max = Math.max(4, ...rows.map(r => r.count)), Y = v => 200 - v / max * 180;
  const pts = rows.map(r => ({x: X(Date.parse(r.time)), v: r.count, on: r.on}));
  let line = `M ${pts[0].x} ${Y(pts[0].v)}`;
  for (let i = 1; i < pts.length; i++) line += ` L ${pts[i].x} ${Y(pts[i - 1].v)} L ${pts[i].x} ${Y(pts[i].v)}`;
  line += ` L 800 ${Y(pts[pts.length - 1].v)}`;
  let rects = "", start = null; const rect = (a, b) => `<rect x="${a}" y="0" width="${Math.max(b - a, 1)}" height="200" fill="rgba(208,234,255,.55)"/>`;
  pts.forEach(p => { if (p.on && start === null) start = p.x; if (!p.on && start !== null) { rects += rect(start, p.x); start = null; } });
  if (start !== null) rects += rect(start, 800);
  box.innerHTML = `<svg viewBox="0 0 800 220" preserveAspectRatio="none" role="img" aria-label="People count with lamp-on shading">
    <defs><linearGradient id="area" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0b79c2" stop-opacity=".24"/><stop offset="1" stop-color="#0b79c2" stop-opacity=".02"/></linearGradient></defs>
    ${rects}<path d="${line} L 800 200 L ${pts[0].x} 200 Z" fill="url(#area)"/>
    <path d="${line}" fill="none" stroke="#0b79c2" stroke-width="3" stroke-linejoin="round" vector-effect="non-scaling-stroke"/></svg>
    <div class="axis">${axisLabels(res)}</div>`;
  const log = buildLog(rows, app.hevents), cls = s => s === "UNCERTAIN" ? "uncertain" : s === "RESTORED" ? "restored" : "", nm = s => s === "TRUSTED" ? "Trusted" : s[0] + s.slice(1).toLowerCase();
  $("#rec-count").textContent = `${log.length} records`;
  $("#log-table").innerHTML = `<div class="log-head"><span>Time</span><span>Event</span><span>Details</span><span>Lamp</span><span>Trust</span></div>` + log.map(r =>
    `<div class="log-row"><span>${fmtTime(r.t)}</span><strong>${esc(r.event)}</strong><span>${esc(r.detail)}</span><span class="lamp-tag ${r.on ? "on" : "off"}">${r.on ? "ON" : "OFF"}</span><span class="state-tag ${cls(r.st)}">${nm(r.st)}</span></div>`).join("");
  $("#log-cards").innerHTML = log.map(r =>
    `<article><div><time>${fmtTime(r.t)}</time><span class="state-tag ${cls(r.st)}">${nm(r.st)}</span></div><h3>${esc(r.event)}</h3><p>${esc(r.detail)}</p><span class="lamp-tag ${r.on ? "on" : "off"}">Lamp ${r.on ? "ON" : "OFF"}</span></article>`).join("");
}

/* ---------- connection, banner ---------- */
function connect() {
  app.ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/events/stateChanged`);
  app.ws.onopen = () => { app.retries = 0; };
  app.ws.onmessage = ev => { app.lastMsg = Date.now(); applySnapshot(JSON.parse(ev.data).fullState); tick(); };
  app.ws.onclose = () => { setTimeout(connect, Math.min(1000 * 2 ** app.retries++, 8000)); tick(); };
  app.ws.onerror = () => app.ws.close();
}
function tick() {
  const open = app.ws && app.ws.readyState === WebSocket.OPEN, age = Date.now() - app.lastMsg;
  const stale = !open || age > 5000;
  $("#live").className = "live-pill" + (!open ? " reconnect" : stale ? " stale" : "");
  $("#live-text").textContent = !open ? "Reconnecting" : stale ? "Stale" : "Live";
  $("#shell").classList.toggle("is-stale", stale && !!app.snap);
  const banner = $("#banner"), s = app.snap; if (!banner) return;
  let b = null;
  if (stale && s) b = [false, "Connection delayed", open ? `Latest update was ${Math.round(age / 1000)} seconds ago. Values may be out of date.` : "Reconnecting to the classroom. Values may be out of date."];
  else if (s && s.overCapacity.over) b = [true, "Room is over capacity", `Current count is ${people(s.occupancy.count - s.overCapacity.capacity)} above the safe capacity.`];
  else if (s && s.confidence.state !== "TRUSTED") b = [false, "Count not verified", `${s.confidence.reason}. A manager can reconcile the count.`];
  else if (s && s.mode.mode !== "AUTO") b = [false, "Manual lighting override", `${MODES[s.mode.mode]} is active. Return to Auto when the override is no longer needed.`];
  banner.innerHTML = b ? `<div class="notice${b[0] ? " critical" : ""}" role="status">${icon(b[0] ? "users" : "history")}<div><strong>${b[1]}</strong><span>${esc(b[2])}</span></div></div>` : "";
}

/* ---------- manager actions ---------- */
async function post(path, body, token = app.token, method = "POST") {
  try {
    const r = await fetch(path, {method, headers: {"Content-Type": "application/json", Authorization: `Bearer ${token}`},
      body: JSON.stringify({...body, requestId: uid()})});
    const j = await r.json().catch(() => ({}));
    return {ok: r.ok, status: r.status, data: j, detail: typeof j.detail === "string" ? j.detail : r.status === 422 ? "Invalid input." : ""};
  } catch { return {ok: false, status: 0, detail: "Cannot reach the classroom."}; }
}
async function act(path, body, btn, okMsg, method = "POST") {
  btn.disabled = true;
  const r = await post(path, body, app.token, method);
  btn.disabled = false;
  if (r.ok) { toast(okMsg); return true; }
  if (r.status === 401) { signOut(); toast("Token not accepted. Sign in again.", true); }
  else toast(r.detail || `Error ${r.status}`, true);
  return false;
}
function signOut() { app.token = ""; sessionStorage.removeItem("token"); app.dirty = false; renderChrome(); renderManager(); }
function openLogin() {
  $("#modal").innerHTML = `<div class="modal-backdrop" data-a="login-bg"><section class="login-sheet" role="dialog" aria-modal="true" aria-labelledby="login-title">
    <button class="close-button" data-a="login-close" aria-label="Close sign in">${icon("close")}</button>
    <div class="brand-mark large">${icon("shield", 23)}</div><p class="eyebrow">SECURE ACCESS</p><h2 id="login-title">Manager Sign In</h2>
    <p>Enter the manager token shown when the system started.</p>
    <label>Manager token<input id="tok" type="password" autocomplete="off" placeholder="Paste your token"></label>
    <p class="login-err" id="login-err" role="alert"></p>
    <button class="primary-button" data-a="login-go">Sign in ${icon("arrow", 17)}</button></section></div>`;
  $("#tok").focus();
}
const closeLogin = () => { $("#modal").innerHTML = ""; };
async function login(btn) {
  const t = $("#tok").value.trim(), err = $("#login-err");
  if (!t) { err.textContent = "Enter your manager token."; return; }
  btn.disabled = true; err.textContent = "";
  const r = await post("/auth/login", {}, t);
  btn.disabled = false;
  if (!r.ok) { err.textContent = r.status === 401 ? "That token wasn't accepted." : (r.detail || "Couldn't sign in."); return; }
  app.token = t; sessionStorage.setItem("token", t); closeLogin(); renderChrome(); renderManager(); toast("Signed in as manager");
}

/* ---------- events ---------- */
document.addEventListener("click", async e => {
  const el = e.target.closest("[data-a]"); if (!el) return;
  if (el.dataset.a === "login-bg" && e.target !== el) return;
  const v = el.dataset.v, rc = $("#r-count"), stepTo = d => { rc.value = Math.max(0, (parseInt(rc.value) || 0) + d); app.dirty = true; };
  switch (el.dataset.a) {
    case "tab": if (v !== app.tab) showTab(v); break;
    case "range": app.range = v; document.querySelectorAll('[data-a="range"]').forEach(b => b.classList.toggle("selected", b === el)); loadOverview(); break;
    case "hrange": app.hrange = v; document.querySelectorAll('[data-a="hrange"]').forEach(b => b.classList.toggle("selected", b === el)); loadHistory(); break;
    case "mode": await act("/actions/setMode", {mode: v}, el, "Lighting mode updated"); break;
    case "minus": stepTo(-1); break;
    case "plus": stepTo(1); break;
    case "apply":
      if (await act("/actions/reconcileCount", {count: parseInt(rc.value) || 0, reason: $("#r-reason").value.trim() || "Manual room check"}, el, "Count restored")) { app.dirty = false; $("#r-reason").value = ""; }
      break;
    case "save-cap": if (await act("/properties/capacity", {capacity: parseInt($("#in-cap").value)}, el, "Capacity updated", "PUT")) clearDirty(el); break;
    case "save-off": if (await act("/properties/offDelay", {seconds: Math.round(parseFloat($("#in-off").value) * 60)}, el, "Switch-off delay updated", "PUT")) clearDirty(el); break;
    case "save-energy": if (await act("/energy/config", {lampPowerW: parseFloat($("#in-lamp").value), systemOverheadW: parseFloat($("#in-over").value)}, el, "Energy assumptions updated", "PUT")) clearDirty(el); break;
    case "copy-pub": copyText(`${app.pub || location.origin}/ui`, app.pub ? "Public link copied." : "Link copied (works on this network)."); break;
    case "share-mgr": {
      const r = await post("/auth/shareToken", {hours: parseInt($("#share-h").value)});
      if (!r.ok) { toast(r.status === 401 ? "Only the main manager token can create links." : (r.detail || "Could not create link."), true); break; }
      const link = `${r.data.publicUrl || location.origin}/ui#token=${r.data.token}`;
      $("#share-out").textContent = link; copyText(link, `Manager link copied. It expires in ${r.data.expiresInHours} h.`); break;
    }
    case "empty": if (await act("/actions/reconcileCount", {count: 0, reason: "Room is empty (manager check)"}, el, "Count reset to 0")) app.dirty = false; break;
    case "login-open": openLogin(); break;
    case "login-close": case "login-bg": closeLogin(); break;
    case "login-go": login(el); break;
    case "signout": signOut(); toast("Signed out"); break;
  }
});
document.addEventListener("keydown", e => {
  if (e.key === "Escape") closeLogin();
  if (e.key === "Enter" && e.target.id === "r-count") document.querySelector('[data-a="apply"]').click();
  if (e.key === "Enter" && e.target.id === "tok") login(document.querySelector('[data-a="login-go"]'));
});

/* ---------- system tab ---------- */
const SENSORS = [["ultrasonic1", "Ultrasonic 1 (inner zone)"], ["ultrasonic2", "Ultrasonic 2 (inner zone)"],
  ["irLeft", "IR left (doorway)"], ["irRight", "IR right (doorway)"], ["pir", "PIR (seating area)"]];
function sensorInfo(k, v) {
  if (k.startsWith("ultrasonic")) return v.fault ? ["Fault", "uncertain", "No echo from the sensor"]
    : [v.obstructed ? "Blocked" : "Clear", v.obstructed ? "restored" : "", `${v.distanceCm ?? "—"} cm · floor ${v.baselineCm ?? "—"} cm`];
  if (k === "pir") return [v.motion ? "Motion" : "No motion", v.motion ? "restored" : "", "Seating-area motion evidence"];
  return [v.obstacle ? "Obstacle" : "Clear", v.obstacle ? "restored" : "", "Doorway reflective detector"];
}
const clearDirty = el => el.closest(".card").querySelectorAll(".sys-in").forEach(i => delete i.dataset.dirty);
function fillInput(id, v) { const el = $(id); if (el && !el.dataset.dirty && el !== document.activeElement) el.value = v; }
function applySystem(s) {
  const box = $("#sensor-list"); if (!box || !s.sensors) return;
  box.innerHTML = SENSORS.map(([k, name]) => { const [st, cls, sub] = sensorInfo(k, s.sensors[k]);
    return `<div class="sensor"><div><strong>${name}</strong><span>${esc(sub)}</span></div><span class="state-tag ${cls}">${st}</span></div>`; }).join("");
  fillInput("#in-cap", s.capacity.capacity); fillInput("#in-off", +(s.offDelay.seconds / 60).toFixed(2));
}
function buildSystem() {
  const mgr = !!app.token, ro = mgr ? "" : "disabled";
  $("#view").innerHTML = `<main class="history-view">
  <div class="page-title"><div><p class="eyebrow">${esc(ROOM_NAME.toUpperCase())}</p><h1>System</h1><p>Sensor health, room settings and energy.</p></div></div>
  <div class="system-grid">
    <section class="card pad"><div class="card-heading"><div><p class="eyebrow">DIAGNOSTICS</p><h2>Sensors</h2></div></div><div id="sensor-list"></div></section>
    <section class="card pad"><div class="card-heading"><div><p class="eyebrow">SETTINGS</p><h2>Room settings</h2></div></div>
      <label class="field" for="in-cap">Capacity (people)</label>
      <div class="field-row"><input class="sys-in" id="in-cap" type="number" min="1" max="500" ${ro}><button class="small-btn" data-a="save-cap" ${ro}>Save</button></div>
      <label class="field" for="in-off">Switch the lamp off after the room has been empty for (minutes)</label>
      <div class="field-row"><input class="sys-in" id="in-off" type="number" min="0.2" max="1440" step="0.1" ${ro}><button class="small-btn" data-a="save-off" ${ro}>Save</button></div>
      ${mgr ? "" : '<p class="muted">Sign in as a manager to change settings.</p>'}</section>
    <section class="card pad"><div class="card-heading"><div><p class="eyebrow">ACCESS &amp; SHARING</p><h2>Remote access</h2></div></div>
      <p class="muted" id="pub-link">Checking…</p>
      <div class="field-row"><button class="small-btn" data-a="copy-pub">Copy link</button></div>
      ${mgr ? `<label class="field" for="share-h">Temporary manager link</label>
      <div class="field-row"><select id="share-h"><option value="1">1 hour</option><option value="24" selected>24 hours</option><option value="168">7 days</option></select><button class="small-btn" data-a="share-mgr">Create link</button></div>
      <p class="muted" id="share-out"></p>` : '<p class="muted">Sign in as a manager to share control.</p>'}</section>
    <section class="card pad wide"><div class="card-heading"><div><p class="eyebrow">ENERGY</p><h2>Energy performance</h2></div></div>
      <div class="kpis" id="kpis"><p class="muted">Collecting data…</p></div>
      <div class="progress" id="on-share"><i style="width:0"></i></div>
      <p class="muted small" id="kpi-note"></p>
      <details class="assume"><summary>Power assumptions</summary>
        <label class="field" for="in-lamp">Lamp power (W) and system power: Pi, sensors, LCD (W)</label>
        <div class="field-row"><input class="sys-in" id="in-lamp" type="number" min="0" step="0.01" ${ro} aria-label="Lamp power in watts"><input class="sys-in" id="in-over" type="number" min="0" step="0.1" ${ro} aria-label="System power in watts"><button class="small-btn" data-a="save-energy" ${ro}>Save</button></div></details>
      <div class="energy-table" id="energy-days"></div></section>
  </div></main>`;
  if (app.snap) applySystem(app.snap); loadSystem();
}
async function loadSystem() {
  const get = async p => { try { const r = await fetch(p); return r.ok ? await r.json() : null; } catch { return null; } };
  const [d, w, c, info] = await Promise.all([get("/energy/daily"), get("/energy/weekly"), get("/energy/config"), get("/info")]);
  app.pub = info && info.publicUrl;
  const pl = $("#pub-link"); if (pl) pl.textContent = app.pub ? `Public link: ${app.pub}/ui` : "No public link yet. It appears when the Pi is online and remote access is installed.";
  const box = $("#energy-days"); if (!box) return;
  const kwh = v => fmtEnergy(v).join(" ");
  const head = k => `<div class="log-head"><span>${k}</span><span>Monitored</span><span>Lamp</span><span>Gross</span><span>Net</span></div>`;
  const rows = (list, key) => list.map(x => `<div class="log-row"><span>${esc(x[key])}</span><strong>${(x.monitoredS / 3600).toFixed(1)} h</strong><span>${(x.lampOnS / 3600).toFixed(1)} h on</span><span>${kwh(x.grossKWh)}</span><span>${kwh(x.netKWh)}</span></div>`).join("");
  box.innerHTML = d && w && d.days.length ? head("Day") + rows(d.days.slice(0, 7), "day") + head("Week") + rows(w.weeks.slice(0, 4), "week")
    : `<p class="muted">${d ? "No energy data yet. It builds up while the system runs." : "Energy history unavailable."}</p>`;
  const today = new Date().toLocaleDateString("en-CA"), t = d && d.days.find(x => x.day === today), k = $("#kpis");
  if (k && c) {
    if (!t) k.innerHTML = '<p class="muted">No energy data for today yet. It builds up while the system runs.</p>';
    else {
      const h = s => (s / 3600).toFixed(1), wh = s => s / 3600 * c.lampPowerW, e = x => fmtEnergy(x / 1000).join(" ");
      const base = wh(t.monitoredS), actual = wh(t.lampOnS), gross = base - actual, over = c.systemOverheadW * t.monitoredS / 3600;
      const tile = (l, v, sub) => `<div class="kpi"><span>${l}</span><strong>${v}</strong>${sub ? `<small>${sub}</small>` : ""}</div>`;
      k.innerHTML = tile("Monitored today", `${h(t.monitoredS)} h`) + tile("Lamp on", `${h(t.lampOnS)} h`, "commanded state")
        + tile("Lamp off", `${h(t.monitoredS - t.lampOnS)} h`, `${base ? (gross / base * 100).toFixed(0) : 0}% of the time`)
        + tile("Used by lamp", e(actual), `${e(base)} if always on`) + tile("Saved (gross)", e(gross))
        + tile("System power", e(over), "Pi, sensors, LCD") + tile("Saved (net)", e(gross - over), gross - over < 0 ? "system uses more than the lamp saves" : "after system power");
      $("#on-share i").style.width = `${t.monitoredS ? t.lampOnS / t.monitoredS * 100 : 0}%`;
      $("#kpi-note").textContent = `Lamp rating ${c.lampPowerW} W. Baseline: lamp always on while monitored.`;
    }
  }
  if (c) { fillInput("#in-lamp", c.lampPowerW); fillInput("#in-over", c.systemOverheadW); }
}
document.addEventListener("input", e => { if (e.target.classList.contains("sys-in")) e.target.dataset.dirty = "1"; if (e.target.id === "r-count") app.dirty = true; });

/* ---------- alert streams ---------- */
function listen(kind, fn) {
  const open = () => { const ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/events/${kind}`);
    ws.onmessage = e => fn(JSON.parse(e.data)); ws.onclose = () => setTimeout(open, 3000); ws.onerror = () => ws.close(); };
  open();
}
listen("uncertainty", ev => toast(`Count unverified: ${ev.detail}`, true));
listen("capacityAlert", ev => toast(`Over capacity: ${ev.detail}`, true));

async function copyText(text, msg) {
  try { await navigator.clipboard.writeText(text); toast(msg); } catch { toast(`Copy this link: ${text}`); }
}
$("#share").onclick = async () => {
  let base = location.origin;
  try { const i = await (await fetch("/info")).json(); if (i.publicUrl) base = i.publicUrl; } catch {}
  const url = `${base}/ui`;
  try {
    if (navigator.share) await navigator.share({title: "Smart Classroom", url});
    else { await navigator.clipboard.writeText(url); toast(base === location.origin ? "Link copied. It works on the same network." : "Public link copied. It works from anywhere."); }
  } catch (e) { if (e.name !== "AbortError") toast(`Share this link: ${url}`); }
};
(async () => {                                   // sign in from a shared manager link (#token=...)
  const m = location.hash.match(/token=([\w-]+)/); if (!m) return;
  history.replaceState(null, "", location.pathname);
  const r = await post("/auth/login", {}, m[1]);
  if (r.ok) { app.token = m[1]; sessionStorage.setItem("token", m[1]); renderChrome(); renderManager(); toast("Signed in from a shared link"); }
  else toast("This shared link has expired or is invalid.", true);
})();
renderChrome(); showTab("overview"); connect();
setInterval(tick, 1000); setInterval(reloadHistory, 30000);

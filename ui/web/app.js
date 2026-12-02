/* Smart Life Planner - web dashboard (vanilla JS, no external libraries).
   All calculations come from the Python backend through /api; this file only renders and collects input. */
"use strict";

const $ = (sel, el = document) => el.querySelector(sel);
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const num = (n) => Number(n || 0);
const pkr = (n) => {
  const v = Math.round(num(n) * 100) / 100;
  const text = Math.abs(v).toLocaleString("en-US", { maximumFractionDigits: 2 });
  return (v < 0 ? "-" : "") + "PKR " + text;
};
const PALETTE = ["#0f766e", "#e8a317", "#3b6fd4", "#c2410c", "#7c3aed", "#0d9488", "#be185d", "#65a30d", "#475569", "#0891b2", "#b45309", "#9333ea"];

const S = { boot: null, view: "dashboard", budgetId: null, trip: null, filter: "", newType: null,
  tripForm: { budget: 150000, travellers: 4, destination: "Murree", departure_city: "Lahore", days: 3, nights: 2,
    travel_category: "Standard", transport_preference: "Auto", accommodation_preference: "Auto", destination_type: "Any" } };

/* ---------------- API + feedback ---------------- */
async function api(path, method = "GET", body) {
  const options = { method, headers: {} };
  if (body !== undefined) { options.headers["Content-Type"] = "application/json"; options.body = JSON.stringify(body); }
  let res;
  try { res = await fetch(path, options); } catch (e) { throw new Error("Cannot reach the application. Is it still running?"); }
  let data = {};
  try { data = await res.json(); } catch (e) { /* non-JSON */ }
  if (!res.ok) throw new Error(data.error || "Request failed (" + res.status + ").");
  return data;
}
function toast(message, kind = "") {
  const el = document.createElement("div");
  el.className = "toast " + kind; el.textContent = message;
  $("#toasts").appendChild(el);
  setTimeout(() => el.remove(), kind === "err" ? 6000 : 3500);
}
const ok = (m) => toast(m, "ok");
const fail = (e) => toast(e.message || String(e), "err");
async function guard(fn) { try { return await fn(); } catch (e) { fail(e); } }

function modal(title, bodyHtml, onSubmit, submitLabel = "Save") {
  const dlg = $("#modal"), form = $("#modal-form");
  form.innerHTML = `<h3>${esc(title)}</h3><div class="fields">${bodyHtml}</div>
    <div class="row mt" style="justify-content:flex-end"><button type="button" class="btn ghost" id="m-cancel">Cancel</button>
    <button type="submit" class="btn">${esc(submitLabel)}</button></div>`;
  $("#m-cancel").onclick = () => dlg.close();
  form.onsubmit = async (ev) => {
    ev.preventDefault();
    const data = Object.fromEntries(new FormData(form).entries());
    try { await onSubmit(data); dlg.close(); } catch (e) { fail(e); }
  };
  dlg.showModal();
}

/* ---------------- small UI builders ---------------- */
const field = (label, name, value = "", extra = {}) => {
  const { type = "text", hint = "", options = null, full = false, attrs = "" } = extra;
  let control;
  if (options) {
    control = `<select name="${name}" ${attrs}>${options.map((o) => {
      const [v, t] = Array.isArray(o) ? o : [o, o];
      return `<option value="${esc(v)}" ${String(v) === String(value) ? "selected" : ""}>${esc(t)}</option>`;
    }).join("")}</select>`;
  } else {
    control = `<input name="${name}" type="${type}" value="${esc(value)}" ${attrs}>`;
  }
  return `<label class="f ${full ? "full" : ""}">${esc(label)}${control}${hint ? `<span class="hint">${esc(hint)}</span>` : ""}</label>`;
};
const kpi = (label, value, sub = "", tone = "") => `<div class="card kpi ${tone}"><div class="label">${esc(label)}</div><div class="value">${value}</div><div class="sub">${esc(sub)}</div></div>`;
const empty = (msg, actionHtml = "") => `<div class="card empty"><p>${msg}</p>${actionHtml}</div>`;
const statusClass = (s) => (s === "Within Budget" ? "within" : s === "Exactly Within Budget" ? "exact" : "over");
const statusPill = (s) => `<span class="pill ${s === "Over Budget" ? "bad" : s === "Within Budget" ? "ok" : "warn"}">${esc(s)}</span>`;
const statusBanner = (b, explanation = "") => `<div class="status-banner ${statusClass(b.status)}">
  <div><div class="small">Feasibility</div><div class="big">${esc(b.status)}</div></div>
  <div class="grow small">${esc(explanation)}</div></div>`;
const table = (heads, rows, numCols = []) => `<div class="table-wrap"><table><thead><tr>${heads.map((h, i) => `<th class="${numCols.includes(i) ? "num" : ""}">${esc(h)}</th>`).join("")}</tr></thead>
  <tbody>${rows.join("")}</tbody></table></div>`;

function donut(items, centerLabel = "") {
  const data = items.filter((i) => i.value > 0);
  const total = data.reduce((a, i) => a + i.value, 0);
  if (!total) return `<div class="empty small">No data to chart yet.</div>`;
  let acc = 0; const R = 70, C = 2 * Math.PI * R;
  const arcs = data.map((d, i) => {
    const len = (d.value / total) * C;
    const el = `<circle r="${R}" cx="90" cy="90" fill="none" stroke="${PALETTE[i % PALETTE.length]}" stroke-width="26" stroke-dasharray="${len} ${C - len}" stroke-dashoffset="${-acc}" transform="rotate(-90 90 90)"><title>${esc(d.label)}: ${pkr(d.value)}</title></circle>`;
    acc += len; return el;
  }).join("");
  const legend = data.map((d, i) => `<span><i style="background:${PALETTE[i % PALETTE.length]}"></i>${esc(d.label)} ${Math.round((d.value / total) * 100)}%</span>`).join("");
  return `<div class="row" style="justify-content:center"><svg viewBox="0 0 180 180" width="180" height="180" role="img" aria-label="Chart">${arcs}
    <text x="90" y="86" text-anchor="middle" font-size="11" fill="#5d6b78">${esc(centerLabel)}</text>
    <text x="90" y="104" text-anchor="middle" font-size="13" font-weight="700" fill="#14212b">${pkr(total)}</text></svg></div><div class="legend">${legend}</div>`;
}
function planActualBars(rows) {
  const max = Math.max(1, ...rows.map((r) => Math.max(num(r.planned), num(r.actual))));
  return rows.map((r) => `<div class="bar-row"><span>${esc(r.category)}</span>
    <div class="bar-track" title="Planned ${pkr(r.planned)} / Actual ${pkr(r.actual)}">
      <div class="bar-fill" style="width:${(num(r.planned) / max) * 100}%;background:#cfe7e4"></div>
      <div class="bar-fill" style="width:${(num(r.actual) / max) * 100}%;background:${num(r.actual) > num(r.planned) ? "var(--danger)" : "var(--primary)"};height:6px;top:3px"></div></div>
    <span class="right">${pkr(r.actual)} / ${pkr(r.planned)}</span></div>`).join("") +
    `<div class="legend"><span><i style="background:#cfe7e4"></i>Planned</span><span><i style="background:var(--primary)"></i>Actual</span><span><i style="background:var(--danger)"></i>Over plan</span></div>`;
}

/* ---------------- navigation ---------------- */
const NAV = [
  ["Home", [["dashboard", "▦", "Dashboard"]]],
  ["Pakistan Trip Planner", [
    ["trip-dash", "⌂", "Trip Dashboard"], ["trip-create", "✚", "Create Trip"], ["trip-dest", "⌖", "Destination Selection"],
    ["trip-cost", "≡", "Budget Breakdown"], ["trip-feas", "✓", "Feasibility Results"], ["trip-alts", "⇄", "Alternative Recommendations"],
    ["trip-itin", "☰", "Day-Wise Itinerary"], ["trip-modify", "✎", "Modify Trip"], ["trip-saved", "★", "Previous Trips"], ["trip-pdf", "↓", "Trip PDF Reports"]]],
  ["Monthly Budget Manager", [
    ["bud-dash", "◔", "Financial Dashboard"], ["bud-type", "❖", "Select Budget Type"], ["bud-create", "✚", "Create Monthly Budget"],
    ["bud-cats", "☷", "Manage Categories"], ["bud-add", "➕", "Add Expenses"], ["bud-hist", "⌚", "Expense History"],
    ["bud-analysis", "∴", "Budget Analysis"], ["bud-savings", "⬖", "Savings Overview"], ["bud-over", "⚠", "Overspending Analysis"], ["bud-pdf", "↓", "Monthly PDF Reports"]]],
  ["General", [["reports", "❐", "View Previous Reports"], ["developer", "ℹ", "Developer Information"]]],
];
const TITLES = {};
function buildNav() {
  $("#nav").innerHTML = NAV.map(([group, items]) => `<div class="nav-group">${esc(group)}</div>` +
    items.map(([id, ico, label]) => { TITLES[id] = label; return `<button class="nav-item" data-view="${id}"><span class="ico">${ico}</span>${esc(label)}</button>`; }).join("")).join("");
  $("#nav").onclick = (ev) => { const b = ev.target.closest(".nav-item"); if (b) go(b.dataset.view); };
}
async function go(id) {
  S.view = id;
  document.querySelectorAll(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.view === id));
  $("#page-title").textContent = TITLES[id] || "Smart Life Planner";
  $("#sidebar").classList.remove("open");
  try { await views[id](); } catch (e) { $("#view").innerHTML = `<div class="banner err">${esc(e.message)}</div>`; }
  window.scrollTo({ top: 0 });
}
async function loadTrip() { S.trip = await api("/api/trip"); $("#draft-pill").classList.toggle("hidden", !S.trip.has_pending_changes); return S.trip; }
async function refreshSummary() { S.boot.summary = await api("/api/summary"); }
const render = (html) => { $("#view").innerHTML = html; };
const on = (sel, evt, fn, root = document) => root.querySelectorAll(sel).forEach((el) => el.addEventListener(evt, fn));
const linkBtn = (view, label, cls = "secondary") => `<button class="btn ${cls}" data-go="${view}">${esc(label)}</button>`;
function bindGo() { on("[data-go]", "click", (e) => go(e.currentTarget.dataset.go), $("#view")); }
const formObj = (form) => Object.fromEntries(new FormData(form).entries());

/* ---------------- trip form helpers ---------------- */
function prefOptions(destName, kind) {
  const d = S.boot.destinations.find((x) => x.name === destName);
  const names = d ? Object.keys(kind === "transport" ? d.transport_options : d.accommodation_options) : [];
  return ["Auto", ...names];
}
function tripFields(v, { destination = true, budget = true } = {}) {
  const b = S.boot;
  return [
    budget ? field("Available budget (PKR)", "budget", v.budget, { type: "number", attrs: 'min="1" step="1" required' }) : "",
    field("Number of travellers", "travellers", v.travellers, { type: "number", attrs: `min="1" max="${b.limits.max_travellers}" step="1" required`, hint: `Max ${b.limits.max_travellers}` }),
    field("Departure city", "departure_city", v.departure_city, { options: b.departure_cities }),
    field("Number of days", "days", v.days, { type: "number", attrs: `min="1" max="${b.limits.max_days}" step="1" required`, hint: `Max ${b.limits.max_days}` }),
    field("Number of nights", "nights", v.nights, { type: "number", attrs: `min="0" max="${b.limits.max_days}" step="1" required`, hint: "0 nights = day trip" }),
    field("Travel category", "travel_category", v.travel_category, { options: b.travel_categories }),
    field("Destination type", "destination_type", v.destination_type, { options: b.destination_types }),
    destination ? field("Destination", "destination", v.destination, { options: b.destinations.map((d) => [d.name, `${d.name} (${d.category})`]) }) : "",
    field("Transportation preference", "transport_preference", v.transport_preference, { options: prefOptions(v.destination, "transport") }),
    field("Accommodation preference", "accommodation_preference", v.accommodation_preference, { options: prefOptions(v.destination, "stay") }),
  ].join("");
}
function bindDestinationPrefs(form) {
  const sel = form.elements.destination; if (!sel) return;
  sel.addEventListener("change", () => {
    for (const [name, kind] of [["transport_preference", "transport"], ["accommodation_preference", "stay"]]) {
      const el = form.elements[name], keep = el.value, opts = prefOptions(sel.value, kind);
      el.innerHTML = opts.map((o) => `<option ${o === keep ? "selected" : ""}>${esc(o)}</option>`).join("");
    }
  });
}

/* ---------------- views ---------------- */
const views = {};

views.dashboard = async () => {
  await Promise.all([refreshSummary(), loadTrip()]);
  const s = S.boot.summary, b = s.budget, t = s.trip_summary;
  render(`
    <div class="grid g4 mb">
      ${kpi("Total monthly budget", b ? pkr(b.total_available) : "-", b ? `${b.budget_type} · ${b.month}` : "No budget yet")}
      ${kpi("Total actual spending", b ? pkr(b.total_actual) : "-", b ? `${b.expense_count} expense(s)` : "")}
      ${kpi("Remaining balance", b ? pkr(b.remaining_balance) : "-", b ? "Available minus spent" : "", b && b.remaining_balance < 0 ? "bad" : "good")}
      ${kpi("Savings", b ? pkr(b.savings) : "-", b ? `${b.savings_percentage}% of available` : "", "good")}
    </div>
    <div class="grid g2 mb">
      <div class="card"><h2>Financial overview</h2>${b ? planActualBars((await api("/api/budgets/" + b.budget_id)).rows) : `<div class="empty small">Create a monthly budget to see your financial overview.</div>`}</div>
      <div class="card"><h2>Trip planning summary</h2>
        ${t ? `<p><strong>${esc(t.destination)}</strong> ${statusPill(t.status)} ${t.confirmed ? '<span class="pill info">Confirmed</span>' : '<span class="pill warn">Draft</span>'}</p>
              <p class="muted small">Total estimate ${pkr(t.total)} against a budget of ${pkr(t.budget)}</p>
              <div class="row">${linkBtn("trip-cost", "Open plan")}${linkBtn("trip-feas", "Feasibility", "ghost")}</div>`
          : `<div class="empty small">No trip planned yet.<br><br>${linkBtn("trip-create", "Plan a trip", "")}</div>`}
        <p class="muted small mt">${s.trip_count} saved trip(s) · ${s.budget_count} budget(s)</p></div>
    </div>
    <div class="grid g2">
      <div class="card"><h2>Recent transactions</h2>${s.recent_transactions.length ? table(["Date", "Category", "Description", "Amount"],
        s.recent_transactions.map((e) => `<tr><td>${esc(e.date)}</td><td>${esc(e.category)}</td><td>${esc(e.description)}</td><td class="num">${pkr(e.amount)}</td></tr>`), [3]) : '<div class="empty small">No transactions recorded.</div>'}</div>
      <div class="card"><h2>Saved trips</h2>${s.saved_trips.length ? table(["Destination", "Trip", "Total", "Status"],
        s.saved_trips.map((p) => `<tr><td>${esc(p.destination)}</td><td>${p.days}D/${p.nights}N, ${p.travellers} pax</td><td class="num">${pkr(p.total)}</td><td>${statusPill(p.status)}</td></tr>`), [2]) : '<div class="empty small">No confirmed trips saved yet.</div>'}</div>
    </div>
    <div class="card mt"><h2>Recent activity</h2>${s.recent_activity.length ? `<ul class="small" style="margin:0;padding-left:18px">${s.recent_activity.map((a) => `<li><strong>${esc(a.area)}</strong> – ${esc(a.action)} <span class="muted">${esc(a.details)} (${esc(a.timestamp.slice(11, 16))})</span></li>`).join("")}</ul>` : '<div class="empty small">No activity yet.</div>'}</div>`);
  bindGo();
};

/* ===== TRIP ===== */
views["trip-dash"] = async () => {
  const st = await loadTrip(); const p = st.plan;
  render(`
    ${st.has_pending_changes ? `<div class="banner warn">You have unconfirmed trip changes. They will not replace your confirmed plan until you confirm them. ${linkBtn("trip-modify", "Review changes", "")}</div>` : ""}
    <div class="grid g2 mb">
      <div class="card"><h2>Current plan</h2>${p ? `<p><strong style="font-size:20px">${esc(p.request.destination)}</strong> ${statusPill(p.status)}</p>
        <p class="muted">${p.request.travellers} traveller(s) from ${esc(p.request.departure_city)} · ${p.request.days} days / ${p.request.nights} nights · ${esc(p.request.travel_category)}</p>
        <p>Estimated total <strong>${pkr(p.breakdown.total)}</strong> of ${pkr(p.breakdown.budget)} budget</p>
        <div class="row">${linkBtn("trip-cost", "Breakdown", "")}${linkBtn("trip-itin", "Itinerary")}${linkBtn("trip-modify", "Modify", "ghost")}</div>`
        : `<div class="empty small">No trip planned yet.<br><br>${linkBtn("trip-create", "Create a trip", "")}</div>`}</div>
      <div class="card"><h2>Quick actions</h2><div class="row">${linkBtn("trip-create", "New trip", "")}${linkBtn("trip-dest", "Compare destinations")}${linkBtn("trip-saved", "Previous trips", "ghost")}${linkBtn("trip-pdf", "PDF reports", "ghost")}</div>
        <p class="muted small mt">${esc(S.boot.disclaimer)}</p></div>
    </div>
    <h2>Destinations</h2>
    <div class="grid g3">${S.boot.destinations.map((d) => `<div class="card dest-card" data-dest="${esc(d.name)}"><span class="tag">${esc(d.category)}</span>
      <h3 style="margin-top:8px">${esc(d.name)}</h3><div class="muted small">${esc(d.region)}</div>
      <div class="small mt">Transport from ${pkr(Math.min(...Object.values(d.transport_options)))} pp · Room from ${pkr(Math.min(...Object.values(d.accommodation_options)))}/night<br>Room fits ${d.room_capacity} · Food from ${pkr(d.food_cost_per_person_day.Budget)}/day</div></div>`).join("")}</div>`);
  bindGo();
  on(".dest-card", "click", (e) => { S.tripForm.destination = e.currentTarget.dataset.dest; S.tripForm.transport_preference = S.tripForm.accommodation_preference = "Auto"; go("trip-create"); }, $("#view"));
};

views["trip-create"] = async () => {
  await loadTrip();
  render(`<div class="card"><h2>Plan a new trip</h2>
    <p class="muted small">Costs are estimates, not guaranteed market prices. A new plan stays a <em>draft</em> until you confirm it.</p>
    <form class="fields" id="trip-form">${tripFields(S.tripForm)}
      <div class="full row"><button class="btn" type="submit">Calculate trip plan</button>
      <button class="btn secondary" type="button" id="cmp">Compare all destinations</button></div></form></div>`);
  const form = $("#trip-form"); bindDestinationPrefs(form);
  form.addEventListener("input", () => Object.assign(S.tripForm, formObj(form)));
  form.onsubmit = (ev) => { ev.preventDefault(); Object.assign(S.tripForm, formObj(form));
    guard(async () => { await api("/api/trip/plan", "POST", S.tripForm); await loadTrip(); ok("Draft trip calculated."); go("trip-cost"); }); };
  $("#cmp").onclick = () => { Object.assign(S.tripForm, formObj(form)); go("trip-dest"); };
};

views["trip-dest"] = async () => {
  const res = await api("/api/trip/compare", "POST", S.tripForm);
  const rows = res.options.map((o) => `<tr class="${o.name === S.tripForm.destination ? "hl" : ""}"><td><strong>${esc(o.name)}</strong><div class="muted small">${esc(o.region)}</div></td>
    <td>${esc(o.category)} ${o.matches_type ? '<span class="pill info">Matches type</span>' : ""}</td><td class="num">${pkr(o.total)}</td><td class="num">${pkr(o.cost_per_person)}</td>
    <td class="num ${o.affordable ? "down" : "up"}">${o.affordable ? pkr(o.remaining) : "-" + pkr(o.shortage)}</td><td>${statusPill(o.status)}</td>
    <td><button class="btn sm" data-pick="${esc(o.name)}">Select &amp; calculate</button></td></tr>`);
  const afford = res.options.filter((o) => o.affordable).length;
  render(`<div class="card"><h2>Destination selection</h2>
    <p class="muted small">Every destination is priced with your current inputs (${esc(S.tripForm.travellers)} traveller(s), ${esc(S.tripForm.days)} days / ${esc(S.tripForm.nights)} nights, ${esc(S.tripForm.travel_category)}, budget ${pkr(S.tripForm.budget)}).
    Only a destination whose <strong>complete</strong> cost fits the budget is marked affordable — ${afford} of ${res.options.length} fit.</p>
    ${table(["Destination", "Type", "Total", "Per person", "Left / shortage", "Status", ""], rows, [2, 3, 4])}
    <div class="row mt">${linkBtn("trip-create", "Edit trip details", "ghost")}</div></div>`);
  bindGo();
  on("[data-pick]", "click", (e) => { S.tripForm.destination = e.currentTarget.dataset.pick; S.tripForm.transport_preference = S.tripForm.accommodation_preference = "Auto";
    guard(async () => { await api("/api/trip/plan", "POST", S.tripForm); await loadTrip(); ok("Draft trip calculated."); go("trip-cost"); }); }, $("#view"));
};

function costTableRows(b) {
  const r = (l, v, cls = "") => `<tr class="${cls}"><td>${l}</td><td class="num">${pkr(v)}</td></tr>`;
  return [r("Transportation", b.transportation), r(`Accommodation <span class="muted small">(${b.rooms} room(s) × ${b.nights} night(s))</span>`, b.accommodation),
    r("Food", b.food), r("Activities", b.activities), r("Miscellaneous", b.miscellaneous), r("Subtotal", b.subtotal, "total"),
    r(`Emergency allowance (${b.emergency_percent}%)`, b.emergency_allowance), r("Total estimated cost", b.total, "total"),
    r("Cost per person", b.cost_per_person), r("Available budget", b.budget),
    r(b.shortage > 0 ? "Shortage" : "Remaining balance", b.shortage > 0 ? b.shortage : b.remaining, "total")];
}
const noPlan = () => empty("No trip plan yet. Create one first.", linkBtn("trip-create", "Create a trip", ""));

views["trip-cost"] = async () => {
  const p = (await loadTrip()).plan; if (!p) return render(noPlan());
  const b = p.breakdown, r = p.request;
  render(`${p.is_draft ? `<div class="banner warn">This is a <strong>draft</strong>. It is not saved until you confirm it.</div>` : ""}
    ${statusBanner({ status: p.status }, p.explanation)}
    <div class="grid g2">
      <div class="card"><h2>${esc(b.destination)} · cost breakdown</h2>
        <p class="muted small">${r.travellers} traveller(s) from ${esc(r.departure_city)} · ${b.days} days / ${b.nights} nights · ${esc(r.travel_category)} · ${esc(b.transport_mode)} · ${esc(b.accommodation_type)}</p>
        ${table(["Cost item", "Amount"], costTableRows(b), [1])}
        ${b.notes.map((n) => `<p class="small muted">• ${esc(n)}</p>`).join("")}
        <p class="small muted">${esc(S.boot.disclaimer)}</p></div>
      <div class="card"><h2>Where the money goes</h2>${donut([
        { label: "Transportation", value: b.transportation }, { label: "Accommodation", value: b.accommodation }, { label: "Food", value: b.food },
        { label: "Activities", value: b.activities }, { label: "Miscellaneous", value: b.miscellaneous }, { label: "Emergency", value: b.emergency_allowance }], "Total")}
        <div class="row mt">${p.is_draft ? `<button class="btn" id="confirm">Confirm &amp; save plan</button><button class="btn danger" id="discard">Discard draft</button>` : `<button class="btn" id="pdf">Generate PDF report</button>`}
        ${linkBtn("trip-feas", "Feasibility")}${linkBtn("trip-modify", "Modify", "ghost")}</div></div>
    </div>`);
  bindGo();
  if ($("#confirm")) $("#confirm").onclick = () => guard(async () => { await api("/api/trip/confirm", "POST", {}); ok("Plan confirmed and saved."); await loadTrip(); go("trip-cost"); });
  if ($("#discard")) $("#discard").onclick = () => guard(async () => { await api("/api/trip/cancel", "POST", {}); await loadTrip(); toast("Draft discarded."); go("trip-dash"); });
  if ($("#pdf")) $("#pdf").onclick = () => makeTripPdf(p.plan_id);
};

async function makeTripPdf(planId) {
  return guard(async () => { const res = await api("/api/trip/pdf", "POST", { plan_id: planId }); ok("PDF created: " + res.report.filename); window.open("/reports/" + encodeURIComponent(res.report.filename), "_blank"); if (S.view === "trip-pdf") go("trip-pdf"); });
}

async function applyChanges(changes, message) {
  const res = await api("/api/trip/modify", "POST", changes); await loadTrip(); ok(message || "Changes drafted. Review them before confirming."); go("trip-modify"); return res;
}

views["trip-feas"] = async () => {
  const st = await loadTrip(); if (!st.plan) return render(noPlan());
  const { report, plan } = await api("/api/trip/recommend");
  const b = plan.breakdown, f = report.flags;
  let html = `${statusBanner({ status: plan.status }, report.explanation)}`;
  if (!f.over_budget) {
    html += `<div class="card"><h2>This plan fits your budget</h2><p>No alternatives are needed. You keep <strong>${pkr(b.remaining)}</strong> spare${b.remaining === 0 ? " (exactly zero, so any price rise would put the trip over budget)" : ""}.</p>
      <p class="small muted">Estimate ${pkr(b.total)} vs budget ${pkr(b.budget)}.</p></div>`;
  } else {
    const ib = report.increase_budget, mt = report.max_travellers, rd = report.reduce_duration;
    html += `<div class="grid g3">
      <div class="card"><h3>1 · Increase budget</h3><p>Minimum required: <strong>${pkr(ib.minimum_required_budget)}</strong></p><p>Additional needed: <strong class="up">${pkr(ib.additional_required)}</strong></p>
        <button class="btn sm" id="a-budget">Apply this budget</button></div>
      <div class="card"><h3>2 · Reduce travellers</h3>${mt ? `<p>Up to <strong>${mt.travellers} traveller(s)</strong> can go.</p><p class="small">Total ${pkr(mt.total)} · left ${pkr(mt.remaining)}</p><button class="btn sm" id="a-trav">Apply</button>` : `<p class="muted">${f.cannot_afford_one_traveller ? "Even one traveller exceeds the budget." : "Not applicable."}</p>`}</div>
      <div class="card"><h3>3 · Reduce duration</h3>${rd ? `<p><strong>${rd.days} days / ${rd.nights} nights</strong> fits.</p><p class="small">Total ${pkr(rd.total)} · left ${pkr(rd.remaining)}</p><button class="btn sm" id="a-dur">Apply</button>` : `<p class="muted">${f.minimum_duration_unaffordable ? "Even a 1-day trip with no night stay is unaffordable." : "Not applicable."}</p>`}</div></div>
      <div class="card mt"><h3>Why is it unaffordable?</h3><ul class="small">
        <li>Shortage: <strong>${pkr(b.shortage)}</strong> (total ${pkr(b.total)} vs budget ${pkr(b.budget)}).</li>
        ${f.emergency_allowance_tips_over ? `<li>The ${b.emergency_percent}% emergency allowance (${pkr(b.emergency_allowance)}) is what pushes an otherwise affordable trip over budget.</li>` : ""}
        ${f.no_destination_affordable ? "<li>No destination in the database is affordable with these inputs.</li>" : ""}
        ${f.no_alternatives ? "<li>No combination of changes fits — the budget needs to increase.</li>" : ""}</ul>
        <div class="row">${linkBtn("trip-alts", "See all ranked alternatives", "")}</div></div>`;
  }
  render(html); bindGo();
  if ($("#a-budget")) $("#a-budget").onclick = () => guard(() => applyChanges({ budget: report.increase_budget.minimum_required_budget }));
  if ($("#a-trav")) $("#a-trav").onclick = () => guard(() => applyChanges({ travellers: report.max_travellers.travellers }));
  if ($("#a-dur")) $("#a-dur").onclick = () => guard(() => applyChanges({ days: report.reduce_duration.days, nights: report.reduce_duration.nights }));
};

views["trip-alts"] = async () => {
  const st = await loadTrip(); if (!st.plan) return render(noPlan());
  const { report, plan } = await api("/api/trip/recommend");
  if (!report.flags.over_budget) return render(`${statusBanner({ status: plan.status }, "This plan already fits your budget, so no alternatives are required.")}`);
  const altRows = (list) => list.map((a, i) => `<tr><td>${a.rank || i + 1}</td><td><strong>${esc(a.kind)}</strong><div class="small muted">${esc(a.description)}</div></td>
    <td class="num">${pkr(a.total)}</td><td class="num down">${pkr(a.remaining)}</td><td class="num">${pkr(a.saving)}</td><td class="num score">${a.score ? a.score.toFixed(2) : "-"}</td>
    <td><button class="btn sm" data-apply='${esc(JSON.stringify(a.changes))}'>Apply</button></td></tr>`);
  render(`<div class="card"><h2>Ranked affordable alternatives</h2>
    <p class="small muted">Original: ${pkr(plan.breakdown.total)} vs budget ${pkr(plan.breakdown.budget)} (short by ${pkr(plan.breakdown.shortage)}). Every option below was fully recalculated and fits the budget. Ranking weights: travellers kept 25%, days kept 20%, destination 20%, preferences kept 15%, affordability 10%, money left 10%.</p>
    ${report.ranked.length ? table(["#", "Alternative", "Total", "Left over", "Saves", "Score", ""], altRows(report.ranked.slice(0, 12)), [2, 3, 4, 5]) : `<div class="empty">No affordable alternative exists. Increase the budget to ${pkr(report.increase_budget.minimum_required_budget)}.</div>`}</div>
    <div class="grid g2 mt"><div class="card"><h3>Destinations that fit (same group and duration)</h3>${report.destination_options.length ? table(["Destination", "Total", "Left"], report.destination_options.map((a) => `<tr><td>${esc(a.destination)}</td><td class="num">${pkr(a.total)}</td><td class="num">${pkr(a.remaining)}</td></tr>`), [1, 2]) : '<div class="empty small">No destination fits with these constraints.</div>'}</div>
    <div class="card"><h3>Preference changes that fit</h3>${report.preference_options.length ? table(["Option", "Total"], report.preference_options.slice(0, 8).map((a) => `<tr><td class="small">${esc(a.description)}</td><td class="num">${pkr(a.total)}</td></tr>`), [1]) : '<div class="empty small">No cheaper preference combination fits.</div>'}</div></div>`);
  on("[data-apply]", "click", (e) => guard(() => applyChanges(JSON.parse(e.currentTarget.dataset.apply))), $("#view"));
};

views["trip-itin"] = async () => {
  const p = (await loadTrip()).plan; if (!p) return render(noPlan());
  render(`<div class="card"><h2>${esc(p.request.destination)} · ${p.request.days} day(s), ${p.request.nights} night(s)</h2>
    <p class="muted small">${p.is_draft ? "Draft itinerary" : "Confirmed itinerary"} — exactly ${p.itinerary.length} day(s), matching your duration.</p>
    <div class="timeline">${p.itinerary.map((d) => `<div class="tl-day"><h3>Day ${d.day}: ${esc(d.title)}</h3><ul>${d.activities.map((a) => `<li>${esc(a)}</li>`).join("")}</ul><div class="stay">☾ ${esc(d.accommodation)}</div></div>`).join("")}</div></div>`);
};

views["trip-modify"] = async () => {
  const st = await loadTrip(); const p = st.plan; if (!p) return render(noPlan());
  let reviewHtml = "";
  if (st.has_pending_changes) {
    const { review } = await api("/api/trip/review");
    const noChange = !review.is_new_plan && review.changes.length === 0;
    const diff = review.difference;
    reviewHtml = `<div class="card mb" style="border-color:var(--accent)"><h2>Review changes ${noChange ? "" : '<span class="pill warn">Not saved yet</span>'}</h2>
      ${review.is_new_plan ? '<p class="small muted">This is a new plan that has not been confirmed.</p>' : noChange ? '<p class="muted">Nothing differs from your confirmed plan.</p>' : table(["Field", "Current", "Proposed"], review.changes.map((c) => `<tr><td>${esc(c.field.replace(/_/g, " "))}</td><td class="diff-old">${esc(c.old)}</td><td class="diff-new">${esc(c.new)}</td></tr>`))}
      <h3 class="mt">Recalculated costs</h3>
      ${table(["Item", "Before", "After", "Change"], review.cost_lines.map((c) => `<tr class="${c.label === "Total" ? "total" : ""}"><td>${esc(c.label)}</td><td class="num">${c.old === null ? "-" : pkr(c.old)}</td><td class="num">${pkr(c.new)}</td><td class="num ${c.old !== null && c.new > c.old ? "up" : "down"}">${c.old === null || c.new === c.old ? "-" : (c.new > c.old ? "+" : "") + pkr(c.new - c.old)}</td></tr>`), [1, 2, 3])}
      <p class="mt">Status: ${review.old_status ? statusPill(review.old_status) + " → " : ""}${statusPill(review.new_status)} · Remaining ${pkr(review.new_remaining)}</p>
      <div class="row"><button class="btn" id="m-confirm" ${noChange ? "disabled" : ""}>Confirm changes</button><button class="btn danger" id="m-cancel-changes">Cancel changes</button></div></div>`;
  }
  const r = p.request;
  render(`${reviewHtml}<div class="card"><h2>Modify trip</h2><p class="muted small">Change any value (or several together). Everything affected is recalculated, and nothing replaces your confirmed plan until you confirm.</p>
    <form class="fields" id="mod-form">${tripFields({ ...r, budget: r.budget })}<div class="full row"><button class="btn" type="submit">Review changes</button></div></form></div>`);
  const form = $("#mod-form"); bindDestinationPrefs(form);
  form.onsubmit = (ev) => { ev.preventDefault(); guard(async () => { await api("/api/trip/modify", "POST", formObj(form)); await loadTrip(); go("trip-modify"); }); };
  if ($("#m-confirm")) $("#m-confirm").onclick = () => guard(async () => { await api("/api/trip/confirm", "POST", {}); ok("Changes confirmed and saved."); await loadTrip(); go("trip-cost"); });
  if ($("#m-cancel-changes")) $("#m-cancel-changes").onclick = () => guard(async () => { await api("/api/trip/cancel", "POST", {}); await loadTrip(); toast("Changes cancelled. Your previous plan is unchanged."); go("trip-modify"); });
};

views["trip-saved"] = async () => {
  const { trips } = await api("/api/trips");
  render(`<div class="card"><h2>Previous trips</h2>${trips.length ? table(["Trip ID", "Destination", "Group", "Duration", "Total", "Status", "Confirmed", ""], trips.map((t) => `<tr>
    <td class="small">${esc(t.plan_id)}</td><td><strong>${esc(t.request.destination)}</strong></td><td>${t.request.travellers} pax</td><td>${t.request.days}D/${t.request.nights}N</td><td class="num">${pkr(t.breakdown.total)}</td>
    <td>${statusPill(t.status)}</td><td class="small">${esc((t.confirmed_at || "").slice(0, 10))}</td>
    <td class="row"><button class="btn sm" data-open="${esc(t.plan_id)}">Open</button><button class="btn sm secondary" data-pdf="${esc(t.plan_id)}">PDF</button><button class="btn sm danger" data-del="${esc(t.plan_id)}">Delete</button></td></tr>`), [4]) : empty("No confirmed trips yet.", linkBtn("trip-create", "Plan a trip", ""))}</div>`);
  bindGo();
  on("[data-open]", "click", (e) => guard(async () => { await api(`/api/trips/${encodeURIComponent(e.currentTarget.dataset.open)}/select`, "POST", {}); await loadTrip(); go("trip-cost"); }), $("#view"));
  on("[data-pdf]", "click", (e) => makeTripPdf(e.currentTarget.dataset.pdf), $("#view"));
  on("[data-del]", "click", (e) => { if (confirm("Delete this saved trip?")) guard(async () => { await api(`/api/trips/${encodeURIComponent(e.currentTarget.dataset.del)}`, "DELETE"); toast("Trip deleted."); await loadTrip(); go("trip-saved"); }); }, $("#view"));
};

const reportTable = (reports) => reports.length ? table(["Report ID", "Type", "Subject", "Created", ""], reports.map((r) => `<tr><td class="small">${esc(r.report_id)}</td><td>${esc(r.title)}</td><td>${esc(r.subject)}</td><td class="small">${esc((r.created_at || "").replace("T", " ").slice(0, 16))}</td>
  <td>${r.exists ? `<a class="btn sm" href="/reports/${encodeURIComponent(r.filename)}" target="_blank">Open PDF</a>` : '<span class="pill bad">File missing</span>'}</td></tr>`)) : '<div class="empty small">No reports generated yet.</div>';

views["trip-pdf"] = async () => {
  const st = await loadTrip(); const { reports } = await api("/api/reports");
  const confirmed = st.confirmed_plan;
  render(`<div class="card mb"><h2>Generate trip PDF</h2>${confirmed ? `<p>Confirmed plan: <strong>${esc(confirmed.request.destination)}</strong> (${esc(confirmed.plan_id)}), total ${pkr(confirmed.breakdown.total)}.</p><button class="btn" id="gen">Generate PDF</button>`
    : `<div class="banner warn">PDFs are only produced for a <strong>confirmed</strong> plan. ${st.has_pending_changes ? "Confirm your draft first." : "Create and confirm a trip first."}</div>${linkBtn("trip-create", "Create a trip", "")}`}</div>
    <div class="card"><h2>Trip reports</h2>${reportTable(reports.filter((r) => r.kind === "trip"))}</div>`);
  bindGo(); if ($("#gen")) $("#gen").onclick = () => makeTripPdf(confirmed.plan_id);
};

/* ===== BUDGET ===== */
async function currentBudget() {
  const { budgets } = await api("/api/budgets");
  if (!budgets.length) { S.budgetId = null; return null; }
  if (!budgets.some((b) => b.budget_id === S.budgetId)) S.budgetId = budgets[0].budget_id;
  return { list: budgets, data: await api("/api/budgets/" + encodeURIComponent(S.budgetId)) };
}
const noBudget = () => empty("No monthly budget yet. Create one to get started.", linkBtn("bud-type", "Create a budget", ""));
const budgetPicker = (list) => `<div class="row mb"><label class="f" style="min-width:260px">Budget<select id="pick-budget">${list.map((b) => `<option value="${esc(b.budget_id)}" ${b.budget_id === S.budgetId ? "selected" : ""}>${esc(b.month)} · ${esc(b.budget_type)}</option>`).join("")}</select></label></div>`;
function bindPicker() { const el = $("#pick-budget"); if (el) el.onchange = () => { S.budgetId = el.value; go(S.view); }; }
async function withBudget(fn) {
  const cb = await currentBudget(); if (!cb) return render(noBudget()), bindGo();
  const { list, data } = cb; render(budgetPicker(list) + `<div id="bud-body"></div>`); bindPicker();
  const body = $("#bud-body"); body.innerHTML = fn(data); return { data, body };
}
const rowStatus = (s) => `<span class="pill ${s === "Over budget" ? "bad" : s === "Under budget" ? "ok" : s === "On budget" ? "info" : "warn"}">${esc(s)}</span>`;

views["bud-dash"] = async () => {
  const ctx = await withBudget((d) => { const s = d.summary; return `
    <div class="grid g4 mb">${kpi("Total available", pkr(s.total_available), `${s.budget_type} · ${s.month}`)}${kpi("Planned", pkr(s.total_planned), `Unallocated ${pkr(s.unallocated)}`)}
      ${kpi("Actual spending", pkr(s.total_actual), `${s.expense_count} expense(s)`)}${kpi("Remaining balance", pkr(s.remaining_balance), s.overall_overspent ? "Overspent!" : "Left to spend", s.remaining_balance < 0 ? "bad" : "good")}</div>
    <div class="grid g2"><div class="card"><h2>Spending by category</h2>${donut(d.rows.map((r) => ({ label: r.category, value: num(r.actual) })), "Spent")}</div>
      <div class="card"><h2>Planned vs actual</h2>${planActualBars(d.rows)}</div></div>
    <div class="row mt">${linkBtn("bud-add", "Add expense", "")}${linkBtn("bud-analysis", "Analysis")}${linkBtn("bud-pdf", "PDF report", "ghost")}</div>`; });
  if (ctx) bindGo();
};

views["bud-type"] = async () => {
  const types = S.boot.budget_types; S.newType = S.newType || types[0];
  render(`<div class="card"><h2>Select budget type</h2><div class="type-cards">${types.map((t) => `<button type="button" class="type-card ${t === S.newType ? "sel" : ""}" data-type="${esc(t)}">
    <strong>${esc(t)}</strong><div class="small muted mt">${esc(S.boot.default_categories[t].join(", "))}</div></button>`).join("")}</div>
    <div class="row mt"><button class="btn" data-go="bud-create">Continue</button></div></div>`);
  bindGo(); on(".type-card", "click", (e) => { S.newType = e.currentTarget.dataset.type; go("bud-type"); }, $("#view"));
};

views["bud-create"] = async () => {
  S.newType = S.newType || S.boot.budget_types[0];
  const cats = S.boot.default_categories[S.newType], month = S.boot.summary.date.slice(0, 7);
  render(`<div class="card"><h2>Create monthly budget <span class="pill info">${esc(S.newType)}</span></h2>
    <form class="fields" id="bud-form">${field("Budget month", "month", month, { type: "month", attrs: "required", hint: "Format YYYY-MM" })}
      ${field("Total monthly available amount (PKR)", "total_available", "", { type: "number", attrs: 'min="1" step="1" required' })}
      <div class="full"><strong>Planned amount per category</strong> <span class="muted small">(optional, can be edited later; categories can be added or removed afterwards)</span></div>
      ${cats.map((c, i) => field(c, "plan_" + i, "", { type: "number", attrs: 'min="0" step="1" placeholder="0"' })).join("")}
      <div class="full row"><button class="btn" type="submit">Create budget</button>${linkBtn("bud-type", "Change type", "ghost")}</div></form></div>`);
  bindGo();
  $("#bud-form").onsubmit = (ev) => { ev.preventDefault(); const f = formObj(ev.target); const planned = {};
    cats.forEach((c, i) => { if (String(f["plan_" + i]).trim() !== "") planned[c] = f["plan_" + i]; });
    guard(async () => { const d = await api("/api/budgets", "POST", { month: f.month, budget_type: S.newType, total_available: f.total_available, planned }); S.budgetId = d.summary.budget_id;
      ok("Budget created."); if (d.summary.over_allocated) toast("Warning: planned amounts exceed the available budget.", "err"); go("bud-dash"); }); };
};

views["bud-cats"] = async () => {
  const ctx = await withBudget((d) => `<div class="card mb"><h2>Categories &amp; planned amounts</h2>${table(["Category", "Planned", "Actual", ""], d.rows.map((r) => `<tr><td><strong>${esc(r.category)}</strong></td><td class="num">${pkr(r.planned)}</td><td class="num">${pkr(r.actual)}</td>
      <td class="row"><button class="btn sm" data-plan="${esc(r.category)}" data-val="${r.planned}">Set planned</button><button class="btn sm secondary" data-ren="${esc(r.category)}">Rename</button><button class="btn sm danger" data-rem="${esc(r.category)}">Remove</button></td></tr>`).concat(
      [`<tr class="total"><td>Total planned</td><td class="num">${pkr(d.summary.total_planned)}</td><td class="num">${pkr(d.summary.total_actual)}</td><td class="small ${d.summary.over_allocated ? "up" : ""}">${d.summary.over_allocated ? "Planned exceeds available by " + pkr(-d.summary.unallocated) : "Unallocated " + pkr(d.summary.unallocated)}</td></tr>`]), [1, 2])}</div>
    <div class="grid g2"><div class="card"><h3>Add custom category</h3><form class="fields" id="cat-form">${field("Category name", "name", "", { attrs: "required maxlength=30" })}${field("Planned amount (PKR)", "planned", "0", { type: "number", attrs: 'min="0" step="1"' })}<div class="full"><button class="btn" type="submit">Add category</button></div></form></div>
      <div class="card"><h3>Total available amount</h3><form class="fields" id="tot-form">${field("Total monthly available (PKR)", "total_available", d.summary.total_available, { type: "number", attrs: 'min="1" step="1" required' })}<div class="full"><button class="btn" type="submit">Update total</button></div></form></div></div>`);
  if (!ctx) return; const { data } = ctx, id = encodeURIComponent(S.budgetId), cats = data.categories;
  const again = (m) => { ok(m); go("bud-cats"); };
  $("#cat-form").onsubmit = (ev) => { ev.preventDefault(); guard(async () => { await api(`/api/budgets/${id}/categories`, "POST", formObj(ev.target)); again("Category added."); }); };
  $("#tot-form").onsubmit = (ev) => { ev.preventDefault(); guard(async () => { await api(`/api/budgets/${id}/total`, "POST", formObj(ev.target)); again("Total updated."); }); };
  on("[data-plan]", "click", (e) => { const c = e.currentTarget.dataset.plan; modal(`Planned amount for ${c}`, field("Planned amount (PKR)", "planned", e.currentTarget.dataset.val, { type: "number", attrs: 'min="0" step="1" required', full: true }),
    async (f) => { await api(`/api/budgets/${id}/categories/${encodeURIComponent(c)}`, "PUT", { planned: f.planned }); again("Planned amount updated."); }); }, $("#view"));
  on("[data-ren]", "click", (e) => { const c = e.currentTarget.dataset.ren; modal(`Rename ${c}`, field("New name", "new_name", c, { attrs: "required maxlength=30", full: true }),
    async (f) => { await api(`/api/budgets/${id}/categories/${encodeURIComponent(c)}`, "PUT", { new_name: f.new_name }); again("Category renamed."); }); }, $("#view"));
  on("[data-rem]", "click", (e) => { const c = e.currentTarget.dataset.rem; const used = data.expenses.filter((x) => x.category === c).length;
    if (!used) { if (confirm(`Remove category "${c}"?`)) guard(async () => { await api(`/api/budgets/${id}/categories/${encodeURIComponent(c)}`, "DELETE"); again("Category removed."); }); return; }
    modal(`Remove ${c}`, `<p class="full small">This category has ${used} expense(s). Choose where to move them.</p>` + field("Move expenses to", "reassign_to", "", { options: cats.filter((x) => x !== c), full: true }),
      async (f) => { await api(`/api/budgets/${id}/categories/${encodeURIComponent(c)}?reassign_to=${encodeURIComponent(f.reassign_to)}`, "DELETE"); again("Category removed; expenses moved."); }, "Remove"); }, $("#view"));
};

views["bud-add"] = async () => {
  const ctx = await withBudget((d) => { const month = d.summary.month, today = S.boot.summary.date;
    return `<div class="card"><h2>Add expense</h2><form class="fields" id="exp-form">${field("Category", "category", d.categories[0], { options: d.categories })}
      ${field("Amount (PKR)", "amount", "", { type: "number", attrs: 'min="1" step="0.01" required' })}${field("Date", "date", today.startsWith(month) ? today : month + "-01", { type: "date", attrs: "required" })}
      ${field("Description", "description", "", { attrs: 'maxlength="120"', full: true })}${field("Expense ID (optional)", "expense_id", "", { hint: "Leave blank to auto-generate, e.g. EXP-0001" })}
      <div class="full"><button class="btn" type="submit">Add expense</button></div></form></div>`; });
  if (!ctx) return;
  $("#exp-form").onsubmit = (ev) => { ev.preventDefault(); const f = formObj(ev.target); guard(async () => {
    const d = await api(`/api/budgets/${encodeURIComponent(S.budgetId)}/expenses`, "POST", f); ok("Expense added.");
    const row = d.rows.find((r) => r.category === f.category); if (row && num(row.actual) > num(row.planned)) toast(`${f.category} is now over its planned amount by ${pkr(row.actual - row.planned)}.`, "err");
    if (d.summary.overall_overspent) toast("Total spending now exceeds the monthly available amount!", "err"); go("bud-add"); }); };
};

views["bud-hist"] = async () => {
  const ctx = await withBudget((d) => { const list = d.expenses.filter((e) => !S.filter || e.category === S.filter);
    const sum = list.reduce((a, e) => a + num(e.amount), 0);
    return `<div class="card"><div class="row between mb"><h2 style="margin:0">Expense history</h2><label class="f"><select id="flt"><option value="">All categories</option>${d.categories.map((c) => `<option ${c === S.filter ? "selected" : ""}>${esc(c)}</option>`).join("")}</select></label></div>
      ${list.length ? table(["ID", "Date", "Category", "Description", "Amount", ""], list.map((e) => `<tr><td class="small">${esc(e.expense_id)}</td><td>${esc(e.date)}</td><td>${esc(e.category)}</td><td>${esc(e.description)}</td><td class="num">${pkr(e.amount)}</td>
        <td class="row"><button class="btn sm secondary" data-edit="${esc(e.expense_id)}">Edit</button><button class="btn sm danger" data-del="${esc(e.expense_id)}">Delete</button></td></tr>`).concat([`<tr class="total"><td colspan="4">Total (${list.length})</td><td class="num">${pkr(sum)}</td><td></td></tr>`]), [4])
        : empty("No expenses recorded" + (S.filter ? " for this category." : " yet."), linkBtn("bud-add", "Add an expense", ""))}</div>`; });
  if (!ctx) return; const { data } = ctx, id = encodeURIComponent(S.budgetId); bindGo();
  const flt = $("#flt"); if (flt) flt.onchange = () => { S.filter = flt.value; go("bud-hist"); };
  on("[data-del]", "click", (e) => { if (confirm("Delete this expense?")) guard(async () => { await api(`/api/budgets/${id}/expenses/${encodeURIComponent(e.currentTarget.dataset.del)}`, "DELETE"); toast("Expense deleted."); go("bud-hist"); }); }, $("#view"));
  on("[data-edit]", "click", (e) => { const x = data.expenses.find((v) => v.expense_id === e.currentTarget.dataset.edit);
    modal(`Edit ${x.expense_id}`, field("Category", "category", x.category, { options: data.categories }) + field("Amount (PKR)", "amount", x.amount, { type: "number", attrs: 'min="1" step="0.01" required' }) +
      field("Date", "date", x.date, { type: "date", attrs: "required" }) + field("Description", "description", x.description, { full: true }),
      async (f) => { await api(`/api/budgets/${id}/expenses/${encodeURIComponent(x.expense_id)}`, "PUT", f); ok("Expense updated."); go("bud-hist"); }); }, $("#view"));
};

views["bud-analysis"] = async () => {
  const ctx = await withBudget((d) => { const s = d.summary; return `
    <div class="grid g4 mb">${kpi("Total planned", pkr(s.total_planned))}${kpi("Total actual", pkr(s.total_actual))}${kpi("Remaining balance", pkr(s.remaining_balance), "", s.remaining_balance < 0 ? "bad" : "good")}${kpi("Unallocated", pkr(s.unallocated), s.over_allocated ? "Plan exceeds budget" : "Not assigned to a category", s.over_allocated ? "bad" : "")}</div>
    <div class="card"><h2>Category-wise analysis</h2>${table(["Category", "Planned", "Actual", "Difference", "Status"], d.rows.map((r) => `<tr><td>${esc(r.category)}</td><td class="num">${pkr(r.planned)}</td><td class="num">${pkr(r.actual)}</td><td class="num ${r.difference < 0 ? "up" : "down"}">${pkr(r.difference)}</td><td>${rowStatus(r.status)}</td></tr>`).concat(
      [`<tr class="total"><td>Total</td><td class="num">${pkr(s.total_planned)}</td><td class="num">${pkr(s.total_actual)}</td><td class="num">${pkr(s.total_planned - s.total_actual)}</td><td></td></tr>`]), [1, 2, 3])}
      <p class="small muted mt">Difference = planned − actual (negative means overspent).</p></div>
    <div class="card mt"><h2>Planned vs actual</h2>${planActualBars(d.rows)}</div>`; });
  if (ctx) bindGo();
};

views["bud-savings"] = async () => {
  await withBudget((d) => { const s = d.summary, pct = Math.min(100, Math.max(0, s.savings_percentage));
    return `<div class="grid g3 mb">${kpi("Savings", pkr(s.savings), "Money not spent this month", "good")}${kpi("Savings percentage", s.savings_percentage + "%", "of total available")}${kpi("Saved via savings categories", pkr(s.savings_category_total), "Emergency / investments spending")}</div>
      <div class="card"><h2>Savings rate</h2><div class="bar-track" style="height:22px"><div class="bar-fill" style="width:${pct}%;background:var(--ok)"></div></div>
      <p class="mt">${s.savings === 0 ? (s.overall_overspent ? `You have overspent by <strong class="up">${pkr(s.overall_overspend)}</strong>, so there are no savings.` : "All money is spent, so savings are zero.") : `You have kept <strong>${pkr(s.savings)}</strong> (${s.savings_percentage}%) of your ${pkr(s.total_available)}.`}</p>
      <ul class="small muted"><li>Savings = available amount − actual expenses (never below zero).</li><li>Unallocated amount (not yet planned for any category): <strong>${pkr(s.unallocated)}</strong>.</li></ul></div>`; });
};

views["bud-over"] = async () => {
  const ctx = await withBudget((d) => { const s = d.summary; return `
    ${s.overall_overspent ? `<div class="status-banner over"><div><div class="small">Overall</div><div class="big">Overspent by ${pkr(s.overall_overspend)}</div></div><div class="grow small">Actual spending ${pkr(s.total_actual)} is above the available ${pkr(s.total_available)}.</div></div>`
      : `<div class="status-banner within"><div><div class="small">Overall</div><div class="big">Within the monthly limit</div></div><div class="grow small">${pkr(s.remaining_balance)} remains.</div></div>`}
    ${s.over_allocated ? `<div class="banner warn">Planned amounts (${pkr(s.total_planned)}) exceed the available budget by ${pkr(-s.unallocated)}.</div>` : ""}
    <div class="card"><h2>Overspent categories</h2>${s.overspent_categories.length ? table(["Category", "Planned", "Actual", "Over by"], s.overspent_categories.map((c) => `<tr><td>${esc(c.category)}</td><td class="num">${pkr(c.planned)}</td><td class="num">${pkr(c.actual)}</td><td class="num up">${pkr(c.over_by)}</td></tr>`), [1, 2, 3]) : '<div class="empty">No category is over its planned amount.</div>'}</div>`; });
  if (ctx) bindGo();
};

views["bud-pdf"] = async () => {
  const ctx = await withBudget((d) => `<div class="card mb"><h2>Monthly PDF report</h2><p>${esc(d.summary.budget_type)} · ${esc(d.summary.month)} — ${d.details.confirmed ? '<span class="pill ok">Confirmed</span>' : '<span class="pill warn">Not confirmed</span>'}</p>
    <p class="small muted">Review the figures, confirm the budget, then generate the PDF. Reports are only created after confirmation.</p>
    <div class="row">${d.details.confirmed ? "" : '<button class="btn secondary" id="conf">Confirm budget</button>'}<button class="btn" id="gen" ${d.details.confirmed ? "" : "disabled"}>Generate PDF</button>${linkBtn("bud-analysis", "Review analysis", "ghost")}</div></div><div class="card"><h2>Budget reports</h2><div id="rep"></div></div>`);
  if (!ctx) return; bindGo(); const id = encodeURIComponent(S.budgetId);
  const { reports } = await api("/api/reports"); $("#rep").innerHTML = reportTable(reports.filter((r) => r.kind === "budget"));
  if ($("#conf")) $("#conf").onclick = () => guard(async () => { await api(`/api/budgets/${id}/confirm`, "POST", {}); ok("Budget confirmed."); go("bud-pdf"); });
  $("#gen").onclick = () => guard(async () => { const r = await api(`/api/budgets/${id}/pdf`, "POST", {}); ok("PDF created: " + r.report.filename); window.open("/reports/" + encodeURIComponent(r.report.filename), "_blank"); go("bud-pdf"); });
};

/* ===== GENERAL ===== */
views.reports = async () => {
  const { reports } = await api("/api/reports");
  render(`<div class="card"><h2>Previous reports</h2>${reportTable(reports)}</div>`);
};
views.developer = async () => {
  const d = await api("/api/developer");
  render(`<div class="card"><h2>Developer information</h2>${d.available ? `<table><tbody><tr><td>Name</td><td><strong>${esc(d.developer_name)}</strong></td></tr><tr><td>GitHub username</td><td>${esc(d.github_username)}</td></tr><tr><td>Email</td><td>${esc(d.email)}</td></tr></tbody></table>
    ${d.placeholder ? '<div class="banner warn mt">The GitHub username is still the template placeholder. Edit <code>config/developer.json</code>.</div>' : ""}
    <p class="small muted mt">This information appears in the footer of every PDF page.</p>` : '<div class="banner err">Developer information is missing or invalid. Check config/developer.json.</div>'}</div>`);
};

/* ---------------- boot ---------------- */
function tick() {
  const now = new Date(), tz = Intl.DateTimeFormat().resolvedOptions().timeZone;
  $("#clock").innerHTML = `${now.toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short", year: "numeric" })}<br>${now.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })} · ${esc(tz)}`;
}
async function start() {
  buildNav(); tick(); setInterval(tick, 20000);
  $("#menu-toggle").onclick = () => $("#sidebar").classList.toggle("open");
  $("#exit-btn").onclick = async () => {
    if (!confirm("Exit Smart Life Planner? Any unconfirmed trip changes will be discarded.")) return;
    try { await api("/api/exit", "POST", {}); } catch (e) { /* server already stopping */ }
    document.body.innerHTML = '<div style="font-family:system-ui;text-align:center;margin-top:20vh"><h1>Smart Life Planner has stopped</h1><p>Your confirmed trips and budgets are saved. You can close this tab.</p></div>';
  };
  try { S.boot = await api("/api/bootstrap"); } catch (e) { $("#view").innerHTML = `<div class="banner err">${esc(e.message)}</div>`; return; }
  $("#banners").innerHTML = S.boot.summary.warnings.map((w) => `<div class="banner warn">${esc(w)}</div>`).join("");
  await go("dashboard");
}
start();

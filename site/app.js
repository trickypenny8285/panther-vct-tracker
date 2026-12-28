"use strict";

const ALL = "All";

let DATA = null;
const filters = { region: ALL, event: ALL, patch: ALL, map: ALL };

/* ---------- filtering ---------- */
function match(row) {
  return ["region", "event", "patch", "map"].every((k) => filters[k] === ALL || row[k] === filters[k]);
}
function fillSelect(id, values, key) {
  const sel = $(id);
  const keep = filters[key];
  const opts = [ALL, ...[...new Set(values)].filter(Boolean).sort()];
  sel.innerHTML = opts.map((v) => `<option${v === keep ? " selected" : ""}>${esc(v)}</option>`).join("");
  if (!opts.includes(keep)) filters[key] = ALL;
  sel.onchange = () => { filters[key] = sel.value; render(); };
}
function setupFilters() {
  const rows = DATA.ult_rounds; // only offer choices that have ult data
  fillSelect("f-region", rows.map((r) => r.region), "region");
  fillSelect("f-event", rows.map((r) => r.event), "event");
  fillSelect("f-patch", rows.map((r) => r.patch), "patch");
  fillSelect("f-map", rows.map((r) => r.map), "map");
}

/* ---------- sections ---------- */
function renderKpis() {
  const c = DATA.counts;
  const items = [
    [c.series, "Series stored"],
    [c.maps, "Maps with a complete record"],
    [c.rounds_with_economy, "Rounds with economy (live only)"],
    [c.ults, "Ults captured (live only)"],
  ];
  $("kpis").innerHTML = items.map(([v, l]) => `<div class="kpi"><div class="v">${fmtInt(v)}</div><div class="l">${l}</div></div>`).join("");
  $("updated").textContent = `Updated ${new Date(DATA.generated_at).toLocaleString("en-US", { dateStyle: "medium", timeStyle: "short" })}.`;
  $("sample-banner").hidden = !DATA.sample;
  renderUltSample();
}

/* Says how much is behind the ult table. It changes by itself once some agents have enough rounds. */
function renderUltSample() {
  const agents = new Map();
  for (const r of DATA.ult_rounds) {
    const a = agents.get(r.agent) || { n: 0, won: 0 };
    a.n += r.rounds; a.won += r.won;
    agents.set(r.agent, a);
  }
  const all = [...agents.values()];
  const most = Math.max(0, ...all.map((a) => a.n));
  const rated = all.filter((a) => rateShown(a.won, a.n)).length;
  $("ult-badge").hidden = rated > 0;
  $("ult-sample").textContent = "Ults are only caught in matches the tracker watches live. " + (rated
    ? `${fmtInt(rated)} ${rated === 1 ? "agent has" : "agents have"} enough rounds for a win rate so far. The others show a count.`
    : `No agent has enough rounds for a win rate yet: the one with the most has ${fmtInt(most)}, and it takes about 100. The findings above rest on thousands.`);
}

/* Round win rate by ult: one row for every agent in the data, even with no ults yet. */
const ULT_COLUMNS = [
  { key: "agent", label: "Agent" },
  { key: "all", label: "All rounds" },
  { key: "clean", label: "Without mirrors" },
  { key: "mirror", label: "Mirrors only" },
  { key: "first", label: "Ulted first in mirror" },
];
const ultSort = { key: "all", by: "n", desc: true };
function renderUltWinRates() {
  const names = [...DATA.comps.flatMap((r) => r.comp), ...DATA.ult_rounds.map((r) => r.agent)];
  const agents = new Map([...new Set(names)].filter((a) => a && a !== "?").map((a) => [a, {
    agent: a, all: { n: 0, won: 0 }, clean: { n: 0, won: 0 }, mirror: { n: 0, won: 0 }, first: { n: 0, won: 0 },
  }]));
  for (const r of DATA.ult_rounds.filter((x) => match(x) && agents.has(x.agent))) {
    const a = agents.get(r.agent);
    const split = r.mirror == null ? [] : [r.mirror ? "mirror" : "clean"]; // null: can't tell if it was a mirror
    for (const k of ["all", ...split]) { a[k].n += r.rounds; a[k].won += r.won; }
    a.first.n += r.first_rounds || 0; a.first.won += r.first_won || 0;
  }
  const { key, by, desc } = ultSort;
  // A mirror is 50% by definition, so it needs no minimum. Elsewhere a rate needs enough rounds.
  const hasRate = (k, c) => c.n > 0 && (k === "mirror" || rateShown(c.won, c.n));
  const value = (a) => (by === "n" ? a[key].n || null : hasRate(key, a[key]) ? pct(a[key].won, a[key].n) : null);
  const list = [...agents.values()].sort((a, b) => {
    const names = a.agent.localeCompare(b.agent);
    if (key === "agent") return desc ? -names : names;
    const x = value(a), y = value(b);
    // No rate goes last either way; among those, more rounds first.
    if (x == null || y == null) return (x == null) - (y == null) || b[key].n - a[key].n || names;
    return (desc ? y - x : x - y) || b[key].n - a[key].n || names;
  });
  const head = (k, b, label, num) => {
    const on = key === k && by === b;
    return `<th${num ? ' class="num"' : ""}${on ? ` aria-sort="${desc ? "descending" : "ascending"}"` : ""}>` +
      `<button type="button" class="sort" data-key="${k}" data-by="${b}">${label}${on ? (desc ? " ▼" : " ▲") : ""}</button></th>`;
  };
  const tips = {
    all: (a, c) => `${a} ult used: won ${c.won} of ${c.n} rounds, mirrors included`,
    clean: (a, c) => `Only one team used a ${a} ult: that team won ${c.won} of ${c.n} rounds`,
    mirror: (a, c) => `Both teams used a ${a} ult in ${c.n / 2} rounds (each counts once per team)`,
    first: (a, c) => `The team that used its ${a} ult first won ${c.won} of ${c.n} mirror rounds`,
  };
  const table = $("ult-winrates");
  table.innerHTML = `<thead><tr>${ULT_COLUMNS.map((c) => (c.key === "agent"
    ? head("agent", "name", c.label)
    : head(c.key, "rate", c.label) + head(c.key, "n", "Rounds", true))).join("")}</tr></thead><tbody>` +
    list.map((a) => `<tr><td>${esc(a.agent)}</td>${ULT_COLUMNS.slice(1).map(({ key: k }) => {
      const c = a[k];
      if (!c.n) return `<td class="muted" data-tip="No rounds captured for these filters yet">–</td><td></td>`;
      if (k === "mirror") return `<td>${barCell(pct(c.won, c.n), tips[k](a.agent, c))}</td><td class="num">${c.n}</td>`;
      const range = likelyRange(c.won, c.n), between = `${range[0].toFixed(0)}% and ${range[1].toFixed(0)}%`;
      if (!hasRate(k, c)) {
        return `<td class="muted" data-tip="${esc(`${tips[k](a.agent, c)}. Too few rounds for a win rate: it could be anywhere between ${between}`)}">${c.won} of ${c.n} won</td><td class="num">${c.n}</td>`;
      }
      return `<td>${barCell(pct(c.won, c.n), `${tips[k](a.agent, c)}. Likely between ${between}`, range)}</td><td class="num">${c.n}</td>`;
    }).join("")}</tr>`).join("") + "</tbody>";
  if (!$("ult-rule")) {
    table.closest(".table-wrap").insertAdjacentHTML("afterend", `<p class="note" id="ult-rule">A win rate appears once its likely range reaches no more than ${MAX_RANGE_POINTS} points either way, which takes about 100 rounds near 50% and fewer for a lopsided rate. Until then the cell shows the count. The smaller numbers next to a rate are its likely range.</p>`);
  }
  table.querySelectorAll("button.sort").forEach((b) => {
    b.onclick = () => {
      const same = ultSort.key === b.dataset.key && ultSort.by === b.dataset.by;
      ultSort.desc = same ? !ultSort.desc : b.dataset.key !== "agent";
      ultSort.key = b.dataset.key; ultSort.by = b.dataset.by;
      renderUltWinRates();
      table.querySelector(`button[data-key="${ultSort.key}"][data-by="${ultSort.by}"]`).focus();
    };
  });
}

function render() {
  renderUltWinRates();
}

fetch("data.json", { cache: "no-cache" })
  .then((r) => { if (!r.ok) throw new Error(`data.json: HTTP ${r.status}`); return r.json(); })
  .then((d) => { DATA = d; renderKpis(); setupFilters(); render(); })
  .catch((e) => { document.querySelector("main, .viz-root").insertAdjacentHTML("beforeend", `<p class="banner">Could not load data: ${esc(e.message)}</p>`); });

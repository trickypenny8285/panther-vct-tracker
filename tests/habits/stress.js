"use strict";
/* Accuracy check for the habit engine, on made-up players only.
   Run: node tests/habits/stress.js [part of a name ...]   (about 15 minutes for everything)
   It prints how often players without a habit are told they have one, in lobbies that are messy in
   different ways, and how often a habit we planted is found. docs/ranked-habits-accuracy.md has the results. */
const { Worker, isMainThread, parentPort } = require("node:worker_threads");
const os = require("node:os");
const E = require("../../site/habits/engine.js");
const S = require("../../site/habits/sample.js");

function rng(a) {
  return () => { a = (a + 0x6d2b79f5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}
const MAINS = [["Jett", "Raze"], ["Omen", "Viper"], ["Sova", "Fade"], ["Cypher", "Killjoy"]];
const main = (i) => ({ agents: MAINS[i % 4], matches: 40 });
/* Guesses at how much more often some agents go first than others in their role. Not measured. */
const GOES_FIRST = { Jett: 1.4, Raze: 1.4, Neon: 1.5, Waylay: 1.3, Reyna: 0.9, Iso: 0.8, Yoru: 0.6, Breach: 0.8, Sova: 0.7, Skye: 1.2, "KAY/O": 1.2, Gekko: 1.1, Tejo: 0.7, Clove: 1.3, Viper: 0.7, Brimstone: 0.8, Astra: 0.7, Harbor: 1.1, Chamber: 1.4, Cypher: 0.8, Killjoy: 0.8 };
const messy = (i) => {
  const r = rng(i * 77 + 5), friend = r() < 0.5;
  return {
    ...main(i), spread: 0.3, form: 0.25, sideEdge: { Ascent: -0.05, Lotus: 0.04, Split: -0.05, Bind: 0.03 }, afk: 0.05, revive: 0.1, entryOf: GOES_FIRST, session: 7,
    duo: friend ? { agent: ["Sage", "Reyna", "Omen", "Sova"][Math.floor(r() * 4)], skill: 0.8 + r() * 0.4, entry: 0.7 + r() * 0.8 } : null,
  };
};
/* Riot leaves out positions or money for some matches, and some matches end early */
function holes(matches, i) {
  const r = rng(i);
  for (const m of matches) {
    const stats = () => m.roundResults.flatMap((q) => q.playerStats);
    if (r() < 0.4) stats().forEach((s) => s.kills.forEach((k) => { k.playerLocations = []; }));
    if (r() < 0.4) stats().forEach((s) => { s.economy = { ...s.economy, spent: 0, remaining: 0 }; });
    if (r() < 0.1) m.roundResults = m.roundResults.slice(0, 8);
  }
  return matches;
}
const LOBBIES = {
  even: ["Even lobbies", 400, main],
  short: ["8 to 12 matches", 400, (i) => ({ ...main(i), matches: 8 + (i % 5) })],
  long: ["100 matches", 150, (i) => ({ ...main(i), matches: 100 })],
  fill: ["Plays every role", 200, () => ({ agents: ["Jett", "Omen", "Sova", "Cypher", "Reyna", "Sage", "Breach", "Clove"], matches: 40 })],
  mostly: ["One main agent, a few games on others", 200, () => ({ agents: ["Jett", "Jett", "Jett", "Jett", "Jett", "Jett", "Omen", "Sova"], matches: 40 })],
  spread: ["Players who differ a lot from each other", 200, (i) => ({ ...main(i), spread: 0.4 })],
  friend: ["Same friend in the same role every match", 200, () => ({ agents: ["Jett", "Raze"], matches: 40, duo: { agent: "Reyna", entry: 0.5 } })],
  weakfriend: ["Much weaker friend every match", 200, (i) => ({ ...main(i), duo: { agent: "Sage", skill: 0.7 } })],
  sides: ["Maps that favor one side by a lot", 200, (i) => ({ ...main(i), sideEdge: { Ascent: -0.1, Lotus: 0.1, Split: -0.1, Bind: 0.1 } })],
  lopsided: ["One-sided matches", 200, (i) => ({ ...main(i), form: 0.4 })],
  afk: ["Someone does nothing in 1 of 4 matches", 200, (i) => ({ ...main(i), afk: 0.25 })],
  revive: ["Revives in 4 of 10 rounds", 200, (i) => ({ ...main(i), revive: 0.4 })],
  holes: ["Missing positions, missing money, early endings", 200, main, holes],
  messy: ["A mix of the above", 800, messy],
  messyshort: ["A mix, with 8 to 15 matches", 400, (i) => ({ ...messy(i), matches: 8 + (i % 8) })],
  firstagent: ["Agent that goes first more than others in its role", 200, (i) => ({ agents: [["Jett"], ["Clove"], ["Skye"], ["Chamber"]][i % 4], matches: 40, entryOf: GOES_FIRST })],
  weak: ["Player much weaker than the lobby", 200, (i) => ({ ...main(i), skill: 0.8 })],
  strong: ["Player much stronger than the lobby", 200, (i) => ({ ...main(i), skill: 1.25 })],
};
/* A medium and a strong version of each habit */
const PLANTED = {
  "first-death": [{ firstDeath: 1.5 }, { firstDeath: 2.2 }], untraded: [{ trade: 0.6 }, { trade: 0.2 }], alone: [{ roam: 0.2 }, { roam: 0.3 }],
  "give-back": [{ giveBack: 3 }, { giveBack: 8 }], careless: [{ careless: 2 }, { careless: 4 }], "plant-death": [{ plantDeath: 2 }, { plantDeath: 4 }],
  "quiet-attack": [{ quietAttack: 0.6 }, { quietAttack: 0.2 }], "quiet-defense": [{ quietDefense: 0.6 }, { quietDefense: 0.2 }], "off-buy": [{ offBuy: 0.05 }, { offBuy: 0.12 }],
  "lost-lead": [{ lead: -0.06 }, { lead: -0.15 }], "lost-plant": [{ plant: -0.08 }, { plant: -0.2 }], "lost-eco": [{ eco: -0.1 }, { eco: -0.25 }],
  "after-losses": [{ tilt: 1.4 }, { tilt: 2.2 }], "long-session": [{ fade: 1.4 }, { fade: 2.2 }], "map:Split": [{ maps: { Split: -0.15 } }, { maps: { Split: -0.35 } }],
};
const RUNS = {};
for (const [k, [, count, make, after]] of Object.entries(LOBBIES)) RUNS["lobby " + k] = { count, make, after, seed: 11e6 };
for (const [id, levels] of Object.entries(PLANTED)) for (const [n, count] of [[40, 160], [100, 80]]) levels.forEach((v, k) => {
  RUNS[`planted ${id} ${k ? "strong" : "medium"} ${n}`] = { count, seed: 23e6, make: (i) => ({ ...messy(i), ...v, matches: n }) };
});
RUNS["looks after every match"] = { count: 300, seed: 31e6, make: messy, looks: true };
RUNS["looks through every filter"] = { count: 300, seed: 37e6, make: (i) => ({ ...messy(i), agents: ["Jett", "Raze", "Omen"], matches: 100 }), filters: true };

const brief = (r) => r.habits.map((h) => [h.id, h.status, h.n, h.x, h.extra ?? null, h.progress ? h.progress.change : null]);
function play(name, i) {
  const run = RUNS[name];
  let matches = S.generate({ seed: run.seed + i * 131, ...run.make(i) });
  if (run.after) matches = run.after(matches, i);
  const d = matches.map((m) => E.digest(m, S.ME, S.content)), out = { h: brief(E.judge(d)) };
  if (run.looks) { out.more = []; for (let k = 8; k <= d.length; k++) out.more.push(brief(E.judge(d.slice(0, k)))); }
  if (run.filters) {
    const r = E.judge(d);
    out.more = [];
    for (const map of ["", ...r.maps]) for (const agent of ["", ...r.agents]) for (const last of [0, 10, 20, 40]) out.more.push(brief(E.judge(d, { map, agent, last })));
  }
  return out;
}

if (!isMainThread) parentPort.on("message", ([name, from, to]) => { const out = []; for (let i = from; i < to; i++) out.push(play(name, i)); parentPort.postMessage([name, out]); });
else {
  const want = process.argv.slice(2), jobs = [], got = {};
  for (const [name, { count }] of Object.entries(RUNS)) if (!want.length || want.some((w) => name.includes(w))) for (let i = 0; i < count; i += 20) jobs.push([name, i, Math.min(count, i + 20)]);
  let next = 0, open = 0;
  const share = (a, f) => ((a.filter(f).length / a.length) * 100).toFixed(1) + "%";
  const has = (h, s) => h.some((x) => x[1] === s);
  const report = () => {
    for (const [k, [label]] of Object.entries(LOBBIES)) {
      const d = got["lobby " + k];
      if (!d) continue;
      const by = {};
      let poss = 0, move = 0;
      for (const { h } of d) { for (const x of h) { if (x[1] === "clear") { const id = x[0].split(":")[0]; by[id] = (by[id] || 0) + 1; } poss += x[1] === "possible"; } move += h.some((x) => x[5] === "worse" || x[5] === "better"); }
      console.log(`${label} | ${d.length} | clear ${share(d, (o) => has(o.h, "clear"))} | possible per player ${(poss / d.length).toFixed(2)} | strength ${share(d, (o) => has(o.h, "strength"))} | any change ${((move / d.length) * 100).toFixed(1)}% | ${Object.entries(by).sort((a, b) => b[1] - a[1]).map(([a, b]) => `${a} ${((b / d.length) * 100).toFixed(1)}`).join(", ")}`);
    }
    const mix = got["lobby messy"];
    for (const id of Object.keys(PLANTED)) for (const n of [40, 100]) for (const level of ["medium", "strong"]) {
      const d = got[`planted ${id} ${level} ${n}`];
      if (!d) continue;
      const mine = d.map((o) => o.h.find((x) => x[0] === id) || [id, "more", 0, 0, null]), tested = mine.filter((x) => x[4] != null), clear = tested.filter((x) => x[1] === "clear");
      const N = tested.reduce((s, x) => s + x[2], 0), X = tested.reduce((s, x) => s + x[3], 0), extra = (a) => a.reduce((s, x) => s + x[4], 0) / a.length;
      const base = mix ? ` | wrongly clear ${share(mix, (o) => o.h.some((x) => x[0] === id && x[1] === "clear"))}` : "";
      console.log(`${id} ${level} ${n} | ${((X / N) * 100).toFixed(0)}% against ${(((X - extra(tested) * tested.length) / N) * 100).toFixed(0)}% | clear ${share(mine, (x) => x[1] === "clear")} | shown ${share(mine, (x) => x[1] === "clear" || x[1] === "possible")} | says no big gap ${share(mine, (x) => x[1] === "none" || x[1] === "strength")} | too few ${share(mine, (x) => x[1] === "more")} | size when clear ${clear.length >= 10 ? (extra(clear) / extra(tested)).toFixed(2) + "x" : "-"}${base}`);
    }
    for (const name of ["looks after every match", "looks through every filter"]) {
      const d = got[name];
      if (!d) continue;
      const kept = (o) => o.more.some((_, k) => k > 3 && o.more[k].some((x) => x[1] === "clear" && [1, 2, 3, 4].every((b) => o.more[k - b].some((y) => y[0] === x[0] && y[1] === "clear"))));
      console.log(`${name} | ${d.length} | clear once ${share(d, (o) => has(o.h, "clear"))} | clear at any look ${share(d, (o) => o.more.some((h) => has(h, "clear")))}${name.includes("match") ? ` | clear five matches running ${share(d, kept)}` : ""}`);
    }
  };
  for (let w = 0; w < Math.min(os.cpus().length, jobs.length); w++) {
    const worker = new Worker(__filename);
    const step = () => { if (next < jobs.length) worker.postMessage(jobs[next++]); else { worker.terminate(); if (!--open) report(); } };
    open++;
    worker.on("message", ([name, out]) => { (got[name] = got[name] || []).push(...out); step(); });
    worker.on("error", (e) => { console.error(e); process.exit(1); });
    step();
  }
}

"use strict";
/* Judging: players with no habit, and habits that change. */
const test = require("node:test");
const assert = require("node:assert/strict");
const E = require("../../site/habits/engine.js");
const S = require("../../site/habits/sample.js");

test("players with no habit are rarely told they have one", () => {
  let wrong = 0;
  const N = 150, sets = [["Jett", "Raze"], ["Omen", "Viper"], ["Sova", "Fade"], ["Cypher", "Jett", "Omen"]];
  for (let s = 0; s < N; s++) {
    const r = E.analyze(S.generate({ seed: 50000 + s, matches: s % 2 ? 40 : 20, agents: sets[s % 4] }), S.ME, S.content);
    wrong += r.habits.some((h) => h.status === "clear");
  }
  assert.ok(wrong / N <= 0.05, `${wrong} of ${N} players`);
});

test("progress: sees a habit that got better in the last 10 matches", () => {
  let better = 0;
  for (let s = 0; s < 20; s++) {
    const old = S.generate({ seed: 300 + s, matches: 30, firstDeath: 3 }), now = S.generate({ seed: 700 + s, matches: 10, firstDeath: 0.5 });
    now.forEach((m) => { m.matchInfo.gameStartMillis += 1e10; });
    better += E.analyze([...old, ...now], S.ME, S.content).habits.find((h) => h.id === "first-death").progress.change === "better";
  }
  assert.ok(better >= 16, `${better} of 20 players`);
});

test("a friend you always queue with is left out of the comparison", () => {
  const ms = S.generate({ seed: 9, matches: 30, agents: ["Jett"], duo: { agent: "Reyna" } });
  const count = (party) => {
    const total = (m) => { const m2 = structuredClone(m); if (!party) m2.players.forEach((p) => { delete p.partyId; }); return Object.values(E.digest(m2, S.ME, S.content).tallies["quiet-attack"].base).reduce((s, [, n]) => s + n, 0); };
    return ms.map(total).reduce((a, b) => a + b);
  };
  const attackRounds = ms.reduce((s, m) => s + E.digest(m, S.ME, S.content).rounds.filter((r) => r[2] === "Attack").length, 0);
  assert.equal(count(false) - count(true), attackRounds);
});

test("a friend with another style doesn't make the player look like they die first", () => {
  let wrong = 0;
  for (let s = 0; s < 60; s++) wrong += E.analyze(S.generate({ seed: 800 + s, matches: 40, duo: { agent: "Reyna", entry: 0.5 } }), S.ME, S.content).habits.find((h) => h.id === "first-death").status === "clear";
  assert.ok(wrong <= 5, `${wrong} of 60 players`);
});

test("thin data gives 'can't tell', not 'no big gap', for a player who has the habit", () => {
  let calm = 0;
  for (let s = 0; s < 40; s++) calm += E.analyze(S.generate({ seed: 60 + s, matches: 40, lead: -0.15 }), S.ME, S.content).habits.find((h) => h.id === "lost-lead").status === "none";
  assert.ok(calm <= 8, `${calm} of 40 players`);
});

test("trying every filter rarely turns up a habit that isn't there", () => {
  let wrong = 0;
  for (let s = 0; s < 40; s++) {
    const d = S.generate({ seed: 4000 + s, matches: 60, agents: ["Jett", "Raze"] }).map((m) => E.digest(m, S.ME, S.content)), r = E.judge(d);
    const views = [...r.maps.map((map) => ({ map })), ...r.agents.map((agent) => ({ agent })), { last: 10 }, { last: 20 }, { last: 40 }];
    wrong += views.some((f) => E.judge(d, f).habits.some((h) => h.status === "clear"));
  }
  assert.ok(wrong <= 5, `${wrong} of 40 players`);
});

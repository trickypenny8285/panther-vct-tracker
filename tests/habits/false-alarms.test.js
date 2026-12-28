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
  assert.ok(wrong / N <= 0.15, `${wrong} of ${N} players`);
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

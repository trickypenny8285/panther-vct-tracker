"use strict";
/* Judging: simulated players with one known habit each. */
const test = require("node:test");
const assert = require("node:assert/strict");
const E = require("../../site/habits/engine.js");
const S = require("../../site/habits/sample.js");

/* ---------- planted habits: the simulator gives one habit, the analysis must find it ---------- */
const PLANTED = {
  "first-death": { firstDeath: 2.2 }, untraded: { trade: 0.15 }, "give-back": { giveBack: 60, matches: 80 }, careless: { careless: 8 },
  "quiet-attack": { quietAttack: 0 }, "off-buy": { offBuy: 0.12 }, "lost-lead": { lead: -0.35 }, "lost-plant": { plant: -0.4 },
  alone: { roam: 0.4 }, "plant-death": { plantDeath: 40, matches: 60 }, "lost-eco": { eco: -0.5, matches: 80 },
  "long-session": { fade: 5, matches: 120 },
  "after-losses": { tilt: 5, matches: 120, maps: { Ascent: -0.2, Bind: -0.2, Haven: -0.2 } }, "map:Split": { maps: { Split: -0.4 }, matches: 60 },
};
/* Chances for these come about two to four times a match, so 40 matches often only get to "possible". */
const ACCEPT = { "give-back": ["clear", "possible"], "plant-death": ["clear", "possible"] };
for (const [id, planted] of Object.entries(PLANTED)) {
  test(`finds a planted habit: ${id}`, () => {
    let found = 0;
    for (let s = 0; s < 20; s++) {
      const r = E.analyze(S.generate({ seed: 100 + s, matches: 40, agents: ["Omen", "Viper"], ...planted }), S.ME, S.content);
      found += r.habits.find((h) => h.id === id).status === "clear" || (ACCEPT[id] || []).includes(r.habits.find((h) => h.id === id).status);
    }
    assert.ok(found >= 16, `found in ${found} of 20 players`);
  });
}

"use strict";
/* Counting: hand-written rounds with known answers. Run all with: node --test tests/habits/*.test.js */
const test = require("node:test");
const assert = require("node:assert/strict");
const E = require("../../site/habits/engine.js");
const S = require("../../site/habits/sample.js");

/* ---------- a tiny hand-written match, so every count can be checked by eye ---------- */
const RED = ["me", "r2", "r3", "r4", "r5"], BLUE = ["b1", "b2", "b3", "b4", "b5"];
const AGENT = ["Jett", "Sova", "Omen", "Cypher", "Raze"];
const content = { agents: Object.fromEntries(AGENT.map((a) => [a, a])), maps: { m: "Ascent" }, roleOf: S.content.roleOf };
const eco = (loadoutValue = 4000, spent = 4000, remaining = 0) => ({ loadoutValue, spent, remaining });
const at = (spots) => Object.entries(spots).map(([puuid, [x, y]]) => ({ puuid, location: { x, y } }));
/* kills: [seconds, killer, victim, assistants?, { spots, victim spot }?] */
function round(n, winner, code, kills, extra = {}, buys = {}) {
  return {
    roundNum: n, winningTeam: winner, winningTeamRole: winner === "Red" ? "Attacker" : "Defender", roundResultCode: code,
    bombPlanter: null, plantRoundTime: 0, defuseRoundTime: 0, ...extra,
    playerStats: [...RED, ...BLUE].map((id) => ({
      puuid: id, economy: buys[id] || eco(),
      kills: kills.filter((k) => k[1] === id).map(([t, killer, victim, assistants = [], where = {}]) => ({ timeSinceRoundStartMillis: t * 1000, killer, victim, assistants, victimLocation: where.me, playerLocations: where.spots ? at(where.spots) : [] })),
    })),
  };
}
function match(rounds, i = 0, over = {}) {
  const w = (t) => rounds.filter((r) => r.winningTeam === t).length;
  return {
    matchInfo: { matchId: "x" + i, mapId: "m", queueId: "competitive", isCompleted: true, gameStartMillis: i * 1e9, gameLengthMillis: 2e6, ...over },
    players: [...RED, ...BLUE].map((puuid, k) => ({ puuid, teamId: k < 5 ? "Red" : "Blue", characterId: AGENT[k % 5] })),
    teams: ["Red", "Blue"].map((teamId) => ({ teamId, won: w(teamId) > rounds.length / 2, roundsWon: w(teamId), roundsPlayed: rounds.length })),
    roundResults: rounds,
  };
}
const habits = (rounds) => Object.fromEntries(E.analyze([match(rounds)], "me", content).habits.map((h) => [h.id, h]));
const count = (h) => [h.x, h.n];

test("first death: kills arrive unsorted, and a tie for first is skipped", () => {
  const h = habits([
    round(1, "Blue", "", [[30, "b1", "r2"], [10, "b2", "me"]]),
    round(2, "Blue", "", [[10, "b1", "r2"], [30, "b2", "me"]]),
    round(3, "Blue", "", [[10, "b1", "r2"], [10, "b2", "me"]]),
    round(4, "Blue", "", []),
  ]);
  assert.deepEqual(count(h["first-death"]), [1, 2]);
});

test("untraded: the killer must die to a teammate within 5 seconds", () => {
  const h = habits([
    round(1, "Blue", "", [[10, "b1", "me"], [15, "r2", "b1"]]),
    round(2, "Blue", "", [[10, "b1", "me"], [15.001, "r2", "b1"]]),
    round(3, "Blue", "", [[10, "b1", "me"], [12, "r2", "b2"]]),
    /* last player alive cannot be traded, so it is not a chance */
    round(4, "Blue", "Elimination", [[1, "b1", "r2"], [2, "b1", "r3"], [3, "b1", "r4"], [4, "b1", "r5"], [5, "b1", "me"]]),
  ]);
  assert.deepEqual(count(h.untraded), [2, 3]);
});

test("give-back: dying within 10 seconds of your own first kill", () => {
  const h = habits([
    round(1, "Blue", "", [[10, "me", "b1"], [20, "b2", "me"]]),
    round(2, "Blue", "", [[10, "me", "b1"], [20.001, "b2", "me"]]),
    round(3, "Blue", "", [[10, "r2", "b1"], [12, "b2", "me"]]),
  ]);
  assert.deepEqual(count(h["give-back"]), [1, 2]);
});

test("careless: dying while two or more players up", () => {
  const h = habits([
    round(1, "Red", "", [[1, "r2", "b1"], [2, "r2", "b2"], [3, "b3", "me"]]),
    round(2, "Red", "", [[1, "r2", "b1"], [2, "r2", "b2"], [3, "b3", "r2"], [4, "b3", "me"]]),
    round(3, "Red", "", [[1, "r2", "b1"], [2, "b3", "me"], [3, "r2", "b2"], [4, "r2", "b3"]]),
  ]);
  assert.deepEqual(count(h.careless), [1, 2]);
});

test("alone: nearest living teammate more than about 20 meters away, and only when positions are known", () => {
  const me = { x: 0, y: 0 }, near = { r2: [3000, 0], r3: [0, 1900], r4: [9000, 9000], r5: [5000, 0] }, far = { ...near, r3: [0, 2100] };
  const h = habits([
    round(1, "Blue", "", [[10, "b1", "me", [], { me, spots: near }]]),
    round(2, "Blue", "", [[10, "b1", "me", [], { me, spots: far }]]),
    round(3, "Blue", "", [[10, "b1", "me"]]),
    /* the closest teammate is already dead */
    round(4, "Blue", "", [[5, "b1", "r3"], [10, "b1", "me", [], { me, spots: near }]]),
  ]);
  assert.deepEqual(count(h.alone), [2, 3]);
  assert.deepEqual(h.alone.evidence.map((e) => [e.round, e.extra]), [[3, 21], [5, 30]]);
});

test("plant-death: dying within 10 seconds after your team's plant, if you were alive for it", () => {
  const plant = { bombPlanter: "r3", plantRoundTime: 30000 };
  const h = habits([
    round(1, "Blue", "", [[40, "b1", "me"]], plant),
    round(2, "Blue", "", [[40.001, "b1", "me"]], plant),
    round(3, "Blue", "", [[29, "b1", "me"]], plant),
    round(4, "Red", "Detonate", [], plant),
    round(5, "Blue", "", [[40, "b1", "me"]]),
  ]);
  assert.deepEqual(count(h["plant-death"]), [1, 3]);
});

test("lost-eco: a full buy that loses to a team worth under 10,000", () => {
  const all = (ids, v) => Object.fromEntries(ids.map((p) => [p, eco(v)])), poor = all(BLUE, 1900);
  const h = habits([
    round(1, "Blue", "", [], {}, { ...all(RED, 4000), ...poor }),
    round(2, "Red", "", [], {}, { ...all(RED, 4000), ...poor }),
    round(3, "Blue", "", [], {}, { ...all(RED, 3999), ...poor }),
    round(4, "Blue", "", [], {}, { ...all(RED, 4000), ...all(BLUE, 2000) }),
    round(12, "Blue", "", [], {}, { ...all(RED, 4000), ...poor }),
  ]);
  assert.deepEqual(count(h["lost-eco"]), [1, 2]);
});

test("matches Riot can't have finished properly are refused with a reason", () => {
  const ok = match([round(1, "Red", "", [])]);
  assert.equal(E.problem(ok, "me"), null);
  assert.equal(E.problem(ok, "stranger"), "player not in match");
  assert.equal(E.problem({ ...ok, players: ok.players.slice(1).concat({ puuid: "me", teamId: "Neutral" }) }, "me"), "not two teams of five");
  assert.equal(E.problem({ ...ok, roundResults: [] }, "me"), "no rounds");
  assert.equal(E.problem({}, "me"), "not a match");
  assert.equal(E.problem(null, "me"), "not a match");
});

test("an agent missing from the role list is left out, not guessed", () => {
  const m = match([round(1, "Blue", "", [[1, "b1", "me"]])]);
  m.players[0].characterId = "someone-new";
  const d = E.digest(m, "me", content);
  assert.equal(d.role, null);
  assert.deepEqual(d.tallies["first-death"].mine, {});
});

test("filters: agent and map narrow the matches, streaks still see every match", () => {
  const ms = S.generate({ ...S.PROFILES.duelist, seed: 3 }), all = E.analyze(ms, S.ME, S.content);
  const jett = E.analyze(ms, S.ME, S.content, { agent: "Jett" });
  assert.ok(jett.matches.length && jett.matches.every((m) => m.agent === "Jett"));
  for (const m of jett.matches) assert.equal(m.afterLosses, all.matches.find((x) => x.start === m.start).afterLosses);
});

test("a comparison rate drawn from under five matches is withheld", () => {
  const r = E.analyze(S.generate({ seed: 8, matches: 4 }), S.ME, S.content);
  assert.ok(r.habits.every((h) => h.baseRate === null));
});

test("quiet rounds: a kill, assist, survival or trade each makes a round useful", () => {
  const h = habits([
    round(1, "Blue", "", [[10, "b1", "me"]]),
    round(2, "Blue", "", [[10, "b1", "me"], [12, "r3", "b1"]]),
    round(3, "Blue", "", [[5, "r2", "b2", ["me"]], [10, "b1", "me"]]),
    round(4, "Blue", "", [[5, "me", "b2"], [10, "b1", "me"]]),
    round(5, "Blue", "", [[5, "b2", "r2"]]),
  ]);
  assert.deepEqual(count(h["quiet-attack"]), [1, 5]);
  assert.deepEqual(count(h["quiet-defense"]), [0, 0]);
});

test("kills after the round is decided do not count", () => {
  const wipe = BLUE.map((b, i) => [i + 1, "r2", b]);
  const h = habits([
    round(1, "Red", "Elimination", [...wipe, [7, "b1", "me"]]),
    round(2, "Red", "Detonate", [[80, "b1", "me"]], { bombPlanter: "r2", plantRoundTime: 30000 }),
    round(3, "Blue", "Defuse", [[62, "b1", "me"]], { bombPlanter: "r2", plantRoundTime: 30000, defuseRoundTime: 60000 }),
  ]);
  assert.deepEqual(count(h.untraded), [0, 0]);
  assert.deepEqual(count(h["quiet-attack"]), [0, 3]);
});

test("off-buy: pistols and overtime are left out, and being broke or keeping a rifle is not a choice", () => {
  const poor = Object.fromEntries(["r2", "r3", "r4", "r5"].map((p) => [p, eco(500, 500, 1000)]));
  const h = habits([
    round(0, "Blue", "", [], {}, { me: eco(500, 500, 9000) }),
    round(24, "Blue", "", [], {}, { me: eco(500, 500, 9000) }),
    round(1, "Blue", "", [], {}, { me: eco(500, 500, 5000) }),
    round(2, "Blue", "", [], {}, { me: eco(500, 500, 100) }),
    round(3, "Blue", "", [], {}, { ...poor, me: eco(4500, 4500, 0) }),
    round(4, "Blue", "", [], {}, { ...poor, me: eco(4500, 0, 1000) }),
  ]);
  assert.deepEqual(count(h["off-buy"]), [2, 4]);
});

test("team habits: lost after the first kill, lost after planting", () => {
  const plant = { bombPlanter: "r3", plantRoundTime: 30000 };
  const h = habits([
    round(1, "Blue", "", [[1, "r2", "b1"]]),
    round(2, "Red", "", [[1, "r2", "b1"]]),
    round(3, "Blue", "", [[1, "b1", "r2"]]),
    round(4, "Blue", "Defuse", [], { ...plant, defuseRoundTime: 60000 }),
    round(5, "Red", "Detonate", [], plant),
  ]);
  assert.deepEqual(count(h["lost-lead"]), [1, 2]);
  assert.deepEqual(count(h["lost-plant"]), [1, 2]);
});

test("sides: read from the plant or the rest of the half when Riot leaves the role out", () => {
  const strip = (r) => ({ ...r, winningTeamRole: undefined });
  const m = match([strip(round(0, "Blue", "", [])), strip(round(1, "Blue", "", [], { bombPlanter: "r2" })), strip(round(12, "Blue", "", []))]);
  assert.deepEqual(E.sideTeams(m), ["Red", "Red", null]);
});

test("only completed ranked matches count, and surrendered rounds are skipped", () => {
  const r = [round(1, "Blue", "", [[1, "b1", "me"]]), round(2, "Blue", "Surrendered", [])];
  const res = E.analyze([match(r, 1), match(r, 2, { queueId: "unrated" }), match(r, 3, { isCompleted: false })], "me", content);
  assert.equal(res.totalMatches, 1);
  assert.equal(res.matches[0].rounds.length, 1);
});

test("losing streaks reset after a win or an hour's break", () => {
  const L = [round(1, "Blue", "", [])], W = [round(1, "Red", "", [])], at = (min) => ({ gameStartMillis: min * 60000, gameLengthMillis: 30 * 60000 });
  const res = E.analyze([match(L, 1, at(0)), match(L, 2, at(40)), match(L, 3, at(80)), match(L, 4, at(300)), match(W, 5, at(340)), match(L, 6, at(380))], "me", content);
  assert.deepEqual(res.matches.map((m) => m.afterLosses), [0, 1, 2, 0, 1, 0]);
});

test("statistics match published values", () => {
  assert.ok(Math.abs(E.tUpper(2.262, 9) - 0.025) < 1e-4);
  assert.ok(Math.abs(E.tUpper(-1.833, 9) - 0.95) < 1e-4);
  assert.ok(Math.abs(E.tCrit(0.05, 30) - 1.697) < 1e-3);
  assert.deepEqual(E.bhPass([0.01, 0.04, 0.03, 0.5], 0.05), [true, false, false, false]);
  assert.deepEqual(E.bhPass([0.01, 0.03, 0.03, 0.5], 0.05), [true, true, true, false].map((v, i) => i === 0 || (v && 0.03 <= (0.05 * 3) / 4)));
});

test("no other player's id leaves the analysis", () => {
  const ms = S.generate(S.PROFILES.duelist);
  const text = JSON.stringify([ms.map((m) => E.digest(m, S.ME, S.content)), E.analyze(ms, S.ME, S.content)]);
  assert.ok(!/sample-\d+-|sample-agent/.test(text));
});

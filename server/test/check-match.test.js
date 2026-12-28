import test from "node:test";
import assert from "node:assert/strict";
import { check } from "../tools/check-match.mjs";
import sample from "../../site/habits/sample.js";

const make = () => sample.generate({ seed: 5, matches: 3 });
const failing = (change) => { const ms = make(); ms.forEach((m) => m.roundResults.forEach((r) => change(r, m))); return check(ms).filter((x) => !x.ok).map((x) => x.name); };

test("matches that fit every assumption pass", () => assert.deepEqual(failing(() => {}), []));
test("each wrong assumption is caught by its own line", () => {
  assert.deepEqual(failing((r) => { delete r.winningTeamRole; }).slice(0, 1), ["Riot says which side won"]);
  assert.deepEqual(failing((r) => { if (r.roundNum === 3) r.roundResultCode = "Timer"; }), ["Round result codes are ones we know"]);
  assert.deepEqual(failing((r) => r.playerStats.forEach((s) => s.kills.forEach((k) => { k.timeSinceRoundStartMillis += 30000; }))), ["Round times start when the buy phase ends"]);
  assert.deepEqual(failing((r) => r.playerStats.forEach((s) => { s.economy = { ...s.economy, remaining: s.economy.remaining + s.economy.spent }; })), ["\"remaining\" is money left after buying"]);
  assert.deepEqual(failing((r) => r.playerStats.forEach((s) => s.kills.forEach((k) => { k.playerLocations = []; }))), ["Deaths come with everyone's position", "One map unit is about a centimeter"]);
  assert.deepEqual(failing((r, m) => { m.teams[0].roundsWon = 99; }), ["Rounds add up to the final score"]);
});

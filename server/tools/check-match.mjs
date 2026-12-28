/* Checks what the habit analysis assumes about Riot's data against real matches. Run it once the key works:
     RIOT_API_KEY=... node server/tools/check-match.mjs "Your Name#TAG" na     (your own account only)
     node server/tools/check-match.mjs match1.json match2.json
   It prints no names or ids and saves nothing. */
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
import engine from "../../site/habits/engine.js";

const CODES = ["Elimination", "Detonate", "Defuse", "Surrendered", ""];
const share = (a) => (a.length ? a.filter(Boolean).length / a.length : null);
const pc = (v) => (v == null ? "no data" : Math.round(100 * v) + "%");
const median = (a) => a.sort((x, y) => x - y)[a.length >> 1];

export function check(matches) {
  const out = [], say = (ok, name, found) => out.push({ ok, name, found });
  const rounds = matches.flatMap((m) => m.roundResults), kills = rounds.flatMap((r) => r.playerStats.flatMap((s) => s.kills || []));

  const refused = matches.map((m) => engine.problem(m, m.players?.[0]?.puuid)).filter(Boolean);
  say(!refused.length, "Every match can be read", refused.join(", ") || `${matches.length} matches`);

  const scores = matches.map((m) => m.teams.every((t) => m.roundResults.filter((r) => r.winningTeam === t.teamId).length === t.roundsWon));
  say(share(scores) === 1, "Rounds add up to the final score", pc(share(scores)));

  const odd = [...new Set(rounds.map((r) => r.roundResultCode))].filter((c) => !CODES.includes(c));
  say(!odd.length, "Round result codes are ones we know", odd.length ? "new: " + odd.join(", ") : "all known");

  const roles = rounds.map((r) => r.winningTeamRole === "Attacker" || r.winningTeamRole === "Defender");
  say(share(roles) === 1, "Riot says which side won", pc(share(roles)));
  const sides = matches.flatMap((m) => m.roundResults.filter((r) => r.bombPlanter && r.winningTeamRole).map((r) => {
    const planter = m.players.find((p) => p.puuid === r.bombPlanter)?.teamId;
    return (planter === r.winningTeam) === (r.winningTeamRole === "Attacker");
  }));
  say(share(sides) === 1, "The planting team is the attacking side", pc(share(sides)));

  /* The buy phase lasts 30 seconds or more, so earlier kills mean the clock starts after it */
  const early = Math.min(...kills.map((k) => k.timeSinceRoundStartMillis));
  say(early < 25000, "Round times start when the buy phase ends", `earliest kill at ${(early / 1000).toFixed(1)} s`);
  const plants = rounds.filter((r) => r.bombPlanter).map((r) => r.plantRoundTime);
  say(plants.length > 0 && plants.every((t) => t > 0 && t <= 101000), "Plants fall inside the 100-second round", plants.length ? `latest at ${(Math.max(...plants) / 1000).toFixed(1)} s` : "no plants");

  /* If "remaining" is the money left after buying, next round's money minus it is one round's income */
  const income = matches.flatMap((m) => m.players.flatMap((p) => m.roundResults.slice(1).map((r, i) => {
    const before = m.roundResults[i];
    if ([12].includes(r.roundNum) || r.roundNum >= 24) return null;
    const a = before.playerStats.find((s) => s.puuid === p.puuid), b = r.playerStats.find((s) => s.puuid === p.puuid);
    if (!a?.economy || !b?.economy) return null;
    const now = b.economy.spent + b.economy.remaining, got = now - a.economy.remaining, most = 3300 + 200 * (a.kills || []).length;
    return now >= 8900 || (got >= 1000 && got <= most);
  }))).filter((x) => x !== null);
  say(share(income) >= 0.9, "\"remaining\" is money left after buying", `${pc(share(income))} of rounds fit`);

  const placed = kills.map((k) => !!k.victimLocation && (k.playerLocations || []).length > 0);
  say(share(placed) >= 0.95, "Deaths come with everyone's position", pc(share(placed)));
  const reach = kills.flatMap((k) => { const at = (k.playerLocations || []).find((l) => l.puuid === k.killer)?.location; return at && k.victimLocation ? [Math.hypot(at.x - k.victimLocation.x, at.y - k.victimLocation.y) / 100] : []; });
  say(reach.length > 0 && median(reach) > 4 && median(reach) < 50, "One map unit is about a centimeter", reach.length ? `middle fight distance ${median(reach).toFixed(0)} m` : "no positions");
  return out;
}

async function mine(id, region) {
  const get = async (r, path) => {
    const res = await fetch(`https://${r}.api.riotgames.com${path}`, { headers: { "X-Riot-Token": process.env.RIOT_API_KEY } });
    if (!res.ok) throw new Error(`Riot answered ${res.status}`);
    return res.json();
  };
  const [name, tag] = id.split("#").map(encodeURIComponent);
  const { puuid } = await get("americas", `/riot/account/v1/accounts/by-riot-id/${name}/${tag}`);
  const { history } = await get(region, `/val/match/v1/matchlists/by-puuid/${puuid}`);
  return Promise.all(history.filter((h) => h.queueId === "competitive").slice(0, 5).map((h) => get(region, `/val/match/v1/matches/${h.matchId}`)));
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const args = process.argv.slice(2);
  if (!args.length) { console.log('Usage: RIOT_API_KEY=... node check-match.mjs "Name#TAG" na   or   node check-match.mjs match.json'); process.exit(1); }
  const matches = args[0].includes("#") ? await mine(args[0], args[1] || "na") : args.map((f) => JSON.parse(readFileSync(f, "utf8")));
  if (!matches.length) { console.log("No ranked matches found."); process.exit(1); }
  const results = check(matches);
  for (const r of results) console.log(`${r.ok ? "OK   " : "CHECK"}  ${r.name}: ${r.found}`);
  process.exitCode = results.every((r) => r.ok) ? 0 : 2;
}

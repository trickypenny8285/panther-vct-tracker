"use strict";
/* Finds a player's round habits in Riot VAL-MATCH-V1 matches (MatchDto).

   Two steps, so a raw match never has to be stored:
   1. digest(match, puuid, content) boils one match down to counts. No other player's id, name or
      agent is in the result: everyone else is added up by role and side, or by team.
   2. judge(digests, filter) compares those counts and says what is a habit.

   How a habit is judged
   - Every habit is a bad event that can happen in a certain kind of round, for example
     "died first" in "rounds where someone died".
   - The player's rate is compared with other people in the SAME matches, so rank is already
     matched: players in the same role on the same side, or the opposing team for team habits.
     Map, after-losses and long-session habits compare the player with their own other matches.
   - Rounds in one match are not independent, so the uncertainty is worked out from match to
     match (cluster-robust standard error, t distribution), not from round counts.
   - Many habits are tested at once, so the Benjamini-Hochberg procedure holds the expected
     share of false habits among those marked "clear" to 5%.
   - "Clear" also needs the gap to be reliably bigger than a small one (MARGIN). Agents differ and
     lobbies aren't perfectly even, so a small gap says little even when it isn't luck.
   - Not finding a habit is not the same as not having one. "none" is only said when the data
     rules out a sizable gap (ROOM); otherwise the answer is "unsure". */
(function (root) {
  const VERSION = 1; // raise it when a definition changes, so stored digests are rebuilt
  const TRADE_MS = 5000, GIVEBACK_MS = 10000, PLANT_MS = 10000, SPIKE_MS = 45000, SESSION_GAP_MS = 60 * 60000;
  const ALONE = 2000; // map units; about 20 meters, taking one unit as a centimeter
  const FULL_BUY = 3900, LOW_BUY = 2000, TEAM_FULL = 20000, TEAM_SAVE = 10000; // the site's buy types: 20,000+ is a full buy, under 10,000 an eco or semi-eco
  const MIN_MATCHES = 8, MIN_OWN_MATCHES = 5, MIN_CHANCES = 20, FDR = 0.05, FDR_FILTERED = 0.002, RECENT = 10;
  const MARGIN = [0.1, 0.03], ROOM = [1 / 3, 0.08]; // share of the comparison rate, and at most this many points
  const POSSIBLE = 0.02, CHANGED = 0.003;

  /* ---------- statistics ---------- */
  function logGamma(x) {
    const c = [76.18009172947146, -86.50532032941677, 24.01409824083091, -1.231739572450155, 0.1208650973866179e-2, -0.5395239384953e-5];
    let y = x, s = 1.000000000190015;
    const t = x + 5.5 - (x + 0.5) * Math.log(x + 5.5);
    for (const k of c) s += k / ++y;
    return -t + Math.log((2.5066282746310005 * s) / x);
  }
  function betaCf(a, b, x) {
    const tiny = 1e-300;
    let c = 1, d = 1 - ((a + b) * x) / (a + 1);
    d = 1 / (Math.abs(d) < tiny ? tiny : d);
    let h = d;
    for (let m = 1; m <= 300; m++) {
      let k = (m * (b - m) * x) / ((a + 2 * m - 1) * (a + 2 * m));
      d = 1 + k * d; d = 1 / (Math.abs(d) < tiny ? tiny : d); c = 1 + k / c; if (Math.abs(c) < tiny) c = tiny; h *= d * c;
      k = (-(a + m) * (a + b + m) * x) / ((a + 2 * m) * (a + 2 * m + 1));
      d = 1 + k * d; d = 1 / (Math.abs(d) < tiny ? tiny : d); c = 1 + k / c; if (Math.abs(c) < tiny) c = tiny;
      h *= d * c;
      if (Math.abs(d * c - 1) < 1e-12) break;
    }
    return h;
  }
  function betaInc(a, b, x) {
    if (x <= 0) return 0;
    if (x >= 1) return 1;
    const f = Math.exp(logGamma(a + b) - logGamma(a) - logGamma(b) + a * Math.log(x) + b * Math.log(1 - x));
    return x < (a + 1) / (a + b + 2) ? (f * betaCf(a, b, x)) / a : 1 - (f * betaCf(b, a, 1 - x)) / b;
  }
  /* P(T > t) with df degrees of freedom */
  function tUpper(t, df) {
    const p = betaInc(df / 2, 0.5, df / (df + t * t)) / 2;
    return t >= 0 ? p : 1 - p;
  }
  function tCrit(p, df) {
    let lo = 0, hi = 200;
    for (let i = 0; i < 80; i++) { const m = (lo + hi) / 2; if (tUpper(m, df) > p) lo = m; else hi = m; }
    return (lo + hi) / 2;
  }
  /* Which p-values pass Benjamini-Hochberg at rate q */
  function bhPass(ps, q) {
    const order = ps.map((p, i) => [p, i]).sort((a, b) => a[0] - b[0]);
    let k = -1;
    order.forEach(([p], i) => { if (p <= (q * (i + 1)) / ps.length) k = i; });
    const out = ps.map(() => false);
    for (let i = 0; i <= k; i++) out[order[i][1]] = true;
    return out;
  }

  /* ---------- reading one match ---------- */
  function sideTeams(match) {
    /* Attacking team for each round index. winningTeamRole and the planter say it directly; a
       round with neither takes it from another round of the same half. Overtime swaps every round. */
    const teamOf = new Map(match.players.map((p) => [p.puuid, p.teamId]));
    const ids = match.teams.map((t) => t.teamId);
    const other = (t) => ids.find((x) => x !== t);
    const known = match.roundResults.map((r) => {
      if (r.winningTeamRole === "Attacker") return r.winningTeam;
      if (r.winningTeamRole === "Defender") return other(r.winningTeam);
      return (r.bombPlanter && teamOf.get(r.bombPlanter)) || null;
    });
    const half = (n) => (n < 12 ? 0 : n < 24 ? 1 : 2 + (n % 2));
    return match.roundResults.map((r, i) => {
      if (known[i]) return known[i];
      const j = match.roundResults.findIndex((q, k) => known[k] && half(q.roundNum) === half(r.roundNum));
      return j >= 0 ? known[j] : null;
    });
  }

  function readRound(r, attack, teamOf, teamIds) {
    if (r.roundResultCode === "Surrendered" || !teamIds.includes(r.winningTeam)) return null;
    let kills = r.playerStats.flatMap((s) => s.kills || [])
      .filter((k) => teamOf.has(k.victim))
      .map((k) => ({ t: k.timeSinceRoundStartMillis, killer: teamOf.has(k.killer) ? k.killer : null, victim: k.victim, assists: k.assistants || [], at: k.victimLocation, others: k.playerLocations || [] }))
      .sort((a, b) => a.t - b.t);
    const revived = new Set(kills.map((k) => k.victim)).size < kills.length;
    /* Riot also records kills made after the round was decided. Those must not count. */
    let end = Infinity;
    if (r.roundResultCode === "Detonate" && r.plantRoundTime) end = r.plantRoundTime + SPIKE_MS;
    else if (r.roundResultCode === "Defuse" && r.defuseRoundTime) end = r.defuseRoundTime;
    else if (r.roundResultCode === "Elimination" && !revived) {
      const loser = teamIds.find((t) => t !== r.winningTeam);
      let left = [...teamOf.values()].filter((t) => t === loser).length;
      for (const k of kills) if (teamOf.get(k.victim) === loser && --left === 0) { end = k.t; break; }
    }
    kills = kills.filter((k) => k.t <= end);
    const isEnemyKill = (k) => k.killer && teamOf.get(k.killer) !== teamOf.get(k.victim);
    const planted = !!(r.bombPlanter && teamOf.has(r.bombPlanter));
    const eco = new Map(r.playerStats.map((s) => [s.puuid, s.economy]));
    return {
      n: r.roundNum, winner: r.winningTeam, attack, kills, revived, isEnemyKill, eco, planted,
      tied: kills.length > 1 && kills[0].t === kills[1].t,
      plantAt: planted && r.plantRoundTime ? r.plantRoundTime : null,
      /* Some modes send the money fields as zeros. Then nothing can be said about buying. */
      hasMoney: [...eco.values()].some((e) => e && (e.spent > 0 || e.remaining > 0)),
      pistol: r.roundNum === 0 || r.roundNum === 12, overtime: r.roundNum >= 24,
      traded: (d) => !!d.killer && kills.some((k) => k.victim === d.killer && isEnemyKill(k) && k.t >= d.t && k.t - d.t <= TRADE_MS && teamOf.get(k.killer) === teamOf.get(d.victim)),
    };
  }

  const median = (v) => { const s = [...v].sort((a, b) => a - b), m = s.length >> 1; return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2; };

  /* Distance from a death to the nearest living teammate, or null if any position is missing */
  function nearestMate(d, matesAlive) {
    if (!d.at || !matesAlive.length) return null;
    let best = Infinity;
    for (const m of matesAlive) {
      const p = d.others.find((o) => o.puuid === m);
      if (!p || !p.location) return null;
      best = Math.min(best, Math.hypot(p.location.x - d.at.x, p.location.y - d.at.y));
    }
    return best;
  }

  /* Every (habit, happened) fact for one player in one round */
  function playerFacts(rd, id, team, mates, add, lead) {
    const { kills } = rd;
    const deaths = kills.filter((k) => k.victim === id), first = deaths[0];
    if (kills.length && !rd.tied) add("first-death", kills[0].victim === id, kills[0].t);

    if (first && first.killer && rd.isEnemyKill(first) && !rd.revived) {
      const dead = new Set(kills.filter((k) => k.t <= first.t).map((k) => k.victim));
      const up = mates.filter((m) => !dead.has(m));
      if (up.length) add("untraded", !rd.traded(first), first.t);
      const far = nearestMate(first, up);
      if (far != null) add("alone", far > ALONE, first.t, Math.round(far / 100));
    }
    if (kills.length && !rd.tied && rd.isEnemyKill(kills[0]) && kills[0].killer === id) {
      const d = deaths.find((k) => k.t - kills[0].t <= GIVEBACK_MS);
      add("give-back", !!d, d ? d.t : kills[0].t);
    }
    if (rd.plantAt && rd.attack === team && !(first && first.t <= rd.plantAt)) {
      add("plant-death", !!first && first.t - rd.plantAt <= PLANT_MS, first ? first.t : null);
    }
    if (lead && lead.has(id)) add("careless", lead.get(id).died, lead.get(id).t);
    if (rd.attack) {
      const useful = !first || kills.some((k) => (k.killer === id && rd.isEnemyKill(k)) || (k.assists.includes(id) && k.victim !== id)) || deaths.some(rd.traded);
      add(rd.attack === team ? "quiet-attack" : "quiet-defense", !useful, first ? first.t : null);
    }
    /* Pistol rounds and overtime give everyone the same money, so they say nothing about buying. */
    if (rd.hasMoney && !rd.pistol && !rd.overtime) {
      const mine = rd.eco.get(id), theirs = mates.map((m) => rd.eco.get(m));
      if (mine && theirs.length === 4 && theirs.every(Boolean)) {
        const team50 = median(theirs.map((e) => e.loadoutValue));
        const savedAlone = team50 >= FULL_BUY && mine.loadoutValue < LOW_BUY && mine.spent + mine.remaining >= FULL_BUY;
        const boughtAlone = team50 <= LOW_BUY && mine.loadoutValue >= FULL_BUY && mine.spent >= LOW_BUY;
        add("off-buy", savedAlone || boughtAlone, null, savedAlone ? "saved" : "bought");
      }
    }
  }

  /* For everyone still up when their team leads by two or more players: did they then die while that lead stood? */
  function leadDeaths(rd, teamOf, teamIds) {
    if (rd.revived) return null;
    const alive = new Map(teamIds.map((t) => [t, new Set([...teamOf].filter(([, x]) => x === t).map(([p]) => p))]));
    const out = new Map();
    for (const k of rd.kills) {
      const vt = teamOf.get(k.victim), ot = teamIds.find((t) => t !== vt);
      if (alive.get(vt).size - alive.get(ot).size >= 2 && alive.get(ot).size > 0) out.set(k.victim, { died: true, t: k.t });
      alive.get(vt).delete(k.victim);
      for (const [a, b] of [[vt, ot], [ot, vt]]) {
        if (alive.get(a).size - alive.get(b).size >= 2 && alive.get(b).size > 0) for (const p of alive.get(a)) if (!out.has(p)) out.set(p, { died: false, t: k.t });
      }
    }
    return out;
  }

  /* Why a match can't be used, or null if it can */
  function problem(m, puuid) {
    const i = m && m.matchInfo;
    if (!i || !Array.isArray(m.players) || !Array.isArray(m.teams) || !Array.isArray(m.roundResults)) return "not a match";
    if (i.queueId !== "competitive") return "not ranked";
    if (!i.isCompleted) return "not completed";
    if (!m.players.some((p) => p.puuid === puuid)) return "player not in match";
    const ids = m.teams.map((t) => t.teamId);
    if (ids.length !== 2 || !ids.every((t) => m.players.filter((p) => p.teamId === t).length === 5)) return "not two teams of five";
    if (!m.roundResults.length) return "no rounds";
    return null;
  }

  /* content: { agents: {characterId: name}, maps: {mapId: name}, roleOf(name) } */
  function digest(m, puuid, content) {
    if (problem(m, puuid)) return null;
    const me = m.players.find((p) => p.puuid === puuid);
    const teamIds = m.teams.map((t) => t.teamId);
    const teamOf = new Map(m.players.filter((p) => teamIds.includes(p.teamId)).map((p) => [p.puuid, p.teamId]));
    const matesOf = new Map([...teamOf].map(([id, t]) => [id, [...teamOf].filter(([p, x]) => x === t && p !== id).map(([p]) => p)]));
    const roles = new Map(m.players.map((p) => [p.puuid, content.roleOf(content.agents[p.characterId])]));
    const friends = new Set(m.players.filter((p) => p.partyId && p.partyId === me.partyId && p.puuid !== puuid).map((p) => p.puuid));
    const sides = sideTeams(m), rounds = [], tallies = {}, swing = {}, evidence = {};
    const bump = (habit, who, stratum, hit) => {
      const h = (tallies[habit] = tallies[habit] || { mine: {}, base: {} })[who], c = (h[stratum] = h[stratum] || [0, 0]);
      c[0] += hit ? 1 : 0; c[1]++;
    };
    const prove = (habit, rd, won, t, extra) => (evidence[habit] = evidence[habit] || []).push([rd.n + 1, won ? 1 : 0, t == null ? null : t, extra == null ? null : extra]);
    m.roundResults.forEach((r, k) => {
      const rd = readRound(r, sides[k], teamOf, teamIds);
      if (!rd) return;
      const sideOf = (t) => (!rd.attack ? "?" : rd.attack === t ? "Attack" : "Defense");
      rounds.push([rd.n + 1, rd.winner === me.teamId ? 1 : 0, sideOf(me.teamId)]);
      const lead = leadDeaths(rd, teamOf, teamIds);
      for (const [id, team] of teamOf) {
        const self = id === puuid, role = roles.get(id), won = rd.winner === team;
        /* A friend you queue with is in match after match, so their style would pass for the average */
        if (!self && friends.has(id)) continue;
        playerFacts(rd, id, team, matesOf.get(id), (habit, hit, t, extra) => {
          if (!self) { const s = (swing[habit] = swing[habit] || [0, 0, 0, 0]), at = hit ? 0 : 2; s[at] += won ? 1 : 0; s[at + 1]++; }
          if (!role) return;
          bump(habit, self ? "mine" : "base", role + "|" + sideOf(team), hit);
          if (self && hit) prove(habit, rd, won, t, extra);
        }, lead);
      }
      /* Team habits: my team against the team it faced */
      const team = (habit, t, stratum) => {
        const lost = rd.winner !== t, mine = t === me.teamId;
        bump(habit, mine ? "mine" : "base", stratum, lost);
        if (mine && lost) prove(habit, rd, false, null);
      };
      if (rd.kills.length && !rd.tied && rd.isEnemyKill(rd.kills[0])) { const t = teamOf.get(rd.kills[0].killer); team("lost-lead", t, "team|" + sideOf(t)); }
      if (rd.planted && rd.attack) team("lost-plant", rd.attack, "team|Attack");
      if (!rd.pistol && !rd.overtime) {
        const worth = (t) => [...teamOf].filter(([, x]) => x === t).reduce((s, [p]) => s + ((rd.eco.get(p) || {}).loadoutValue || 0), 0);
        const [a, b] = teamIds, va = worth(a), vb = worth(b);
        for (const [t, x, y] of [[a, va, vb], [b, vb, va]]) if (x >= TEAM_FULL && y > 0 && y < TEAM_SAVE) team("lost-eco", t, "team|" + sideOf(t));
      }
    });
    const mine = m.teams.find((t) => t.teamId === me.teamId), their = m.teams.find((t) => t.teamId !== me.teamId), i = m.matchInfo;
    return {
      v: VERSION, start: i.gameStartMillis, length: i.gameLengthMillis, map: content.maps[i.mapId] || "Unknown map",
      agent: content.agents[me.characterId] || "Unknown agent", role: roles.get(puuid), us: mine.roundsWon, them: their.roundsWon,
      result: mine.roundsWon === their.roundsWon ? "draw" : mine.won ? "win" : "loss", rounds, tallies, swing, evidence,
    };
  }

  /* ---------- judging ---------- */
  const HABITS = [
    ...["first-death", "untraded", "alone", "give-back", "careless", "plant-death", "quiet-attack", "quiet-defense", "off-buy"].map((id) => ({ id, vs: "role" })),
    ...["lost-lead", "lost-plant", "lost-eco"].map((id) => ({ id, vs: "team", isLoss: true })),
    { id: "after-losses", vs: "self" }, { id: "long-session", vs: "self" },
  ];

  const put = (store, stratum, i, [e, n]) => {
    if (!n) return;
    if (!store.has(stratum)) store.set(stratum, new Map());
    const row = store.get(stratum).get(i) || [0, 0];
    store.get(stratum).set(i, [row[0] + e, row[1] + n]);
  };
  const total = (rows) => { let e = 0, n = 0; for (const [a, b] of rows.values()) { e += a; n += b; } return [e, n]; };
  function pool(store) {
    const all = new Map();
    for (const rows of store.values()) for (const [i, [e, n]] of rows) { const r = all.get(i) || [0, 0]; all.set(i, [r[0] + e, r[1] + n]); }
    return all;
  }

  const gapOf = ([share, points], expected, n) => Math.min(share * expected, points * n);

  /* mine/base: Map stratum -> Map matchIndex -> [events, chances] */
  function compare(mine, base, minMatches) {
    let x = 0, n = 0, expected = 0;
    const u = new Map(), played = new Map(), everyone = pool(base);
    for (const [s, rows] of mine) {
      const [X, N] = total(rows);
      x += X; n += N;
      for (const [i, [, c]] of rows) played.set(i, (played.get(i) || 0) + c);
      /* No one to compare with in this role and side: use the whole comparison group */
      const others = base.has(s) && total(base.get(s))[1] ? base.get(s) : everyone;
      const [Xb, Nb] = total(others);
      if (!Nb) continue;
      const P = Xb / Nb;
      expected += N * P;
      for (const [i, [e, c]] of rows) u.set(i, (u.get(i) || 0) + e - c * P);
      for (const [i, [e, c]] of others) u.set(i, (u.get(i) || 0) - (N / Nb) * (e - c * P));
    }
    const m = played.size;
    /* A comparison rate from a handful of matches would describe particular people, so it is withheld. */
    const out = { enough: false, x, n, matches: m, rate: n ? x / n : null, baseRate: n && everyone.size >= MIN_OWN_MATCHES ? expected / n : null };
    if (n < MIN_CHANCES || m < minMatches || out.baseRate == null) return out;
    const extra = x - expected;
    let ss = 0;
    for (const [i, v] of u) ss += (v - ((played.get(i) || 0) * extra) / n) ** 2;
    const se = Math.sqrt((ss * m) / (m - 1)), df = m - 1;
    if (!(se > 0)) return out;
    const half = tCrit(0.05, df) * se;
    return { ...out, enough: true, extra, low: extra - half, high: extra + half, p: tUpper(extra / se, df),
      /* the same two tests, for a gap larger than MARGIN */
      over: tUpper((extra - gapOf(MARGIN, expected, n)) / se, df), under: tUpper((-extra - gapOf(MARGIN, expected, n)) / se, df),
      small: extra + half <= gapOf(ROOM, expected, n),
    };
  }

  /* Attack against defense for one habit: plain rates, not tested */
  function bySide(mine, base) {
    const out = {};
    for (const side of ["Attack", "Defense"]) {
      let x = 0, n = 0, expected = 0, ok = true;
      for (const [s, rows] of mine) {
        if (!s.endsWith(side)) continue;
        const [X, N] = total(rows), [Xb, Nb] = base.has(s) ? total(base.get(s)) : [0, 0];
        x += X; n += N;
        if (Nb) expected += (N * Xb) / Nb; else ok = false;
      }
      if (n) out[side] = { x, n, rate: x / n, baseRate: ok && pool(base).size >= MIN_OWN_MATCHES ? expected / n : null };
    }
    return Object.keys(out).length === 2 ? out : null;
  }

  /* The latest matches against the player's own earlier ones */
  function progress(mine, from) {
    const now = new Map(), before = new Map();
    for (const [s, rows] of mine) for (const [i, row] of rows) put(i >= from ? now : before, s, i, row);
    if (pool(before).size < MIN_MATCHES) return null;
    const c = compare(now, before, MIN_MATCHES);
    if (!c.enough) return null;
    return { now: c.rate, before: c.baseRate, change: c.p < CHANGED ? "worse" : c.p > 1 - CHANGED ? "better" : "same" };
  }

  /* digests: from digest(), any order. filter: { last, map, agent } */
  function judge(digests, filter = {}) {
    const all = digests.filter((d) => d && d.v === VERSION).sort((a, b) => a.start - b.start);
    /* Streaks and sessions are worked out before any filter, so a filter can't hide a match. */
    let streak = 0, game = 0, prevEnd = -Infinity;
    const info = all.map((d) => {
      if (d.start - prevEnd > SESSION_GAP_MS) { streak = 0; game = 0; }
      const seen = { d, afterLosses: streak, sessionGame: ++game };
      streak = d.result === "loss" ? streak + 1 : 0;
      prevEnd = d.start + d.length;
      return seen;
    });
    let use = info.filter(({ d }) => (!filter.map || d.map === filter.map) && (!filter.agent || d.agent === filter.agent));
    if (filter.last) use = use.slice(-filter.last);

    const mine = {}, base = {}, swing = {}, evidence = {};
    const store = (o, id) => (o[id] = o[id] || new Map());
    const prove = (id, i, rows) => { for (const [round, won, t, extra] of rows || []) (evidence[id] = evidence[id] || []).push({ match: i, round, won: !!won, t, extra }); };
    const matches = use.map(({ d, afterLosses, sessionGame }, i) => {
      for (const [id, t] of Object.entries(d.tallies)) {
        for (const [s, c] of Object.entries(t.mine)) put(store(mine, id), s, i, c);
        for (const [s, c] of Object.entries(t.base)) put(store(base, id), s, i, c);
      }
      for (const [id, s] of Object.entries(d.swing)) { const w = (swing[id] = swing[id] || [0, 0, 0, 0]); s.forEach((v, k) => (w[k] += v)); }
      for (const [id, rows] of Object.entries(d.evidence)) prove(id, i, rows);
      /* Quiet rounds again, this time against the player's own other matches */
      for (const [id, late] of [["after-losses", afterLosses >= 2], ["long-session", sessionGame >= 4]]) {
        const w = (swing[id] = swing[id] || [0, 0, 0, 0]);
        for (const q of ["quiet-attack", "quiet-defense"]) {
          for (const [s, c] of Object.entries((d.tallies[q] || { mine: {} }).mine)) put(store(late ? mine : base, id), s, i, c);
          if (late) prove(id, i, d.evidence[q]);
        }
        const quiet = new Set(["quiet-attack", "quiet-defense"].flatMap((q) => (d.evidence[q] || []).map((e) => e[0])));
        for (const [n, won] of d.rounds) { const at = quiet.has(n) ? 0 : 2; w[at] += won; w[at + 1]++; }
      }
      for (const [n, won, side] of d.rounds) {
        put(store(mine, "map:" + d.map), "map|" + side, i, [won ? 0 : 1, 1]);
        if (!won) prove("map:" + d.map, i, [[n, 0, null, null]]);
      }
      return { index: i, start: d.start, map: d.map, agent: d.agent, role: d.role, result: d.result, us: d.us, them: d.them, rounds: d.rounds, afterLosses, sessionGame };
    });

    const defs = HABITS.map((h) => ({ ...h }));
    if (!filter.map) {
      const names = [...new Set(matches.map((m) => m.map))].filter((x) => x !== "Unknown map").sort();
      for (const name of names) {
        const others = store(base, "map:" + name);
        for (const o of names) if (o !== name) for (const [s, rows] of mine["map:" + o]) for (const [i, row] of rows) put(others, s, i, row);
        defs.push({ id: "map:" + name, vs: "self", isLoss: true, map: name });
      }
    }
    const habits = defs.map((d) => {
      const a = store(mine, d.id), b = store(base, d.id), c = compare(a, b, d.vs === "self" ? MIN_OWN_MATCHES : MIN_MATCHES);
      /* How often the round was won with and without the event. A link only: a round that is already going
         badly also makes these events likelier, so this must not be turned into "rounds lost to this habit". */
      const w = swing[d.id], wins = !d.isLoss && w && w[1] >= MIN_CHANCES && w[3] >= MIN_CHANCES ? { hit: w[0] / w[1], miss: w[2] / w[3] } : null;
      return {
        ...d, ...c, needs: d.vs === "self" ? MIN_OWN_MATCHES : MIN_MATCHES, wins,
        perMatch: [...pool(a)].map(([i, [e, n]]) => [i, e, n]).sort((x, y) => x[0] - y[0]),
        sides: bySide(a, b), progress: d.vs === "self" ? null : progress(a, matches.length - RECENT), evidence: evidence[d.id] || [],
      };
    });
    const tested = habits.filter((h) => h.enough);
    /* Every filter is another chance for luck to look like a habit, so a filtered view has a higher bar */
    const q = filter.map || filter.agent || filter.last ? FDR_FILTERED : FDR;
    const bad = bhPass(tested.map((h) => h.over), q), good = bhPass(tested.map((h) => h.under), q);
    tested.forEach((h, i) => { h.status = bad[i] ? "clear" : good[i] ? "strength" : h.p < POSSIBLE ? "possible" : h.small ? "none" : "unsure"; });
    habits.forEach((h) => { if (!h.enough) h.status = "more"; });
    const rank = { clear: 0, possible: 1, unsure: 2, none: 3, strength: 4, more: 5 };
    habits.sort((a, b) => rank[a.status] - rank[b.status] || (a.status === "strength" ? b.p - a.p : (a.p ?? 1) - (b.p ?? 1)));
    return {
      matches, habits, totalMatches: info.length,
      maps: [...new Set(all.map((d) => d.map))].sort(), agents: [...new Set(all.map((d) => d.agent))].sort(),
    };
  }

  const analyze = (matches, puuid, content, filter) => judge(matches.map((m) => digest(m, puuid, content)), filter);

  const api = { VERSION, digest, judge, analyze, problem, sideTeams, bhPass, tUpper, tCrit };
  if (typeof module === "object" && module.exports) module.exports = api; else root.HabitEngine = api;
})(typeof self !== "undefined" ? self : this);

// Calculates every answer. No AI and no network: a query in, a number with its likely range out.
// Works in the browser (window.Ask) and in Node (require).
(function (root) {
'use strict';
const NONE = -1;              // "not known" or "doesn't apply". Never a value that a real count can take.
const MAX_MARGIN = 0.10;      // no figure is shown if its likely range reaches further than this
const MIN_SERIES = 10;

// ---------- load: one row per team per round, per map and per series ----------
function load(d) {
  const M = d.maps.length, R = d.rounds.won.length, c = d.rounds;
  const r = {}, m = {};
  for (const k of ['side', 'round', 'half', 'ih', 'win', 'first', 'plant', 'us', 'them', 'su', 'st', 'pistol', 'next', 'prev',
    'laterW', 'laterN', 'halfwin', 'mapwin', 'streak']) r[k] = new Int8Array(2 * R).fill(NONE);
  r.map = new Int32Array(2 * R); r.t = new Int8Array(2 * R); r.how = new Array(2 * R);
  for (const k of ['mapwin', 'side', 'halfUs', 'halfThem', 'pistols', 'p1', 'p2', 'ot', 'rounds', 'us', 'them', 'r1']) m[k] = new Int8Array(2 * M);
  let at = 0;
  for (let i = 0; i < M; i++) {
    const n = d.maps[i][3], wins = [0, 0], half = [0, 0], pist = [[0, 0], [0, 0]], start = at;
    const wonBy = x => c.won[x] === 'a' ? +c.atk[x] : 1 - c.atk[x];
    for (let k = 0; k < n; k++) wins[wonBy(at + k)]++;
    for (let k = 0; k < 12; k++) half[wonBy(at + k)]++;
    pist[0][wonBy(at)] = 1; pist[1][wonBy(at + 12)] = 1;
    const run = [0, 0], score = [0, 0], w = wins[0] > wins[1] ? 0 : 1;
    for (let k = 0; k < n; k++, at++) {
      const h = k < 12 ? 1 : k < 24 ? 2 : 3, ih = h === 3 ? 0 : k % 12 + 1, first = h === 1 ? start : start + 12;
      const end = h === 1 ? start + 12 : start + Math.min(n, 24), winner = wonBy(at);
      if (k === 12 || k >= 24) run[0] = run[1] = 0;
      for (let side = 0; side < 2; side++) {
        const x = 2 * at + side, t = side === 0 ? +c.atk[at] : 1 - c.atk[at];
        r.map[x] = i; r.t[x] = t; r.side[x] = side; r.round[x] = k + 1; r.half[x] = h; r.ih[x] = ih;
        r.win[x] = +(winner === t);
        r.first[x] = c.first[at] === '-' ? NONE : +((c.first[at] === 'a') === (side === 0));
        r.plant[x] = +c.plant[at]; r.how[x] = c.how[at];
        const alive = [c.alive_a[at], c.alive_d[at]].map(v => v === '-' ? NONE : +v);
        r.us[x] = alive[side]; r.them[x] = alive[1 - side];
        r.su[x] = score[t]; r.st[x] = score[1 - t];
        r.mapwin[x] = +(w === t);
        r.streak[x] = run[t] ? run[t] : -run[1 - t];   // rounds won (+) or lost (-) in a row before this one, same half
        if (h < 3) {
          r.pistol[x] = pist[h - 1][t];
          if (at > first) r.prev[x] = +(wonBy(at - 1) === t);
          if (at + 1 < end) r.next[x] = +(wonBy(at + 1) === t);
          let won = 0, all = 0;
          for (let j = first; j < end; j++) all += wonBy(j) === t;
          for (let j = at + 1; j < end; j++) won += wonBy(j) === t;
          r.laterW[x] = won; r.laterN[x] = end - at - 1;
          const other = end - first - all;
          r.halfwin[x] = all === other ? NONE : +(all > other);
        } else { r.laterN[x] = 0; r.laterW[x] = 0; }
      }
      score[winner]++; run[winner]++; run[1 - winner] = 0;
    }
    for (let t = 0; t < 2; t++) {
      const x = 2 * i + t;
      m.mapwin[x] = +(w === t); m.side[x] = +c.atk[start] === t ? 0 : 1;
      m.halfUs[x] = half[t]; m.halfThem[x] = half[1 - t]; m.p1[x] = pist[0][t]; m.p2[x] = pist[1][t];
      m.pistols[x] = pist[0][t] + pist[1][t]; m.ot[x] = +(n > 24); m.rounds[x] = n; m.us[x] = wins[t]; m.them[x] = wins[1 - t];
    }
  }
  const has = d.maps.map(x => [new Set(x[6]), new Set(x[7])]);
  return { d, r, m, R, M, has };
}

// ---------- the numbers ----------
// Student's t, 97.5% (or another tail): normal quantile with the usual expansion. Checked against scipy in the tests.
function normal(p) {
  // Acklam's inverse normal
  const a = [-39.69683028665376, 220.9460984245205, -275.9285104469687, 138.357751867269, -30.66479806614716, 2.506628277459239],
    b = [-54.47609879822406, 161.5858368580409, -155.6989798598866, 66.80131188771972, -13.28068155288572],
    c = [-0.007784894002430293, -0.3223964580411365, -2.400758277161838, -2.549732539343734, 4.374664141464968, 2.938163982698783],
    d = [0.007784695709041462, 0.3224671290700398, 2.445134137142996, 3.754408661907416];
  if (p > 0.97575) {
    const q = Math.sqrt(-2 * Math.log(1 - p));
    return -((((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1));
  }
  const q = p - 0.5, s = q * q;
  return (((((a[0] * s + a[1]) * s + a[2]) * s + a[3]) * s + a[4]) * s + a[5]) * q / (((((b[0] * s + b[1]) * s + b[2]) * s + b[3]) * s + b[4]) * s + 1);
}
function tq(p, v) {
  const z = normal(p), z3 = z ** 3, z5 = z ** 5, z7 = z ** 7;
  return z + (z3 + z) / (4 * v) + (5 * z5 + 16 * z3 + 3 * z) / (96 * v * v) + (3 * z7 + 19 * z5 + 17 * z3 - 15 * z) / (384 * v ** 3);
}
const total = o => { let n = 0, y = 0; for (const [a, b] of o.values()) { n += a; y += b; } return [n, y]; };

// `groups` is series -> [how many, how many yes]. Rounds of one series are not independent, so the
// series is the unit of luck: the range comes from how much whole series differ from each other.
function summarise(groups, kind) {
  const [n, y] = total(groups), S = groups.size;
  if (!n) return { n: 0, series: 0, small: true };
  const p = y / n;
  if (S < 2) return { n, y, series: S, value: p, small: true };
  let v = 0;
  for (const [a, b] of groups.values()) v += (b - p * a) ** 2;
  v *= S / (S - 1) / n ** 2;
  const t = tq(0.975, S - 1);
  let lo, hi;
  if (kind === 'mean') { lo = p - t * Math.sqrt(v); hi = p + t * Math.sqrt(v); } else {
    // Wilson range, with the sample shrunk to what it is worth after allowing for series.
    const worth = p > 0 && p < 1 ? Math.min(n, p * (1 - p) / v) : S, z = t * t / worth;
    const mid = (p + z / 2) / (1 + z), half = Math.sqrt(p * (1 - p) * z + z * z / 4) / (1 + z);
    lo = Math.max(0, mid - half); hi = Math.min(1, mid + half);
  }
  const wide = kind === 'mean' ? Math.max(p - lo, hi - p) > 0.15 * Math.abs(p) || n < 100 : Math.max(p - lo, hi - p) > MAX_MARGIN;
  return { n, y, series: S, value: p, lo, hi, small: S < MIN_SERIES || wide };
}

// Difference between two groups that may share series. `tests` widens the range when many pairs were looked at.
function difference(A, B, tests = 1) {
  const [n1, y1] = total(A), [n2, y2] = total(B), p1 = y1 / n1, p2 = y2 / n2;
  const all = new Set([...A.keys(), ...B.keys()]), S = all.size;
  let v = 0;
  for (const s of all) {
    const a = A.get(s) || [0, 0], b = B.get(s) || [0, 0];
    v += ((a[1] - p1 * a[0]) / n1 - (b[1] - p2 * b[0]) / n2) ** 2;
  }
  const half = tq(1 - 0.025 / tests, S - 1) * Math.sqrt(v * S / (S - 1)), value = p1 - p2;
  return { value, lo: value - half, hi: value + half, clear: value - half > 0 || value + half < 0 };
}

// ---------- outcomes ----------
// zero: exactly one of the two teams gets it, so rows where both teams qualify say nothing and are dropped.
// round: the same for both teams, so it is counted once. own: each team has its own value.
const OUTCOMES = {
  round: {
    win: { kind: 'zero', y: (r, x) => r.win[x] },
    first: { kind: 'zero', y: (r, x) => r.first[x] },
    next: { kind: 'zero', y: (r, x) => r.next[x] },
    rest: { kind: 'zero', ratio: true, y: (r, x) => r.laterW[x], n: (r, x) => r.laterN[x] },
    halfwin: { kind: 'zero', y: (r, x) => r.halfwin[x] },
    mapwin: { kind: 'zero', y: (r, x) => r.mapwin[x] },
    pistol: { kind: 'zero', y: (r, x) => r.pistol[x] },
    plant: { kind: 'round', y: (r, x) => r.plant[x] },
    defuse: { kind: 'round', y: (r, x) => +(r.how[x] === 'd') },
    explode: { kind: 'round', y: (r, x) => +(r.how[x] === 'x') },
    time: { kind: 'round', y: (r, x) => +(r.how[x] === 't') },
    elim: { kind: 'round', y: (r, x) => +(r.how[x] === 'e') },
    flawless: { kind: 'own', y: (r, x) => r.us[x] === NONE ? NONE : +(r.win[x] === 1 && r.us[x] === 5) },
    anyflawless: { kind: 'round', y: (r, x) => r.us[x] === NONE || r.them[x] === NONE ? NONE : +((r.win[x] ? r.us[x] : r.them[x]) === 5) },
    elimwin: { kind: 'own', y: (r, x) => +(r.win[x] === 1 && r.how[x] === 'e') },
  },
  map: {
    mapwin: { kind: 'zero', y: (m, x) => m.mapwin[x] },
    ot: { kind: 'round', y: (m, x) => m.ot[x] },
    rounds: { kind: 'round', mean: true, y: (m, x) => m.rounds[x] },
    bothpistols: { kind: 'own', y: (m, x) => +(m.pistols[x] === 2) },
    nopistols: { kind: 'own', y: (m, x) => +(m.pistols[x] === 0) },
    onesided: { kind: 'round', y: (m, x) => +(m.pistols[x] !== 1) },
    halfwin: { kind: 'zero', y: (m, x) => m.halfUs[x] === 6 ? NONE : +(m.halfUs[x] > 6) },
    score: { kind: 'round', y: (m, x, q) => +(Math.max(m.us[x], m.them[x]) === q.score[0] && Math.min(m.us[x], m.them[x]) === q.score[1]) },
  },
};

// ---------- which rows count ----------
const inRange = (v, a) => v >= a[0] && v <= a[1];
function mapTest(db, w) {
  const { d, has } = db, ev = d.events;
  const agent = new Map(d.agents.map((a, i) => [a, i]));
  const ids = l => (l || []).map(a => { if (!agent.has(a)) throw Error('unknown agent ' + a); return agent.get(a); });
  const us = ids(w.agents), no = ids(w.noAgents), them = ids(w.oppAgents), comp = w.comp && ids(w.comp);
  return (i, t) => {
    const x = d.maps[i], s = d.series[x[0]], e = ev[s[0]];
    if (w.maps && !w.maps.includes(x[1])) return false;
    if (w.regions && !w.regions.includes(e[1])) return false;
    if (w.tiers && !w.tiers.includes(e[2])) return false;
    if (w.events && !w.events.includes(s[0])) return false;
    if (w.patches && !w.patches.includes(x[2])) return false;
    if (w.dates && !inRange(s[1], w.dates)) return false;
    if (w.teams && !w.teams.includes(x[4 + t])) return false;
    if (w.opps && !w.opps.includes(x[5 - t])) return false;
    return us.every(a => has[i][t].has(a)) && no.every(a => !has[i][t].has(a)) && them.every(a => has[i][1 - t].has(a))
      && (!comp || comp.every(a => has[i][t].has(a)));
  };
}
const ROUND = {
  side: (r, x, v) => r.side[x] === v, half: (r, x, v) => r.half[x] === v, round: (r, x, v) => inRange(r.round[x], v),
  inHalf: (r, x, v) => inRange(r.ih[x], v), win: (r, x, v) => r.win[x] === v, first: (r, x, v) => r.first[x] === v,
  plant: (r, x, v) => r.plant[x] === v, how: (r, x, v) => r.how[x] === v, prev: (r, x, v) => r.prev[x] === v,
  pistol: (r, x, v) => r.pistol[x] === v, us: (r, x, v) => r.us[x] !== NONE && inRange(r.us[x], v),
  them: (r, x, v) => r.them[x] !== NONE && inRange(r.them[x], v), score: (r, x, v) => r.su[x] === v[0] && r.st[x] === v[1],
  lead: (r, x, v) => inRange(r.su[x] - r.st[x], v), streak: (r, x, v) => inRange(r.streak[x], v),
  // results of named rounds of the same half: {1: 1, 2: 0} = won its first round, lost its second
  results: (r, x, v) => r.half[x] < 3 && Object.entries(v).every(([k, won]) => {
    const y = x + 2 * (k - r.ih[x]);
    return r.map[y] === r.map[x] && r.half[y] === r.half[x] && r.win[y] === won;
  }),
};
const MAP = {
  firstSide: (m, x, v) => m.side[x] === v, half: (m, x, v) => m.halfUs[x] === v[0] && m.halfThem[x] === v[1],
  halfLead: (m, x, v) => inRange(m.halfUs[x] - m.halfThem[x], v), pistols: (m, x, v) => m.pistols[x] === v,
  p1: (m, x, v) => m.p1[x] === v, p2: (m, x, v) => m.p2[x] === v, ot: (m, x, v) => m.ot[x] === v,
  mapwin: (m, x, v) => m.mapwin[x] === v,
};
const GROUPS = {
  map: (db, i) => db.d.maps[i][1], region: (db, i) => db.d.events[db.d.series[db.d.maps[i][0]][0]][1],
  tier: (db, i) => db.d.events[db.d.series[db.d.maps[i][0]][0]][2], patch: (db, i) => db.d.maps[i][2],
  month: (db, i) => db.d.series[db.d.maps[i][0]][1].slice(0, 7), team: (db, i, t) => db.d.maps[i][4 + t],
  side: (db, i, t, x, T) => T.side[x], round: (db, i, t, x, T) => T.round[x] > 24 ? null : T.round[x], survivors: (db, i, t, x, T) => T.us[x] === NONE ? null : T.us[x],
  halfscore: (db, i, t, x, T) => `${T.halfUs[x]}-${T.halfThem[x]}`,
  agent: (db, i, t) => db.d.maps[i][6 + t].map(a => db.d.agents[a]),
  comp: (db, i, t) => db.d.maps[i][6 + t].map(a => db.d.agents[a]).sort().join(', '),
};

function run(db, q) {
  if (q.unit === 'player') return players(db, q);
  if (q.unit === 'series') return seriesRows(db, q);
  if (q.outcome === 'pick') return picks(db, q);
  const isRound = q.unit === 'round', T = isRound ? db.r : db.m, o = OUTCOMES[q.unit][q.outcome];
  if (!o) throw Error('unknown outcome ' + q.outcome);
  const yes = x => q.invert ? (o.n ? o.n(T, x) : 1) - o.y(T, x, q) : o.y(T, x, q);
  const w = q.where || {}, okMap = mapTest(db, w), tests = isRound ? ROUND : MAP;
  const mine = Object.entries(isRound ? w.r || {} : w.m || {}).map(([k, v]) => {
    if (!tests[k]) throw Error('unknown condition ' + k);
    return x => tests[k](T, x, v);
  });
  const across = isRound && w.m ? Object.entries(w.m).map(([k, v]) => (i, t) => MAP[k](db.m, 2 * i + t, v)) : [];
  const n = 2 * (isRound ? db.R : db.M), keep = new Uint8Array(n);
  const mapOf = x => isRound ? T.map[x] : x >> 1, teamOf = x => isRound ? T.t[x] : x & 1;
  let lastMap = -1, ok = [false, false];
  for (let x = 0; x < n; x++) {
    const i = mapOf(x);
    if (i !== lastMap) { lastMap = i; ok = [0, 1].map(t => okMap(i, t) && across.every(f => f(i, t))); }
    if (!ok[teamOf(x)] || !mine.every(f => f(x)) || o.y(T, x, q) === NONE) continue;
    if (o.n && !o.n(T, x)) continue;
    keep[x] = 1;
  }
  const by = q.by && GROUPS[q.by], only = q.only && new Set(q.only.map(String));
  const cells = new Map(), pairs = new Map();
  const add = (key, x) => {
    const s = db.d.maps[mapOf(x)][0];
    if (!cells.has(key)) cells.set(key, new Map());
    const g = cells.get(key), v = g.get(s) || [0, 0];
    v[0] += o.n ? o.n(T, x) : 1; v[1] += yes(x); g.set(s, v);
  };
  const keysOf = x => {
    if (!keep[x]) return [];
    if (!by) return [''];
    const k = by(db, mapOf(x), teamOf(x), x, T);
    return (Array.isArray(k) ? k : [k]).filter(v => v !== null && (!only || only.has(String(v))));
  };
  const dropped = new Map();
  for (let x = 0; x < n; x += 2) {
    const a = keysOf(x), b = keysOf(x + 1);
    for (const k of a) if (o.kind === 'own' || !b.includes(k)) add(k, x); else if (o.kind === 'round') add(k, x); else dropped.set(k, (dropped.get(k) || 0) + 1);
    for (const k of b) if (o.kind === 'own' || !a.includes(k)) add(k, x + 1);
  }
  const kind = o.mean ? 'mean' : 'rate', one = k => ({ ...summarise(cells.get(k) || new Map(), kind), dropped: dropped.get(k) || 0 });
  const res = { kind, unit: isRound ? (q.outcome === 'halfwin' || q.outcome === 'mapwin' && w.r.inHalf && !w.r.half ? 'halves' : q.outcome === 'mapwin' ? 'maps' : 'rounds') : 'maps' };
  if (!by) return { ...res, ...one('') };
  return finishGroups(res, new Set([...cells.keys(), ...dropped.keys()]), one, cells, q);
}

function finishGroups(res, keys, one, cells, q) {
  const all = [...keys].map(k => ({ key: k, ...one(k) }));
  const sign = q.order === 'low' ? 1 : -1;
  const shown = all.filter(g => !g.small).sort((a, b) => sign * (a.value - b.value));
  const best = shown[0];
  if (q.order === 'key') shown.sort((a, b) => a.key < b.key ? -1 : 1);
  const out = { ...res, groups: shown, best: best && best.key, tooSmall: all.filter(g => g.small && g.n).length, allMirrored: all.length > 0 && all.every(g => !g.n) };
  if (shown.length > 1) {
    // The best of many always looks better than it is, so every pair counts as a test.
    const pairs = shown.length * (shown.length - 1) / 2;
    out.ties = shown.filter(g => g !== best && !difference(cells.get(best.key), cells.get(g.key), pairs).clear).map(g => g.key);
    if (shown.length === 2) out.diff = difference(cells.get(shown[0].key), cells.get(shown[1].key));
  }
  return out;
}

// How often an agent, a comp or a map is played.
function picks(db, q) {
  const okMap = mapTest(db, q.where || {}), cells = new Map(), base = new Map(), maps = q.by === 'map';
  for (let i = 0; i < db.M; i++) for (let t = 0; t < (maps ? 1 : 2); t++) {
    if (!(okMap(i, t) || maps && okMap(i, 1))) continue;
    const s = db.d.maps[i][0]; base.set(s, (base.get(s) || 0) + 1);
    let k = GROUPS[q.by](db, i, t);
    for (const v of Array.isArray(k) ? k : [k]) {
      if (q.only && !q.only.includes(v)) continue;
      if (!cells.has(v)) cells.set(v, new Map());
      cells.get(v).set(s, (cells.get(v).get(s) || 0) + 1);
    }
  }
  if (q.only) for (const v of q.only) if (!cells.has(v)) cells.set(v, new Map());
  for (const [k, g] of cells) cells.set(k, new Map([...base].map(([s, n]) => [s, [n, g.get(s) || 0]])));
  const res = { kind: 'rate', unit: maps ? 'maps' : 'team line-ups', pick: true };
  return finishGroups(res, cells.keys(), k => summarise(cells.get(k), 'rate'), cells, q);
}

// Best-of-3 and best-of-5 questions: winning the series after winning or losing map 1.
function seriesRows(db, q) {
  const w = q.where || {}, groups = new Map();
  let dropped = 0;
  db.d.series.forEach((s, id) => {
    const e = db.d.events[s[0]];
    if (!s[5] || s[4] !== q.format || w.regions && !w.regions.includes(e[1]) || w.tiers && !w.tiers.includes(e[2])
      || w.events && !w.events.includes(s[0]) || w.dates && !inRange(s[1], w.dates)) return;
    const need = q.format === 'best-of-5' ? 3 : 2, wins = [0, 1].map(t => [...s[5]].filter(c => +c === t).length);
    if (Math.max(...wins) !== need) return;
    if (q.outcome === 'distance') { groups.set(id, [1, +(s[5].length === 2 * need - 1)]); return; }
    const rows = [0, 1].filter(t => (!w.teams || w.teams.includes(s[2 + t])) && (!w.opps || w.opps.includes(s[3 - t]))
      && (w.map1 === undefined || +(+s[5][0] === t) === w.map1));
    if (rows.length === 2) { dropped++; return; }
    if (rows.length) { groups.set(id, [1, +((wins[rows[0]] === need) !== !!q.invert)]); }
  });
  return { kind: 'rate', unit: 'series', ...summarise(groups, 'rate'), dropped };
}

// Player questions. per: rounds, maps or deaths.
const PLAYER = { kills: 6, deaths: 7, assists: 8, first: 9 };
function players(db, q) {
  const w = q.where || {}, okMap = mapTest(db, { ...w, agents: undefined }), agents = (w.agents || []).map(a => db.d.agents.indexOf(a));
  const cells = new Map(), rounds = new Map(), seen = new Set(), by = q.by === 'player';
  for (const p of db.d.player_rows) {
    if (w.players && !w.players.includes(p[2]) || agents.length && !agents.includes(p[3]) || w.side !== undefined && p[4] !== w.side) continue;
    if (!okMap(p[0], p[1])) continue;
    const k = by || q.compare ? p[2] : '', s = db.d.maps[p[0]][0];
    if (!cells.has(k)) { cells.set(k, new Map()); rounds.set(k, 0); }
    const g = cells.get(k), v = g.get(s) || [0, 0], fresh = !seen.has(p[0] + ':' + p[2]);
    seen.add(p[0] + ':' + p[2]);
    rounds.set(k, rounds.get(k) + p[5]);
    if (q.outcome === 'mapwin') { if (fresh) { v[0]++; v[1] += +(db.m.mapwin[2 * p[0] + p[1]] === +!q.invert); } } else {
      v[0] += q.per === 'rounds' ? p[5] : q.per === 'deaths' ? p[7] : +fresh;
      v[1] += p[PLAYER[q.outcome]];
    }
    g.set(s, v);
  }
  const kind = q.outcome === 'mapwin' ? 'rate' : 'mean';
  const one = k => {
    const o = summarise(cells.get(k) || new Map(), kind);
    if (kind === 'mean') o.small = o.series < MIN_SERIES || rounds.get(k) < 500 || Math.max(o.value - o.lo, o.hi - o.value) > 0.2 * o.value;
    return { ...o, rounds: rounds.get(k) || 0 };
  };
  const res = { kind, unit: kind === 'rate' ? 'maps' : 'rounds', player: true };
  if (by || q.compare) return finishGroups(res, cells.keys(), one, cells, q);
  return { ...res, ...one('') };
}

const api = { load, run, summarise, difference, tq, NONE, MAX_MARGIN, MIN_SERIES };
if (typeof module !== 'undefined') module.exports = api; else root.Ask = Object.assign(root.Ask || {}, api);
})(typeof self !== 'undefined' ? self : this);

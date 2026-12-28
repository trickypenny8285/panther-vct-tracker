// Puts a question through parse.js and engine.js and words the result. Every figure comes with its
// likely range and the number of rounds or maps behind it, and with how the question was read.
(function (root) {
'use strict';
const node = typeof module !== 'undefined';
const { run, MIN_SERIES } = node ? require('./engine.js') : root.Ask;
const { parse, list } = node ? require('./parse.js') : root.Ask;

const pct = v => `${(100 * v).toFixed(1)}%`;
const num = n => n.toLocaleString('en-US');
const MONTHS = 'January,February,March,April,May,June,July,August,September,October,November,December'.split(',');

// ---------- how the question was read ----------
function context(d, w) {
  const c = [];
  if (w.maps) c.push(`on ${list(w.maps)}`);
  if (w.eventName) c.push(`at ${w.eventName}`);
  if (w.regions) c.push(w.regions[0] === 'International' ? 'at international events' : `in ${list(w.regions)}`);
  if (w.tiers) c.push(`in ${list(w.tiers)}${/Tier/.test(w.tiers[0]) ? ' matches' : ''}`);
  if (w.patches) c.push(`on patch ${list(w.patches)}`);
  if (w.dates) { const [a, b] = w.dates.map(x => MONTHS[+x.slice(5, 7) - 1]); c.push(!b ? `since ${a}` : !a ? `before ${b}` : `in ${a}`); }
  return c;
}
const teamNames = (d, ids) => [...new Set(ids.map(i => d.teams[i][0]))];
function subject(d, q) {
  const w = q.where || {}, r = w.r || {};
  let s = w.teams && q.by !== 'team' ? teamNames(d, w.teams).join(' or ') : r.side === 0 ? 'attackers' : r.side === 1 ? 'defenders' : 'teams';
  if (w.teams && q.by !== 'team' && r.side !== undefined) s += r.side ? ' on defense' : ' on attack';
  if (w.comp) s += ` playing ${list(w.comp)}`;
  if (w.agents) s += ` with ${list(w.agents)}`;
  if (w.noAgents) s += ` without ${list(w.noAgents)}`;
  if (w.oppAgents) s += ` against ${list(w.oppAgents)}`;
  if (w.opps) s += ` against ${teamNames(d, w.opps).join(' or ')}`;
  return s;
}
function conditions(q) {
  const { r = {}, m = {} } = q.where || {}, c = [], did = v => v ? 'won' : 'lost';
  if (r.results) {
    const e = Object.entries(r.results), add = r.half === 2 ? 12 : 0, same = e.every(x => x[1] === e[0][1]);
    const name = n => +n === 1 ? r.half === 1 ? 'the first pistol' : r.half === 2 ? 'the second pistol' : 'the pistol' : `round ${+n + add}`;
    c.push(same ? `had ${did(e[0][1])} ${list(e.map(x => name(x[0])))}` : `had ${list(e.map(([n, v]) => `${did(v)} ${name(n)}`))}`);
  } else if (r.inHalf && r.inHalf[1] === 1 && r.win !== undefined) c.push(`${did(r.win)} ${r.half === 1 ? 'the first pistol' : r.half === 2 ? 'the second pistol' : 'a pistol'}`);
  else if (r.win !== undefined) c.push(`${did(r.win)} a round${r.us ? ` with ${r.us[0] === r.us[1] ? r.us[0] || 'nobody' : r.us[0] ? `${r.us[0]} or more` : `${r.us[1]} or fewer`} alive` : ''}`);
  if (r.first !== undefined) c.push(r.first ? 'got the opening kill' : 'gave up the opening kill');
  if (r.plant !== undefined) c.push(r.side === 1 ? r.plant ? 'had the spike planted against them' : "didn't let the spike be planted" : r.plant ? 'planted' : "didn't plant");
  if (r.pistol !== undefined) c.push(`had ${did(r.pistol)} that half's pistol`);
  if (r.prev !== undefined) c.push(`had ${did(r.prev)} the round before`);
  if (r.streak) c.push(r.streak[0] > 0 ? `had won at least ${r.streak[0]} in a row` : `had lost at least ${-r.streak[1]} in a row`);
  if (r.score) c.push(`were at ${r.score.join('-')}${r.score[0] > r.score[1] ? ' up' : r.score[0] < r.score[1] ? ' down' : ''}`);
  if (m.pistols !== undefined) c.push(['lost both pistols', 'won exactly one pistol', 'won both pistols'][m.pistols]);
  if (m.p1 !== undefined) c.push(`had ${did(m.p1)} the first pistol`);
  if (m.firstSide !== undefined) c.push(`started on ${m.firstSide ? 'defense' : 'attack'}`);
  if (m.half) c.push(`were ${m.half.join('-')} ${m.half[0] > m.half[1] ? 'up' : m.half[0] < m.half[1] ? 'down' : 'level'} at half-time`);
  if (m.halfLead) c.push(m.halfLead[0] > 0 ? 'led at half-time' : 'were behind at half-time');
  if (m.ot !== undefined) c.push('went to overtime');
  if ((q.where || {}).map1 !== undefined) c.push(`${did(q.where.map1)} map 1`);
  return c;
}
function roundsNamed(q) {
  const r = (q.where || {}).r || {};
  if (q.outcome === 'win' && r.inHalf && r.inHalf[0] === r.inHalf[1]) {
    const n = r.inHalf[0];
    if (n === 1) return r.half === 1 ? 'the first pistol' : r.half === 2 ? 'the second pistol' : 'the pistol';
    return r.half ? `round ${n + (r.half === 2 ? 12 : 0)}` : `round ${n} of the half`;
  }
  return 'the round';
}
function where2(q) {
  const r = (q.where || {}).r || {}, c = [];
  if (r.round) c.push(r.round[0] === r.round[1] ? `in round ${r.round[0]}` : `in rounds ${r.round.join(' to ')}`);
  if (r.inHalf && (r.inHalf[1] === 12 || q.outcome !== 'win' && r.win === undefined && !r.results)) c.push(r.inHalf[1] === 1 ? 'in pistol rounds' : `in rounds ${r.inHalf.join(' to ')} of the half`);
  if (r.half === 3) c.push('in overtime'); else if (r.half && !r.inHalf) c.push(`in the ${r.half === 1 ? 'first' : 'second'} half`);
  return c;
}
const VERB = {
  win: (q, no) => `${no ? 'lost' : 'won'} ${roundsNamed(q)}`, next: (q, no) => `${no ? 'lost' : 'won'} the next round`,
  halfwin: (q, no) => `${no ? 'lost' : 'won'} ${q.unit === 'map' ? 'the first' : 'that'} half`, mapwin: (q, no) => `${no ? 'lost' : 'won'} the map`,
  first: (q, no) => no ? 'gave up the opening kill' : 'got the opening kill', plant: (q, no) => q.where.r.side === 1 ? no ? 'stopped the plant' : 'had the spike planted against them' : no ? "didn't plant" : 'planted',
  defuse: () => 'defused the spike', explode: () => 'won with the spike going off', time: () => 'won as time ran out',
  elimwin: () => 'won by killing the whole team', flawless: () => 'won without losing a player', bothpistols: () => 'won both pistols', nopistols: () => 'lost both pistols',
};
const ROUND_IS = { plant: 'the spike was planted', elim: 'the round ended with one team wiped out', anyflawless: 'the winners lost nobody' };
const upper = s => s[0].toUpperCase() + s.slice(1);

function sentence(d, q, value) {
  const ctx = context(d, q.where || {}), who = subject(d, q), cond = conditions(q), rows = where2(q);
  const that = cond.length ? `${/^(teams|attackers|defenders)$/.test(who) ? ' that ' : ', when they '}${list(cond)}` : '';
  const comma = that.startsWith(',') ? ',' : '', tail = [...rows, ...ctx].join(', ');
  const end = tail ? ` ${tail}` : '';
  if (q.unit === 'series') {
    const f = q.format.replace(/-/g, ' ');
    if (q.outcome === 'distance') return `${value} of ${f} series went to the last map${end}.`;
    return `${upper(who)}${that}${comma} ${q.invert ? 'lost' : 'won'} ${value} of ${f} series${end}.`;
  }
  if (q.outcome === 'rounds') return `Maps lasted ${value} rounds on average${q.where.teams ? ` for ${who}` : ''}${end}.`;
  if (q.outcome === 'ot') return `${value} of maps${q.where.teams ? ` played by ${who}` : ''}${cond.length ? ` where teams ${list(cond)}` : ''} went to overtime${end}.`;
  if (q.outcome === 'score') return `${value} of maps${q.where.teams ? ` played by ${who}` : ''} ended ${q.score.join('-')}${end}.`;
  if (q.outcome === 'onesided') return `One team won both pistols in ${value} of maps${end}.`;
  if (q.outcome === 'elim' || q.outcome === 'anyflawless') return `In ${value} of rounds${end}, ${ROUND_IS[q.outcome]}.`;
  if (q.outcome === 'rest') return `${upper(who)}${that}${comma} ${q.invert ? 'lost' : 'won'} ${value} of the remaining rounds in that half${end}.`;
  return `${upper(who)}${that}${comma} ${VERB[q.outcome](q, q.invert)} ${value} of the time${end}.`;
}

// ---------- the answer ----------
const UNIT1 = { rounds: 'round', maps: 'map', halves: 'half', series: 'series', 'team line-ups': 'team line-up' };
const count = (n, unit) => `${num(n)} ${n === 1 ? UNIT1[unit] || unit : unit}`;
const PLAYER_STAT = { kills: 'kills', deaths: 'deaths', assists: 'assists', first: 'opening kills' };
const PER = { rounds: 'per round', maps: 'per map', deaths: 'per death' };

function answerOne(db, q) {
  const { d } = db, res = run(db, q), notes = [], w = q.where || {};
  const mean = res.kind === 'mean', digits = q.per === 'maps' || q.outcome === 'rounds' ? 1 : 2;
  const show = v => mean ? v.toFixed(digits) : pct(v);
  const sample = g => g.rounds !== undefined && mean ? count(g.rounds, 'rounds') : count(g.n, res.unit);
  const label = k => q.unit === 'player' ? d.players[k] : q.by === 'team' ? d.teams[k][0] : q.by === 'side' ? ['Attack', 'Defense'][k] : q.by === 'round' ? `Round ${k}`
    : q.by === 'month' ? MONTHS[+k.slice(5) - 1] : q.by === 'patch' ? `Patch ${k}` : String(k);
  const out = { notes, sample: '', small: false };
  const twice = [...(w.teams || []), ...(w.opps || [])].length > 1 && teamNames(d, [...(w.teams || []), ...(w.opps || [])]).find(n => d.teams.filter((t, i) => t[0] === n && [...(w.teams || []), ...(w.opps || [])].includes(i)).length > 1);
  if (twice) notes.push(`GRID lists two line-ups under the name ${twice}. They are counted together.`);

  if (q.count) {
    Object.assign(out, { value: num(res.n), exact: true, count: true, series: res.series });
    out.text = `${count(res.n, q.unit === 'round' ? 'rounds' : 'maps')}${w.teams ? ` played by ${subject(d, q)}` : ''}${context(d, w).length ? ` ${context(d, w).join(', ')}` : ''} in this data.`;
    notes.push('This counts the matches GRID recorded with a complete result, which is most but not all of them.');
    return out;
  }
  if (w.agents && q.unit !== 'player' || w.noAgents || w.oppAgents || w.comp || (q.by === 'agent' || q.by === 'comp') && !res.pick) notes.push("Don't choose agents from this. When the strongest agent edges of 2026 were checked on new matches, none held up.");
  if ((w.teams || q.by === 'team') && !w.opps && ['win', 'mapwin'].includes(q.outcome)) notes.push("This isn't adjusted for how strong the opponents were.");

  if (res.groups) {
    const what = q.unit === 'player' ? playerWords(d, q, '') : res.pick ? `Pick rate by ${{ comp: 'comp', map: 'map', agent: 'agent' }[q.by]}${context(d, w).length ? ` ${context(d, w).join(', ')}` : ''}${w.teams ? ` for ${subject(d, q)}` : ''}`
      : sentence(d, q, 'x').replace(/ x (?:of the time|(?=of))/, ' ').replace(/^x of /, 'Share of ').replace(/ {2,}/g, ' ').trim().replace(/ ?\.$/, '');
    out.text = `${what}${res.pick || q.unit === 'player' ? '' : `, by ${{ halfscore: 'half-time score' }[q.by] || q.by}`}.`;
    if (res.allMirrored) return fifty(out);
    out.rows = res.groups.map(g => ({ label: label(g.key), value: show(g.value), lo: show(g.lo), hi: show(g.hi), sample: sample(g), v: [g.value, g.lo, g.hi], n: g.n }));
    out.mean = mean;
    if (!out.rows.length) { out.small = true; out.text = 'Too few matches to give a figure for any of these.'; return out; }
    if (res.pick && out.rows.length === 1 && (q.only || []).length === 1) {
      const g = res.groups[0], ctx = context(d, w).join(', '), n = label(g.key);
      return Object.assign(out, { rows: undefined, value: show(g.value), lo: show(g.lo), hi: show(g.hi), v: [g.value, g.lo, g.hi], sample: sample(g), series: g.series, n: g.n, y: g.y,
        text: q.by === 'map' ? `${show(g.value)} of maps were played on ${n}${ctx ? ` ${ctx}` : ''}.` : `${w.teams ? subject(d, q) : 'Teams'} picked ${n} in ${show(g.value)} of maps${ctx ? ` ${ctx}` : ''}.` });
    }
    const top = out.rows.find((r, i) => res.groups[i].key === res.best), other = out.rows.find(r => r !== top), word = q.order === 'low' ? 'lowest' : 'highest';
    if (out.rows.length === 2 && res.diff) {
      const f = v => mean ? Math.abs(v).toFixed(2) : `${(100 * Math.abs(v)).toFixed(1)} points`;
      out.verdict = res.diff.clear ? `${top.label} is ${q.order === 'low' ? 'lower' : 'higher'} by ${f(res.diff.value)} (likely ${range(res.diff, f)}).`
        : `The gap of ${f(res.diff.value)} between ${top.label} and ${other.label} could be luck.`;
    } else if (out.rows.length > 1) {
      const ties = res.ties.map(label);
      out.verdict = !ties.length ? `${top.label} is clearly the ${word}.` : ties.length === out.rows.length - 1 ? `${top.label} is ${word} here, but the gaps to all ${ties.length} others could be luck.`
        : `${top.label} is ${word}, but its gap to ${ties.length > 4 ? `${ties.length} others` : list(ties)} could be luck.`;
    }
    if (res.tooSmall) {
      const seen = new Set(res.groups.map(g => String(g.key))), missing = (q.only || (q.compare ? w.players : [])).filter(k => !seen.has(String(k))).map(label);
      notes.push(missing.length ? `Too few matches to give a figure for ${list([...new Set(missing)])}.` : `Left out for having too few matches: ${num(res.tooSmall)} other${res.tooSmall === 1 ? '' : 's'}.`);
    }
    return out;
  }

  const thing = q.unit === 'player' ? v => playerWords(d, q, v) + '.' : v => sentence(d, q, v);
  if (!res.n && res.dropped) return fifty(out);
  if (!res.n) { out.small = true; out.text = 'No match in this data fits that.'; return out; }
  if (res.small) {
    out.small = true;
    out.text = 'Too few matches to give a figure.';
    out.detail = `I read it as: ${thing('…').replace('… of the time', 'how often').replace(/\.$/, '')}.`;
    out.gives = `That gives ${from({ sample: sample(res), series: res.series })}.`;
    out.rule = `I only show a figure when it is likely right to within ${mean ? q.unit === 'player' ? 'a fifth of its size' : 'about 15%' : '10 points'} and comes from at least ${MIN_SERIES} series.`;
    return out;
  }
  Object.assign(out, { value: show(res.value), lo: show(res.lo), hi: show(res.hi), v: [res.value, res.lo, res.hi], mean, text: thing(show(res.value)), sample: sample(res), series: res.series, n: res.n, y: res.y });
  if (q.number) out.extra = `That is ${num(res.y)} of ${num(res.n)} maps.`;
  if (res.dropped) notes.push(`${count(res.dropped, res.unit)} where both teams fit the description ${res.dropped === 1 ? 'is' : 'are'} left out, because one of them always wins.`);
  return out;
}
const range = (r, f) => { const [a, b] = [Math.abs(r.lo), Math.abs(r.hi)].sort((x, y) => x - y); return `${f(a)} to ${f(b)}`; };
function fifty(out) {
  out.value = '50%'; out.exact = true;
  out.text = 'Exactly 50%, and it always will be: both teams fit that description, and one of them wins.';
  out.notes.length = 0;
  out.notes.push('Add what makes the two teams different, such as a side, a team, or "after losing pistol".');
  return out;
}
function playerWords(d, q, value) {
  const w = q.where || {}, side = w.side === undefined ? '' : w.side ? ' on defense' : ' on attack';
  const who = w.players && !q.compare ? d.players[w.players[0]] : '', ag = w.agents ? ` on ${list(w.agents)}` : '';
  const ctx = [w.teams ? `for ${teamNames(d, w.teams).join(' or ')}` : '', w.opps ? `against ${teamNames(d, w.opps).join(' or ')}` : '', ...context(d, w)].filter(Boolean).join(', ');
  const stat = q.outcome === 'mapwin' ? q.invert ? 'maps lost' : 'maps won' : `${upper(PLAYER_STAT[q.outcome])} ${PER[q.per]}`;
  if (!who) return `${upper(stat)}${ag}${side}${ctx ? ` ${ctx}` : ''}`;
  if (q.outcome === 'mapwin') return `${who} ${q.invert ? 'lost' : 'won'} ${value} of maps${ag}${side}${ctx ? ` ${ctx}` : ''}`;
  return `${who} averaged ${value} ${PLAYER_STAT[q.outcome]} ${PER[q.per]}${ag}${side}${ctx ? ` ${ctx}` : ''}`;
}

function ask(db, voc, text) {
  const p = parse(text, voc);
  if (!p.ok) return p;
  return { ok: true, queries: p.queries, answers: p.queries.map(q => answerOne(db, q)) };
}

const from = x => / series$/.test(x.sample) ? x.sample : `${x.sample} from ${num(x.series)} series`;

// Plain text, for the command line.
function asText(a) {
  if (!a.ok) return `${{ cant: "The data can't answer that.", notbuilt: 'Not on this page yet.', unclear: "I'm not sure what you mean." }[a.kind]} ${a.message}`;
  return a.answers.map(x => [x.text, [x.detail, x.gives, x.rule].filter(Boolean).join(' '), x.lo && `Likely range ${x.lo} to ${x.hi}. ${from(x)}.`, x.extra,
    ...(x.rows || []).slice(0, 15).map(r => `  ${r.label}: ${r.value} (${r.lo} to ${r.hi}; ${r.sample})`), x.rows && x.rows.length > 15 && `  and ${x.rows.length - 15} more`, x.verdict, ...x.notes].filter(Boolean).join('\n')).join('\n\n');
}

const api = { from, ask, answerOne, asText, sentence };
if (node) module.exports = api; else root.Ask = Object.assign(root.Ask, api);
})(typeof self !== 'undefined' ? self : this);

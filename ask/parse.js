// Turns a plain-English question into queries for engine.js, or says why it can't.
// The one rule that matters: every word must be understood. If any word is left over, there is no
// answer, because a skipped word is how a tool like this gives the right number for the wrong question.
(function (root) {
'use strict';
const MAPS = ['Abyss', 'Ascent', 'Bind', 'Breeze', 'Corrode', 'Fracture', 'Haven', 'Lotus', 'Pearl', 'Plummet', 'Split', 'Summit', 'Sunset'];
const plain = s => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/ı/g, 'i').toLowerCase();
const esc = s => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

function normalise(text) {
  let s = plain(text).replace(/[‘’`]/g, "'").replace(/[–—−]/g, '-').replace(/kay ?[/-] ?o\b/g, 'kayo');
  s = s.replace(/\bwhats\b/g, 'what is').replace(/\bwhos\b/g, 'who is').replace(/\b(can)'?t\b/g, 'can not').replace(/\bwon'?t\b/g, 'will not')
    .replace(/\b(do|does|did|is|are|was|were|has|have|would|should|could)n'?t\b/g, '$1 not').replace(/\b(what|who|how|that|it|where)'s\b/g, '$1 is')
    .replace(/'(re|ve|ll|d)\b/g, ' ').replace(/'s\b/g, ' ').replace(/s'(?=\s|$)/g, 's').replace(/%/g, ' percent ').replace(/per cent/g, 'percent');
  s = s.replace(/(\d+) ?(?:-|:|to) ?(\d+)(?=\D|$)/g, '$1~$2').replace(/(\d) ?(?:v|vs|on|versus) ?(\d)\b/g, '$1v$2');
  s = s.replace(/[?!"()[\]]/g, ' ').replace(/[,;:]/g, ' , ').replace(/\.(?!\d)/g, ' ').replace(/[-/]/g, ' ').replace(/~/g, '-');
  s = s.replace(/\bat least (\w+)/g, '$1 or more').replace(/\bat most (\w+)/g, '$1 or fewer');
  const words = { two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10, eleven: 11, twelve: 12 };
  s = s.replace(/\b(two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\b/g, w => words[w]).replace(/\b(best of [35]|bo[35])s\b/g, '$1').replace(/\b(round|map|tier) one\b/g, '$1 1').replace(/\bone (round|player|survivor|person|alive)\b/g, '1 $1');
  s = s.replace(/\b(?:one|1|the same) team\b/g, 'a team');
  return ` ${s.replace(/\s+/g, ' ').trim()} `;
}

// ---------- what the data can't answer ----------
const CANT = [
  [/\b(bet|bets|betting|wager\w*|parlay\w*|gambl\w*|bookmaker\w*|sportsbook\w*|prizepicks|fantasy|moneyline)\b/, "GRID gives this data on the condition that it isn't used for betting, so I won't answer that."],
  [/\b(will|going to|gonna|predict\w*|forecast\w*|next (?:year|season|event|match)|2027|2028)\b/, "This only describes matches already played in 2026. It can't predict one."],
  [/\b(eco|ecos|econ\w*|full ?buys?|semi ?buys?|half ?buys?|force|forces|forced|forcing|force ?buys?|buys?|buying|bought|bonus|money|credits?|loadouts?|thrift\w*|light armor|heavy armor|shields?|save|saves|saved|saving)\b/, "Money and buys aren't in GRID's records of past matches, so buys, saves and force rounds can't be answered."],
  [/\b(ult|ults|ulted|ulting|ultimates?)\b/, 'Ults aren\'t in GRID\'s records of past matches. Only 41 have been recorded live so far, far too few for a figure.'],
  [/\b(abilit\w+|util|utility|smokes?|flash\w*|mollys?|molotovs?|drones?|darts?|walls?|lineups?)\b(?! \d)/, "Ability use isn't in GRID's records."],
  [/\b([abc] ?(?:site|main|long|short|link|lobby)|(?:on|to|at|onto|hit|hitting) [bc]\b|sites?|mid|rotat\w+|positions?|heaven|callouts?)\b/, "Where things happen on the map isn't in GRID's records, so sites and positions can't be answered."],
  [/\b(trade|trades|traded|trading|kast)\b/, "GRID's records don't say when each kill happened, so trades can't be counted."],
  [/\b(clutch\w*|1v[1-5])\b/, "GRID's records don't say when each kill happened, so clutches can't be counted."],
  [/\b(?:5v[1235]|4v[1-4]|3v[1-5]|2v[1-5])\b/, "GRID's records only show who got the opening kill. That gives 5v4 and 4v5, and no other player count during the round."],
  [/\b(first deaths?|die first|dies first|dying first|died first)\b/, "GRID's records name the player who gets the opening kill, and not the player who dies to it."],
  [/\b(seconds?(?! (?:half|pistol|map|round))|minutes?|early in the round|late in the round|how fast|quickly|retake time|plant time|when in the round)\b/, "Timing inside a round isn't something this can answer."],
  [/\b(headshots?|hs|adr|acs|damage|rating|accuracy)\b/, "This doesn't answer damage, headshot or rating questions, because GRID doesn't say how it counts them and I couldn't confirm the figures."],
  [/\b(ranked|radiant|immortal|ascendant|diamond|platinum|solo ?queue|my|mine|our|fiu|panthers?|college|collegiate|necc|ecac|premier)\b/, 'This covers professional matches only, so nothing here is about ranked, college or your own games.'],
  [/\b(201\d|202[0-5]|last year|all time|ever|career|history|historically|last season|previous season)\b/, 'This covers 2026 only.'],
  [/\b(league of legends|lol|cs2?|csgo|counter ?strike|overwatch|rocket league)\b/, 'This covers VALORANT only.'],
  [/\b(why|because|reasons?|caused?|causes|explain)\b/, "The data can show how often something happens, and not why. Ask it as \"how often\"."],
  [/\b(icebox)\b/, 'No map on Icebox was played in the 2026 matches GRID recorded.'],
  [/\b(coach\w*|igls?|captain\w*|age|nationality|salary|prize|viewers?\w*|crosshairs?|sens|sensitivity|settings|dpi|height|girlfriend|roster|transfer\w*)\b/, "That isn't in GRID's match records."],
  [/\b(timeouts?|tactical pause|pauses?|comms?|tilt\w*|nerv\w+)\b/, "That isn't in GRID's match records."],
];
const NOT_BUILT = [
  [/\borbs?\b/, 'orb pickups'], [/\b(operators?|ops?|awp|vandals?|phantoms?|sheriffs?|spectres?|marshals?|outlaws?|guns?|rifles?|weapons?|knife|odins?|judges?)\b/, 'weapon kills'],
  [/\b(duelists?|initiators?|controllers?|(?:an?|the|no|double|1|2|without|with|extra|second) sentinels?|sentinels? (?:agents?|players?)|smokers?)\b/, 'agent roles'], [/\b(map point|match point|series point)\b/, 'map point'],
  [/\b(how long|duration|length)\b/, 'length in minutes'], [/\b(4k|5k|3k|aces?|multi ?kills?)\b/, 'multi-kills'],
];

// ---------- words that carry no meaning of their own ----------
const STOP = new Set(`a an the of in on at to for from by with is are was were be been being do does did it its they them their there this that these those
  i me we you your he she his her how what which who whose when if once then after following given while where as and so but per each every all any last lasts
  often much many likely percent percentage pct rate rates odds chance chances probability likelihood frequency frequently usually typically generally actually really
  average averages averaged mean team teams side sides player players match matches game games round rounds map maps play plays played playing pro pros professional professionals valorant val vct
  can could would should have has had having get gets getting got go goes going went tell show give find look about just only please hey jarvis ok okay
  happen happens happened end ends ended ending stat stats statistic statistics number numbers data total overall general time times 2026 year season so far same
  still ever tend tends manage manages able actual , § one's into out during within through current currently`.split(/\s+/));

const TEAM_NICK = {
  sen: 'Sentinels', prx: 'Paper Rex', edg: 'EDward Gaming', fnc: 'Fnatic', th: 'Team Heretics', heretics: 'Team Heretics', tl: 'Team Liquid', liquid: 'Team Liquid', '100t': '100 Thieves',
  thieves: '100 Thieves', c9: 'Cloud9', 'cloud 9': 'Cloud9', eg: 'Evil Geniuses', geng: 'Gen.G', 'gen g': 'Gen.G', drx: 'Kiwoom DRX', dfm: 'DetonatioN FocusMe', rrq: 'Rex Regum Qeon', zeta: 'ZETA DIVISION',
  kc: 'Karmine Corp', vit: 'Team Vitality', vitality: 'Team Vitality', blg: 'Bilibili Gaming', te: 'Trace Esports', fpx: 'FunPlus Phoenix', xlg: 'Xi Lai Gaming', jdg: 'JD GAMING', drg: 'DRAGON RANGER GAMING',
  lev: 'Leviatán Esports', leviatan: 'Leviatán Esports', kru: 'KRÜ Visa', g2: 'G2 Esports', m8: 'Gentle Mates', bbl: 'BBL Esports', fut: 'FUT Esports', nongshim: 'Nongshim RedForce', ns: 'Nongshim RedForce', gx: 'GIANTX', wol: 'WOLVES ESPORTS',
  natus: 'NAVI', 'natus vincere': 'NAVI', '9z': '9z Globant', tyloo: 'TYLOO GAMING', 'global esports': 'GLOBAL ESPORTS', dk: 'Dplus KIA', barca: 'Barça Esports', 'dplus': 'Dplus KIA', ge: 'GLOBAL ESPORTS',
};
const TEAM_HAZARD = new Set(['a team', 'for you', '30 attack', 'looking for home', 'global', 'all', 'elevate', 'reject', '555', 'crest', 'secret', 'visa', 'nova', 'rival', 'keep best', 'mix my miks', 'no org no problem', 'trace', 'fusion', 'division one', 'remo', 'blue', 'lft', 'champions']);

function vocabulary(d) {
  const teams = new Map(), put = (k, i, strong) => {
    if (!k || k.length < 2 || TEAM_HAZARD.has(k) || STOP.has(k)) return;
    if (!teams.has(k)) teams.set(k, { ids: new Set(), strong });
    const e = teams.get(k);
    if (strong && !e.strong) { e.ids.clear(); e.strong = true; }
    if (strong === e.strong) e.ids.add(i);
  };
  const tidy = s => normalise(s).trim();
  d.teams.forEach((names, i) => put(tidy(names[0]), i, true));
  d.teams.forEach((names, i) => names.slice(1).forEach(n => put(tidy(n), i, false)));
  d.teams.forEach((names, i) => {
    const short = tidy(names[0]).replace(/\b(e ?sports?|esport|espor|gaming|club|clan)\b/g, '').replace(/^team /, '').replace(/\s+/g, ' ').trim();
    if (short.length > 3 && !MAPS.some(m => m.toLowerCase() === short)) put(short, i, false);
  });
  for (const [nick, name] of Object.entries(TEAM_NICK)) d.teams.forEach((names, i) => { if (names[0] === name) { teams.delete(nick); } });
  for (const [nick, name] of Object.entries(TEAM_NICK)) d.teams.forEach((names, i) => { if (names[0] === name) put(nick, i, true); });
  const players = new Map();
  d.players.forEach((n, i) => { const k = tidy(n); if (!players.has(k)) players.set(k, []); players.get(k).push(i); });
  const agents = new Map(d.agents.map(a => [plain(a).replace('/', ''), a]));
  const patches = [...new Set(d.maps.map(m => m[2]))];
  return { teams, players, agents, patches, teamList: [...teams.keys()].sort((a, b) => b.length - a.length), d };
}

class Stop extends Error { constructor(kind, message) { super(message); this.kind = kind; } }
const cant = m => { throw new Stop('cant', m); }, unclear = m => { throw new Stop('unclear', m); }, notBuilt = m => { throw new Stop('notbuilt', m); };

const WIN = '(?:win|wins|winning|won|take|takes|taking|took)', LOSE = '(?:lose|loses|losing|lost|drop|drops|dropping|dropped)';
const GET = '(?:get|gets|getting|got|take|takes|taking|took|have|has|having|had|secure|secures|securing|secured|win|wins|winning|won|find|finds|finding|found|land|lands|landing|landed)';
const GIVE = `(?:${LOSE}|give up|gives up|giving up|gave up|concede|concedes|conceding|conceded|allow|allows|allowing|allowed)`;
const FB = '(?:first bloods?|first kills?|first picks?|opening kills?|opening duels?|opening picks?|entry kills?|fbs?)';
const NO = '(?:not|never|can not|fail to|fails to|failing to|failed to)';
const RATE = '(?:rates?|percentage|percent|pct|chances?|odds|probability|conversion)';

// Each entry: pattern and what it means. Longer and more exact patterns come first.
const EVENTS = [
  // pistols
  [`${WIN} (?:both|the 2|2) (?:of the |of their |the )?pistols?(?: rounds?)?`, () => ({ k: 'pistols', v: 2 })],
  [`${LOSE} (?:both|the 2|2) (?:of the |of their |the )?pistols?(?: rounds?)?`, () => ({ k: 'pistols', v: 0 })],
  [`(?:split|splits|splitting|${WIN} 1 of) (?:the |both )?pistols?(?: rounds?)?|${WIN} (?:only |just |exactly )?(?:1|one) pistol(?: rounds?)?`, () => ({ k: 'pistols', v: 1 })],
  [`(${WIN}|${LOSE}) (?:the )?(?:pistols?(?: rounds?)?|round 1) (?:and|then) (?:the )?(?:round 2|second round|2nd round|next round)`, m => ({ k: 'results', v: { 1: +isWin(m[1]), 2: +isWin(m[1]) }, pistol: true })],
  [`(${WIN}|${LOSE}) (?:the |a |their |an )?(?:(first|second|1st|2nd|opening|other)(?: half)? )?pistols?(?: rounds?)?`, m => ({ k: 'pistol', v: +isWin(m[1]), half: which(m[2]) })],
  ['(?:(first|second|1st|2nd)(?: half)? )?pistol (winners?|losers?|wins?(?! (?:rate|percent|pct|chance|odds|probab))|loss|losses|victory|victories)', m => ({ k: 'pistol', v: +/^(w|v)/.test(m[2]), half: which(m[1]), noun: /er/.test(m[2]) })],
  // opening kill
  [`${NO} ${GET} (?:the |a |an )?${FB}|without (?:the |a |an |getting |getting the )?${FB}`, m => ({ k: 'first', v: 0, noun: /^without/.test(m[0]) })],
  [`${GIVE} (?:the |a |an )?${FB}`, () => ({ k: 'first', v: 0 })],
  [`(?:${GET} |with )(?:the |a |an |more |most |the most )?${FB}`, m => ({ k: 'first', v: 1, noun: /^with/.test(m[0]) })],
  [`(?:in |a |the |go up |go |going |goes |up |win |wins |winning |won |close |closing |convert |converting )*5v4s?(?: (?:advantages?|situations?|rounds?|conversions?))?`, m => { const also = /win|won|close|convert|conversion/.test(m[0]); return { k: 'first', v: 1, also, noun: !also }; }],
  [`(?:in |a |the |go down |go |going |goes |down |win |wins |winning |won )*4v5s?(?: (?:disadvantages?|situations?|rounds?))?`, m => { const also = /win|won/.test(m[0]); return { k: 'first', v: 0, also, noun: !also }; }],
  ['(?:with )?(?:a )?(?:man|player) advantage|(?:a )?(?:man|player) up|up (?:a|1) (?:man|player)', () => ({ k: 'first', v: 1 })],
  ['(?:with )?(?:a )?(?:man|player) disadvantage|(?:a )?(?:man|player) down|down (?:a|1) (?:man|player)', () => ({ k: 'first', v: 0 })],
  // rounds with a number
  [`(${WIN}|${LOSE}) (?:the )?first ([2-9]) rounds?`, m => ({ k: 'results', v: Object.fromEntries([...Array(+m[2])].map((_, i) => [i + 1, +isWin(m[1])])) })],
  [`(${WIN}|${LOSE}) (?:the )?(?:rounds? )?(\\d+) (?:and|&) (?:round )?(\\d+)(?: rounds)?`, m => ({ k: 'results', v: { [m[2]]: +isWin(m[1]), [m[3]]: +isWin(m[1]) } })],
  [`(${WIN}|${LOSE}) (?:in |on )?(?:the )?round (\\d+)`, m => ({ k: 'round', n: +m[2], v: +isWin(m[1]) })],
  [`(${WIN}|${LOSE}) (?:the )?(second|third|2nd|3rd|fourth|4th) round`, m => ({ k: 'round', n: { s: 2, 2: 2, t: 3, 3: 3, f: 4, 4: 4 }[m[2][0]], v: +isWin(m[1]) })],
  // streaks and the round before or after
  [`(${WIN}|${LOSE}) (?:the last |the previous |their last )?(\\d+) (?:or more )?(?:rounds? )?(?:in a row|straight(?: rounds)?|consecutive(?: rounds)?|rounds)`, m => ({ k: 'streak', v: +isWin(m[1]), n: +m[2] })],
  ['(?:on )?(?:a )?(\\d+) (?:round )?(win|winning|loss|losing|lose) streak', m => ({ k: 'streak', v: +isWin(m[2]), n: +m[1], noun: true })],
  [`(${WIN}|${LOSE}) (?:the |their |a )?(?:previous|last|prior|preceding) round|(?:a |the )?(win|loss) in the (?:previous|last) round`, m => ({ k: 'prev', v: +isWin(m[1] || m[2]) })],
  [`(${WIN}|${LOSE}) (?:the |their )?(?:next|following|very next) (?:round|1|one)|(${WIN}|${LOSE}) (?:the )?round (?:right )?after(?: that|(?= ,| $))`, m => ({ k: 'next', v: +isWin(m[1] || m[2]) })],
  // maps and series
  [`(${WIN}|${LOSE}) (?:on )?(?:the |their )?(?:map 1|first map|opening map|game 1|1st map)`, m => ({ k: 'map1', v: +isWin(m[1]) })],
  [`(${WIN}|${LOSE}) (?:the |a |their )?(?:whole |entire )?(?:series|best of [35]|bo[35])`, m => ({ k: 'series', v: +isWin(m[1]) })],
  ['(?:go|goes|going|get|gets|went|go all the way|reach|reaches) (?:to |the )*(?:distance|(?:a |the |game |map )*(?:3|5|third|3rd|fifth|5th|deciding|decider)(?: (?:maps?|games?))?)', () => ({ k: 'distance', v: 1 })],
  [`(${WIN}|${LOSE}) (?:the |their )?(first|second|1st|2nd) half`, m => ({ k: 'half', v: +isWin(m[1]), half: which(m[2]) })],
  [`(${WIN}|${LOSE}) (?:the |a |their |that |out the )?(?:rest of the )?half`, m => ({ k: 'halfwin', v: +isWin(m[1]) })],
  ['(?:a |the )?(leading|winning|trailing|losing) team at (?:the )?(?:half|halftime|half time)', m => ({ k: 'half', v: +/^(l.a|w)/.test(m[1]), half: 1, noun: true })],
  ['(?:are |is |be |being )?(?:lead|leads|leading|led|ahead|up|winning|win|with the lead|with a lead)(?: at)?(?: the)? (?:half|halftime|half time)', () => ({ k: 'half', v: 1, half: 1, noun: true })],
  ['(?:are |is |be |being )?(?:trail|trails|trailing|trailed|behind|down|losing|lose)(?: at)?(?: the)? (?:half|halftime|half time)', () => ({ k: 'half', v: 0, half: 1, noun: true })],
  ['(?:are |is |be |being |it is )?(?:tied|even|level|6-6)(?: at)?(?: the)? (?:half|halftime|half time)', () => ({ k: 'score', a: 6, b: 6, half: true, noun: true })],
  ['(come back|comes back|coming back|came back|comeback|comebacks|recover|recovers)(?: to win)?(?: (?:the |a )?(?:map|game|match))?(?: (?:from|at|after))?(?: (?:being |going )?(?:a |an |down |behind |trailing )*(\\d+)-(\\d+))?(?: (?:deficit|down|score ?line|score|half))?(?: (?:at|by) (?:the )?(?:half|halftime|half time))?',
    m => ({ k: 'comeback', s: m[2] ? [Math.min(m[2], m[3]), Math.max(m[2], m[3])] : null })],
  ['(?:end|ends|ended|finish|finishes|finished|be|is|are|were)? ?(?:in |at |with |with a |a )?13-(\\d+)(?: (?:score ?lines?|scores?|maps?|wins?|games?|finish))?', m => ({ k: 'final', s: [13, +m[1]] })],
  ['(?:are |is |be |being |go |goes |going |went |with a |at |when )?(up|ahead|leading|lead|leads|down|behind|trailing|trail|trails|losing|winning|tied|tied at)?(?: by)? ?(?:a |an )?(\\d+)-(\\d+)(?: (?:lead|deficit|up|down|score ?line|score))?(?: (?:at|by|after|in) (?:the )?(?:first )?(?:half|halftime|half time))?( half)?', m => score(m)],
  [`(?:start|starts|starting|started|begin|begins|beginning|began) (?:on |the map on |out on |as )?(?:the )?(attack|attackers?|attacking|defen[cs]e|defenders?|defending)(?: side)?(?: first)?|(attack|attacking|attacks|defen[cs]e|defending|defends?) (?:side )?first`, m => ({ k: 'firstSide', v: +/^d/.test(m[1] || m[2]), noun: true })],
  ['(?:go|goes|going|went|get|gets|end|ends|ended|end up|ending)(?: to| into| in)? (?:overtime|ot)|(?:overtime|ot) (?:rate|percentage|chance|frequency)', () => ({ k: 'ot', v: 1 })],
  [`(${WIN}|${LOSE}) (?:in |an? )?(?:overtime|ot)`, m => ({ k: 'winot', v: +isWin(m[1]) })],
  [`(${WIN}|${LOSE}) (?:the |a |that |their |out the )?(?:map|maps|game|games|match|matches)\\b(?! (?:win )?rate)`, m => ({ k: 'mapwin', v: +isWin(m[1]) })],
  ['map (?:win ?rates?|wr|win (?:percentage|percent|pct)|wins)', () => ({ k: 'mapwin', v: 1 })],
  // plant and how a round ends
  [`${NO} (?:get |getting )?(?:the |a )?(?:spike )?plant(?: down)?(?: (?:the )?(?:spike|bomb))?|without (?:getting )?(?:the |a )?(?:spike )?plant(?:ing)?(?: (?:the )?(?:spike|bomb))?|no plant`, m => ({ k: 'plant', v: 0, noun: /^(without|no )/.test(m[0]) })],
  ['(?:the )?(?:defen[cs]e|defenders|defending teams?) (?:retake|retakes|retaking)|retak(?:e|es|ing|en)(?: (?:win ?rate|success(?: rate)?|rate|percentage|percent|the site))?|(?:successful|successfully) retakes?', () => ({ k: 'retake', v: 1 })],
  [`post ?plants?(?: situations?| rounds?)?|(?:the )?(?:spike|bomb) (?:is |gets |goes |being |has been |was )?(?:planted|down)|(?:attackers?|attacking team|the attack|the attackers|the attacking team|the other team|the enemy|opponents?|they) (?:get |gets |got )?(?:the )?plant(?:s|ed)?(?: down)?(?: (?:the )?(?:spike|bomb))?(?! rate)`, m => ({ k: 'plant', v: 1, noun: /^(post|the spike|the bomb|spike|bomb)/.test(m[0]), other: /other team|enemy|opponents/.test(m[0]) })],
  [`(?:${GET} )?(?:the |a )?(?:spike |bomb )?plant(?:s|ed|ing)?(?: down)?(?: (?:the )?(?:spike|bomb))?`, () => ({ k: 'plant', v: 1 })],
  ['(?:end |ends |ended |ending |won |win |wins |decided |finish )?(?:in |with |by |on )?(?:a |the )?(?:spike |bomb )?defus(?:e|es|ed|ing|al)(?: (?:the )?(?:spike|bomb))?', () => ({ k: 'defuse', v: 1 })],
  ['(?:end |ends |ended |ending |won |win |wins |decided )?(?:in |with |by |on )?(?:a |an |the )?(?:spike |bomb )?(?:explo(?:de|des|ded|ding|sion|sions)|detonat(?:e|es|ed|ing|ion|ions)|goes off|go off|blow(?:s|ing)? up)', () => ({ k: 'explode', v: 1 })],
  ['(?:end |ends |ended |ending |won |win |wins |decided )?(?:in |with |by |on )?(?:the )?(?:time ?outs?|time(?: runs| running| run| ran)? out|time expir\\w+|(?:the )?clock(?: runs| running)? out|running out (?:of time|the clock)|run out of time)', () => ({ k: 'time', v: 1 })],
  ['(?:end |ends |ended |ending |won |win |wins |decided )?(?:in |with |by )?(?:an? )?(?:eliminat(?:ion|ions|ing)|killing everyone|wiping|team ?wipes?)', () => ({ k: 'elim', v: 1 })],
  ['(?:win |wins |won |is |are |end |ends |a )*flawless(?:ly)?(?: (?:rounds?|wins?))?', () => ({ k: 'flawless', v: 1 })],
  // survivors
  ['(?:with |having |keep |keeping |and )?(\\d)( or more| or fewer)?(?: players?| people| teammates| guys)? (?:still |left )?(?:alive|survivors?|surviving|survive|living)', m => ({ k: 'us', v: /more/.test(m[0]) ? [+m[1], 5] : /fewer/.test(m[0]) ? [0, +m[1]] : [+m[1], +m[1]], noun: true })],
  ['(?:with )?(?:nobody|no one|no survivors?|no players|zero(?: players)?)(?: left)?(?: alive| surviving)?', () => ({ k: 'us', v: [0, 0], noun: true })],
  // plain wins and losses come last
  ['(?:maps?|games?) (?:are |is |were |get |gets )?won', () => ({ k: 'mapwin', v: 1 })], ['rounds? (?:are |is |were |get |gets )?won', () => ({ k: 'win', v: 1, scope: 'round' })],
  [`(?:round )?(?:win ?rates?|wr|win (?:percentage|percent|pct|chances?|odds|probability)|winning (?:percentage|percent|chances?|odds))`, m => ({ k: 'win', v: 1, scope: /^round/.test(m[0]) ? 'round' : '' })],
  [`(${WIN}|${LOSE}) (the|a|an|that|their|more|most|the most|of)? ?(rounds?)`, m => ({ k: 'win', v: +isWin(m[1]), scope: 'round', noun: m[2] === 'a' || m[2] === 'an' })],
  [`(?:a |the )?(loss|losses|round loss|round win)\\b`, m => ({ k: 'win', v: +/win/.test(m[1]), scope: 'round', noun: true })],
  [`(?:${WIN}|winners?|successful|success|convert|converts|converting|conversion|beat|beats|beating|matter|matters|help|helps|important|what happens|good|close out)(?: (?:rate|out|it))?`, m => ({ k: 'win', v: 1, scope: '', vague: /matter|help|important|happens/.test(m[0]) })],
  [`${LOSE}`, () => ({ k: 'win', v: 0, scope: '' })],
];
function isWin(s) { return /^(w|t)/.test(s || ''); }
function which(s) { return !s || s === 'other' ? 0 : /^(first|1st|opening)/.test(s) ? 1 : 2; }
function score(m) {
  let [a, b] = [+m[2], +m[3]];
  const word = m[1] || (/deficit|down/.test(m[0]) ? 'down' : /lead|up/.test(m[0]) ? 'up' : '');
  if (/down|behind|trail|losing/.test(word)) [a, b] = [Math.min(a, b), Math.max(a, b)];
  if (/up|ahead|lead|winning/.test(word)) [a, b] = [Math.max(a, b), Math.min(a, b)];
  return { k: 'score', a, b, half: /half/.test(m[0]), noun: true };
}
const COMPILED = EVENTS.map(([p, f]) => [new RegExp(`(?<= )(?:${p})(?= )`, 'g'), f]);

function parse(text, voc) {
  try { return understand(text, voc); } catch (e) {
    if (e instanceof Stop) return { ok: false, kind: e.kind, message: e.message };
    throw e;
  }
}

function understand(text, voc) {
  const d = voc.d, w = {}, r = {}, ev = [];
  let s = normalise(text), by = null, order = null, only = null;
  if (s.trim().length < 3) unclear('Type a question, such as "attack win rate on Lotus".');
  const eat = (re, f) => { s = s.replace(re, (...a) => { const keep = f && f(a); return keep === false ? a[0] : typeof keep === 'string' ? keep : '§'; }); };
  const rx = p => new RegExp(`(?<= )(?:${p})(?= )`, 'g');

  // Names first, so that a team called "Team Secret" or an event called "Split 2" isn't read as something else.
  let named = [];
  const nameTeam = k => { const ids = [...voc.teams.get(k).ids];
    if (new Set(ids.map(i => d.teams[i][0])).size > 1) unclear(`"${k}" could be ${list(ids.map(i => d.teams[i][0]), 'or')}. Use the full name.`);
    return ids; };
  for (const k of voc.teamList) if (s.includes(` ${k} `)) eat(rx(`(?:(against|vs|versus|v|beat|beats|beating|over|facing|playing|play) )?(?:the )?${esc(k)}(?: against)?`), a => {
    const ids = nameTeam(k); named.push({ ids, at: a[a.length - 2], pre: a[1] || '' }); return `T${named.length - 1}`; });
  for (const [re, why] of CANT) if (re.test(s)) {
    const known = /2026/.test(s) && /201|202/.test(re.source);
    if (!known) cant(why);
  }
  eat(rx('(?:in |of |for |during )?(?:the )?2026(?: season| year)?|this (?:year|season)'));

  // where and when
  const events = (test, label) => { const ids = d.events.flatMap((e, i) => test(e[0]) ? [i] : []); if (!ids.length) cant(`No ${label} matches are in this data.`); w.events = w.events ? w.events.filter(i => ids.includes(i)) : ids; w.eventName = w.eventName ? `${w.eventName}, ${label}` : label; };
  if (/ pacific stage 1 | stage 1 pacific /.test(s.replace(/ vct /g, ' '))) cant("GRID's list doesn't have VCT Pacific Stage 1 2026, so there is no data for it.");
  eat(rx('(?:masters )?(santiago|london)'), a => events(e => plain(e).includes('masters ' + a[1]), 'Masters ' + cap(a[1])));
  eat(rx('masters'), () => events(e => /Masters - /.test(e), 'Masters'));
  eat(rx('champions(?: shanghai| 2026)?'), () => events(e => /^Champions - /.test(e), 'Champions'));
  eat(rx('game changers|gc'), () => { w.tiers = ['Game Changers']; });
  const tiers = new Set();
  eat(rx('challengers|tier 2|t2'), () => { tiers.add('Tier 2'); });
  eat(rx('tier 1|t1 (?:teams?|level|play|matches|events?)|vct (?=emea|americas|pacific|cn|china)|international events?'), a => { if (/international/.test(a[0])) w.regions = ['International']; else tiers.add('Tier 1'); });
  if (tiers.size > 1) { by = 'tier'; only = [...tiers]; } else if (tiers.size) w.tiers = [...tiers];
  eat(rx('(stage|split) (\\d)'), a => events(e => new RegExp(`${a[1]} ${a[2]}\\b`, 'i').test(e), `${cap(a[1])} ${a[2]}`));
  eat(rx('kickoff'), () => events(e => /kickoff/i.test(e), 'Kickoff'));
  if (w.events && !w.events.length) unclear('Ask about one event at a time.');
  const region = { emea: 'EMEA', europe: 'EMEA', european: 'EMEA', eu: 'EMEA', americas: 'Americas', pacific: 'Pacific', apac: 'Pacific', china: 'China', chinese: 'China', cn: 'China' };
  const regions = [];
  eat(rx(Object.keys(region).join('|')), a => { regions.push(region[a[0]]); });
  if (regions.length > 1) { by = 'region'; only = regions; } else if (regions.length) w.regions = regions;
  eat(rx('(?:on |in )?patch (\\d+\\.\\d+)'), a => { const p = a[1].replace(/\.(\d)$/, '.0$1'); if (!voc.patches.includes(p)) cant(`No matches on patch ${a[1]} are in this data. It has ${voc.patches.sort().join(', ')}.`); w.patches = [...(w.patches || []), p]; });
  if (w.patches && w.patches.length > 1) { if (by) unclear('That asks for two breakdowns at once. Ask for one.'); by = 'patch'; only = w.patches; delete w.patches; }
  const months = 'january|february|march|april|may|june|july|august|september|october|november|december'.split('|');
  eat(rx(`(?:in|during|since|before) (${months.join('|')})`), a => { const n = String(months.indexOf(a[1]) + 1).padStart(2, '0'), word = a[0].split(' ')[0]; if (w.dates) unclear('Ask about one month, or "since" or "before" a month.');
    w.dates = word === 'since' ? [`2026-${n}-01`, '9999'] : word === 'before' ? ['0000', `2026-${n}-00`] : [`2026-${n}-01`, `2026-${n}-31`]; });
  const maps = [];
  eat(rx('(?:split|splits|broken down|break down|breakdown) (?=by )'), () => ' ');
  if (/ split (?:the |both )?pistol/.test(s) === false) eat(rx(MAPS.join('|').toLowerCase()), a => { maps.push(cap(a[0])); });
  else eat(rx(MAPS.filter(x => x !== 'Split').join('|').toLowerCase()), a => { maps.push(cap(a[0])); });
  if (maps.length > 1) { by = 'map'; only = maps; } else if (maps.length) w.maps = maps;

  // agents
  const got = [];
  const names = [...voc.agents.keys()].sort((a, b) => b.length - a.length).map(esc).join('|');
  const one = `(?:an? |the )?(?:${names})(?: (?:comps?|teams?|players?|mains?|line ?ups?))?`;
  eat(rx(`(?:(against|versus|without|no|facing|with|playing|running|using) )?(${one}(?: (?:, )?(?:and )?${one})*)`), a => {
    for (const [x] of a[2].matchAll(new RegExp(`(?<= |^)(?:${names})(?= |$)`, 'g'))) got.push([/with$|play|run|us/.test(a[1] || '') ? '' : a[1] || '', voc.agents.get(x)]); });
  for (const [pre, a] of got) if (/without|no/.test(pre)) (w.noAgents ||= []).push(a); else if (pre) (w.oppAgents ||= []).push(a); else (w.agents ||= []).push(a);
  const choice = / or | than | vs | versus | better | compared? /.test(s);
  if (w.agents && w.agents.length > 1 && choice) { by = 'agent'; only = w.agents; delete w.agents; eat(rx('or|than|vs|versus|better|compared?(?: to| with)?')); }
  if (w.agents && w.agents.length === 5) { w.comp = w.agents; delete w.agents; }

  for (const [re, what] of NOT_BUILT) if (re.test(s)) notBuilt(`The records include ${what}, but this page can't answer that yet. Ask Jarvis to work it out from the same data.`);

  // teams
  if (named.length > 2) unclear('Ask about one team, or two teams against each other.');
  if (named.length === 2) {
    const [a, b] = named.sort((x, y) => x.at - y.at), between = s.match(/T\d (.*?) ?T\d/), joint = between ? between[1].trim() : '';
    if (/^(or|and|(better |worse |stronger )?than|compared (to|with))$/.test(joint) && !/head to head|h2h| between /.test(s)) { by = 'team'; only = [...a.ids, ...b.ids]; w.teams = only; eat(rx('or|than|better|compared?(?: to| with)?|and')); }
    else { w.teams = a.ids; w.opps = b.ids; }
  } else if (named.length) { if (/against|vs|versus|^v$|beat|over|facing/.test(named[0].pre)) w.opps = named[0].ids; else w.teams = named[0].ids; }
  const beat = named.some(t => /beat/.test(t.pre));
  eat(rx('T\\d'));
  eat(rx('head to head|h2h')); if (named.length === 2) eat(rx('vs|versus|between|and'));
  if (beat) ev.push({ k: 'mapwin', v: 1 }), s += `E${ev.length - 1} `;

  // breakdowns and "which ... the most"
  const groupWord = { map: 'map', maps: 'map', agent: 'agent', agents: 'agent', character: 'agent', comp: 'comp', comps: 'comp', composition: 'comp', compositions: 'comp', team: 'team', teams: 'team', side: 'side', region: 'region', regions: 'region', patch: 'patch', month: 'month', player: 'player', players: 'player', tier: 'tier' };
  const g = Object.keys(groupWord).join('|');
  const setBy = k => { if (by && by !== k) unclear('That asks for two breakdowns at once. Ask for one.'); by = k; };
  let sided = null;
  eat(rx('(?:the )?(?:most |more |least |very |heavily )?(attack|attacker|defen[cs]e|defender|def|atk) ?(?:sided|favou?red|heavy)|favou?rs? (?:the )?(attack|attackers|defen[cs]e|defenders)|(?:most |least )?(balanced)'), a => { sided = a[3] ? 0 : +/^d/.test(a[1] || a[2]); if (/least/.test(a[0])) order = 'low'; });
  eat(rx('side is (?:better|stronger|favou?red|easier)|which side (?:is (?:better|stronger|favou?red)|wins(?: more)?|do teams win more on)|better side|(?:attack|attackers|attacking) (?:or|vs|versus|and|than|compared to) (?:on )?(?:defen[cs]e|defenders|defending)|(?:defen[cs]e|defenders|defending) (?:or|vs|versus|and|than|compared to) (?:on )?(?:attack|attackers|attacking)'), () => { setBy('side'); });
  eat(rx(`(?:which|what|whose) (?:pro )?(${g})(?= )(?! 1)`), a => { if (by !== groupWord[a[1]]) setBy(groupWord[a[1]]); });
  eat(rx('who'), () => { if (by !== 'side') setBy('player'); });
  eat(rx(`(?:by|for each|on each|for every|on every|per|across) (?!map (?:§|E))(${g})`), a => { if (/^per map/.test(a[0]) ) return false; setBy(groupWord[a[1]]); });
  eat(rx('(?:by|for each) round(?: number)?'), () => setBy('round'));
  let superlative = false;
  eat(rx(`(?:the )?(best(?! of)|strongest|highest|most|top|greatest|worst|weakest|lowest|least|fewest)(?: (common|popular|picked|played|used|successful))?(?: (${g})(?= ))?`), a => {
    superlative = true; if (/worst|weakest|lowest|least|fewest/.test(a[1])) order = 'low';
    if (a[3] && by !== groupWord[a[3]]) setBy(groupWord[a[3]]);
    if (/common|popular|picked|played|used/.test(a[2] || '')) return'PICK';
    return '§'; });
  if (['round', 'month', 'patch'].includes(by) && !superlative) order = 'key';
  eat(rx('pick ?rates?|play ?rates?|picked|popularity|popular|(?:is|are|was|were|get|gets) (?:§ )?(?:played|used|run)'), () => 'PICK');
  if (/ how many /.test(s)) eat(rx('PICK'));
  const pick = / PICK /.test(s); eat(rx('PICK(?: (?:the )?(?:most|least|often))?'), a => { if (/least/.test(a[0])) order = 'low'; });

  // player numbers
  let stat = null, per = null;
  if (!/ (?:first|opening|entry) (?:kills?|deaths?) /.test(s)) {
    eat(rx('k ?d(?: ?a)?(?: ratios?)?|kill death(?: ratios?)?|kills? per death'), a => { if (/a\b/.test(a[0]) && /k ?d ?a/.test(a[0])) notBuilt('This gives kills per death (K/D), and not KDA. Ask for the K/D.'); stat = 'kills'; per = 'deaths'; });
    eat(rx('(kills?|deaths?|assists?|die|dies|kpr|dpr|apr)(?: per (round|map|game))?(?: per (round|map|game))?'), a => { if (stat) return false; stat = /^(k)/.test(a[1]) ? 'kills' : /^a/.test(a[1]) ? 'assists' : 'deaths'; per = /map|game/.test(a[2] || '') ? 'maps' : 'rounds'; });
  }
  const perWhat = s.match(/ per (round|map|game) /); eat(rx('per (?:round|map|game)'));
  const howMany = / how many | number of | count of /.test(s);

  // everything that happens in a round or a map
  s = s.replace(/ (more|less) (often|likely|frequently) /g, ' ').replace(/ §(?= )/g, '');
  for (const [re, f] of COMPILED) s = s.replace(re, (...a) => { ev.push(f(a)); return `E${ev.length - 1}`; });
  eat(rx(FB), () => { ev.push({ k: 'first', v: 1 }); return `E${ev.length - 1}`; });
  eat(rx('(?:on |in |of |for |during )?(?:the |their )?(?:(first|second|1st|2nd)(?: half)? )?pistols?(?: rounds?)?'), a => { r.inHalf = [1, 1]; if (which(a[1])) r.half = which(a[1]); });
  eat(rx('(?:after|following) (?:the )?(?:half|halftime|half time)(?: break)?'), () => { r.half = 2; });
  eat(rx('(?:in |on |of |during |for )?(?:the )?(first|second|1st|2nd) half'), a => { r.half = which(a[1]); });
  eat(rx('(?:in |during )?(?:overtime|ot)(?: rounds?)?'), () => { r.half = 3; });
  eat(rx('(?:in |on |of |for )?rounds? (\\d+)(?:(?: to | through |-)(\\d+))?'), a => { if (r.round) unclear('Ask about one round, or a range such as "rounds 5 to 8".'); const n = +a[1], e = +(a[2] || a[1]); if (n < 1 || n > 24 || e > 24) unclear('Rounds 1 to 24 have numbers here. For later rounds, ask about overtime.'); r.round = [n, e]; });
  const sides = new Set();
  eat(rx('(?:when|while) (?:on )?(attacking|defending|attack|defen[cs]e)(?: side)?'), a => { sides.add(+/^d/.test(a[1])); });
  eat(rx('(?:on |as |the )*(attack|attacks|attackers?|attacking|atk|t side|defen[cs]e|defenders?|defending|defends?|def|ct side)(?: (?:side|team|teams|rounds?|half))?'), a => { sides.add(+/^(d|ct)/.test(a[1])); });
  if (sides.size > 1) unclear("That mentions both attack and defense, and I can't tell which team is which. Ask from one side, such as \"how often do defenders win after the plant\".");
  const side = sides.size ? [...sides][0] : null;
  let format = null;
  eat(rx('(?:in |of )?(?:a |the )?(?:best of|bo) ?([35])s?'), a => { format = `best-of-${a[1]}`; });
  eat(rx('(?:in )?(?:a |the )?series'), () => { format ||= 'best-of-3'; });

  // players come from what's left, because many handles are ordinary words
  const ids = [];
  const findPlayer = k => { const p = voc.players.get(k); if (!p) return false; if (p.length > 1) unclear(`${p.length} players use the name "${k}", and I can't tell which one you mean.`); ids.push(p[0]); return true; };
  eat(rx('player ([^ ]+)'), a => findPlayer(a[1]) ? undefined : false);
  for (const t of s.trim().split(' ')) if (!STOP.has(t) && !/^E\d+$/.test(t) && !['or', 'not', 'without', 'more', 'less', 'better'].includes(t) && findPlayer(t)) s = s.replace(` ${t} `, ' § ');
  if (ids.length) { w.players = ids; if (ids.length > 1) eat(rx('vs|versus|and|or|better|more|than|compared?(?: to| with)?')); }

  if (by || superlative || only) eat(rx('compared?(?: to| with)?|comparing|vs|versus|between|better|more|or|than|higher|bigger|stronger|worse|best|perform|performs|do well|succeed'));
  else eat(rx('more(?: likely)?'));
  const left = [...new Set(s.trim().split(' ').filter(t => t && !STOP.has(t) && !/^E\d+$/.test(t)))];
  if (left.length) {
    const near = [...new Set(left.map(t => closest(t, voc)).filter(Boolean))];
    unclear(`I don't understand ${list(left.map(t => `"${t}"`), 'or')} here${near.length ? `. Did you mean ${list(near, 'or')}?` : ', so I would be guessing. If it is a player or a team, it isn\'t in the 2026 data under that name.'}`);
  }

  // ---------- which events are conditions, and which one is asked about ----------
  const main = [], cond = [];
  let mode = 'main', linked = false, asked = null;
  for (const t of s.trim().split(' ')) {
    if (/^E\d+$/.test(t)) {
      const e = ev[+t.slice(1)];
      if (e.noun && !(e.k === 'win' && mode === 'main')) { if (mode === 'main') asked ||= e; cond.push(e); mode = 'main'; } else if (mode === 'cond') { cond.push(e); mode = 'after'; } else if (mode === 'after') (linked ? cond : main).push(e); else main.push(e);
      if (e.also) main.push({ k: 'win', v: 1, scope: 'round' }), main.includes(e) && cond.push(...main.splice(main.indexOf(e), 1));
      linked = false;
    } else if (/^(after|when|if|once|given|with|having|while|that|who|following|without|whenever|from|where)$/.test(t)) mode = 'cond';
    else if (/^(and|but)$/.test(t)) linked = true;
    else if (/^(how|what|do|does|did|is|are|chance|chances|odds|percent|percentage|rate|likely|,)$/.test(t) && mode !== 'main') { if (mode === 'after' || t !== 'is' && t !== 'are') mode = 'main'; linked = false; }
  }
  // "How often is the spike planted when ...": nothing else is asked about, so that is the question.
  if (!main.length && asked && ['plant', 'first'].includes(asked.k) && !/ happens? /.test(s)) { main.push(asked); cond.splice(cond.indexOf(asked), 1); }
  return build({ w, r, by, order, only, side, sided, pick, stat, per, perWhat, howMany, format, main, cond, superlative, s });
}

function closest(t, voc) {
  if (t.length < 4) return null;
  let best = null, score = t.length < 6 ? 2 : 3;
  const words = [...MAPS, ...voc.d.agents, ...voc.teams.keys(), ...voc.d.players, 'pistol', 'attack', 'defense', 'overtime', 'plant', 'defuse', 'halftime', 'first blood', 'retake', 'round', 'series', 'comeback'];
  for (const x of words) { const v = distance(t, plain(x)); if (v && v < score && v <= t.length / 3) { score = v; best = x; } }
  // Handles are often one letter from an ordinary word, so only a near-exact one is worth suggesting.
  return voc.players.has(plain(best || '')) && score > 1 ? null : best;
}
function distance(a, b) {
  if (Math.abs(a.length - b.length) > 2) return 9;
  let row = [...Array(b.length + 1).keys()];
  for (let i = 1; i <= a.length; i++) { const next = [i]; for (let j = 1; j <= b.length; j++) next[j] = Math.min(next[j - 1] + 1, row[j] + 1, row[j - 1] + (a[i - 1] !== b[j - 1])); row = next; }
  return row[b.length];
}
const cap = s => s.replace(/(^| )\w/g, c => c.toUpperCase());
const list = (a, word = 'and') => a.length < 2 ? a.join('') : `${a.slice(0, -1).join(', ')} ${word} ${a[a.length - 1]}`;

// ---------- from meaning to queries ----------
function build(p) {
  const { w, r, by, order, only } = p;
  let { main, cond, side } = p;
  const NONSENSE = "I can't tell how those parts fit together. Try one condition and one result, such as \"how often do teams win the map after losing both pistols\".";
  const q = (unit, outcome, extra = {}) => ({ unit, outcome, by, order, only, ...extra, where: { ...w, ...(extra.where || {}) } });
  const done = (...qs) => ({ ok: true, queries: qs });

  // players
  if (w.players || by === 'player') {
    if ((cond.length || Object.keys(r).length) && (w.players || p.stat)) notBuilt('Player numbers here cover whole maps, so I can\'t limit them to certain rounds. Side, map, agent, team and event work.');
    if (by && by !== 'player') notBuilt('Player numbers can\'t be broken down that way here. Ask about one map, side or agent at a time.');
    let outcome = p.stat, per = p.per;
    if (cond.length || main.length > 1 || main.length && outcome) unclear(NONSENSE);
    if (main.length) {
      const e = main[0];
      if (e.k === 'first' && e.v) { outcome = 'first'; per = p.perWhat && p.perWhat[1] !== 'round' ? 'maps' : 'rounds'; } else if (['win', 'mapwin'].includes(e.k) && e.scope !== 'round' && by !== 'player') {
        if (side !== null) unclear('A map is won across both sides. Ask for the player\'s map win rate without a side.');
        outcome = 'mapwin';
      } else if (!w.players) unclear('I can rank players by kills, deaths, assists or opening kills per round, or K/D. For teams, start with "how often do teams".'); else unclear('For players I can give kills, deaths, assists or opening kills per round, K/D, and map win rate.');
    }
    if (p.pick) notBuilt('Ask how often an agent is picked in general, or for a player\'s numbers on one agent.');
    if (!outcome) unclear('What about them? For players I can give kills, deaths, assists or opening kills per round, K/D, and map win rate.');
    const x = q('player', outcome, { per, compare: (w.players || []).length > 1, where: side === null ? {} : { side } });
    if (main[0] && main[0].v === 0) x.invert = true;
    return done(x);
  }
  if (p.stat) notBuilt('Kills, deaths and assists are only counted for players here. Name one, or ask "who has the most kills per round".');

  // how often something is picked
  if (p.pick || by && ['agent', 'comp'].includes(by) && !main.length && !cond.length && !p.superlative && !only) {
    if (main.length || cond.length || Object.keys(r).length || side !== null) unclear('Pick rates are per map. Ask for one without a side, round or result.');
    if (w.agents) { if (w.agents.length > 1) notBuilt('Ask about one agent\'s pick rate at a time.'); const a = w.agents; delete w.agents; return done({ ...q('map', 'pick'), by: 'agent', only: a, where: { ...w } }); }
    if (w.maps && !by) { const a = w.maps; delete w.maps; return done({ ...q('map', 'pick'), by: 'map', only: a, where: { ...w } }); }
    if (!['agent', 'comp', 'map'].includes(by)) unclear('Pick rates work for agents, comps and maps.');
    if (w.teams && by === 'map') return done(q('map', 'pick'));
    return done(q('map', 'pick'));
  }

  // which side a map favors
  if (p.sided !== null) {
    if (main.length || cond.length || side !== null) unclear(NONSENSE);
    if (by && by !== 'map') unclear(NONSENSE);
    return done(q('round', 'win', { where: { r: { ...r, side: p.sided } } }));
  }

  const has = k => cond.find(e => e.k === k), take = k => { const e = has(k); cond = cond.filter(x => x !== e); return e; };
  // series
  if (has('map1') || main.some(e => ['series', 'distance', 'map1'].includes(e.k)) || p.format) {
    const e = main[0];
    if (by || w.maps || w.agents || w.patches || side !== null || Object.keys(r).length || main.length !== 1) unclear('For a whole series I can say how often it goes the distance, and how often a team wins it after winning or losing map 1.');
    const one = take('map1'); if (cond.length) unclear(NONSENSE);
    const format = p.format || 'best-of-3';
    if (e.k === 'distance') { if (one) unclear(NONSENSE); return done(q('series', 'distance', { format })); }
    if (!['series', 'win', 'mapwin'].includes(e.k) || e.scope === 'round') unclear(NONSENSE);
    if (!one && !w.teams) unclear('Every series has one winner. Add a team, or a result such as "after losing map 1".');
    return done({ ...q('series', 'win', { format }), invert: !e.v, where: { ...w, ...(one ? { map1: one.v } : {}) } });
  }

  // simple counts
  if (!main.length && !cond.length && / rounds /.test(p.s) && / average /.test(p.s) && / maps? /.test(` ${p.perWhat ? p.perWhat[1] : ''}${p.s}`) && side === null) return done(q('map', 'rounds'));
  if (p.howMany && !main.length && !cond.length && !by) {
    if (/ rounds /.test(p.s) && !/ (maps?|games?|match\w*) /.test(p.s)) return done(q('round', 'plant', { count: true, where: { r: { ...r, ...(side === null ? {} : { side }) } } }));
    if (/ (maps?|games?|match\w*|times) /.test(p.s) && !/ rounds /.test(p.s) && side === null && !Object.keys(r).length) return done(q('map', 'ot', { count: true }));
    if (/ rounds /.test(p.s) && side === null && !Object.keys(r).length) return done(q('map', 'rounds'));
  }
  if (!main.length && !cond.length && / rounds /.test(p.s) && / (average|last|long) /.test(p.s) && side === null) return done(q('map', 'rounds'));

  // "retake" is defenders winning after the plant
  const fix = l => l.map(e => e.k === 'retake' ? { k: 'win', v: e.v, scope: 'round', retake: true } : e);
  if (main.some(e => e.k === 'retake')) { if (side === 0) unclear('Only defenders retake.'); side = 1; r.plant = 1; main = fix(main).filter((e, i, a) => !(e.k === 'win' && !e.retake && a.some(x => x.retake))); }
  if (has('retake')) unclear(NONSENSE);
  // "post-plant win rate" and "first blood win rate" put the condition right in front
  if (main.length === 2 && main[1].k === 'win' && main[1].v && ['first', 'plant', 'round', 'pistol'].includes(main[0].k)) {
    cond.push(main.shift());
  }
  if (main.length === 2 && main.some(e => e.vague)) { const e = main.find(x => !x.vague); if (['first', 'plant', 'pistol', 'pistols', 'half'].includes(e.k)) { cond.push(e); main = main.filter(x => x !== e); } }
  if (main.length === 1 && main[0].vague && !cond.length && r.inHalf) { cond.push({ k: 'pistol', v: 1, half: r.half || 0 }); delete r.inHalf; delete r.half; }
  if (!main.length && cond.length && / (?:happens?|happen|happened) /.test(p.s)) main = [{ k: 'win', v: 1, scope: '' }];
  if (!main.length && r.inHalf && by === 'side') main = [{ k: 'win', v: 1, scope: 'round' }];
  if (!main.length && by && p.superlative) main = [{ k: 'win', v: 1, scope: '' }];
  if (!main.length && by === 'side') main = [{ k: 'win', v: 1, scope: 'round' }];
  if (!main.length && by && only) main = [{ k: 'win', v: 1, scope: '' }];
  if (!main.length && w.teams && w.opps && !cond.length) main = [{ k: 'mapwin', v: 1 }];
  if (!main.length) unclear('What should I count? Add a result, such as "win rate", "how often do they plant" or "go to overtime".');
  if (main.length > 1) unclear(NONSENSE);
  let e = main[0];
  const invert = e.v === 0, m = {}, rr = { ...r };
  if (side !== null) rr.side = side;
  const roundQ = (outcome, where = {}) => ({ ...q('round', outcome, { where: { r: { ...rr, ...where }, ...(Object.keys(m).length ? { m } : {}) } }), invert });
  const mapQ = (outcome, extra = {}) => {
    if (side !== null) unclear('Both teams play both sides in a map, so a map result has no side. Say "starting on defense", or ask for the round win rate.');
    if (Object.keys(r).length) unclear(NONSENSE);
    return { ...q('map', outcome, { ...extra, where: { m } }), invert };
  };
  if (by === 'round' && r.round) unclear(NONSENSE);

  // comebacks
  if (e.k === 'comeback') {
    if (cond.length === 1 && cond[0].k === 'score' && !e.s) e = { ...e, s: [Math.min(cond[0].a, cond[0].b), Math.max(cond[0].a, cond[0].b)] }; else if (cond.length === 1 && cond[0].k === 'half' && !cond[0].v && !e.s) cond = []; else if (cond.length) unclear(NONSENSE);
    if (!e.s) { m.halfLead = [-12, -1]; return done(mapQ('mapwin')); }
    if (e.s[0] === e.s[1]) unclear('A comeback needs a team that is behind.');
    return done(scoreQ(e.s[0], e.s[1], 'map')[0]);
  }
  function scoreQ(a, b, scope) {
    if (a + b === 12 && a <= 12 && b <= 12) { m.half = [a, b]; if (scope === 'round') return [roundQ('win', { half: 2 })]; return [mapQ('mapwin')]; }
    if (a > 12 || b > 12) unclear(`${a}-${b} isn't a score a map can still be played from in regulation.`);
    const win = roundQ('win', { score: [a, b] }), map = roundQ('mapwin', { score: [a, b] });
    return scope === 'round' ? [win] : scope === 'map' ? [map] : [map, win];
  }

  // conditions about the whole map
  const both = take('pistols'); if (both) m.pistols = both.v;
  const fs = take('firstSide'); if (fs) m.firstSide = fs.v;
  const hf = take('half'); if (hf) { if (hf.half === 2) notBuilt('I can only use the first half as a condition.'); m.halfLead = hf.v ? [1, 12] : [-12, -1]; }
  const ot = take('ot'); if (ot) m.ot = 1;
  const wholeMap = () => Object.keys(m).length > 0;

  const sc = take('score');
  if (sc) {
    if (cond.length || wholeMap()) unclear(NONSENSE);
    if (['ot', 'final'].includes(e.k) && sc.a + sc.b === 12) { m.half = [sc.a, sc.b]; return done(mapQ(e.k === 'ot' ? 'ot' : 'score', { score: e.s })); }
    if (!['win', 'mapwin'].includes(e.k)) unclear(NONSENSE);
    if (sc.half && sc.a + sc.b !== 12) unclear(`${sc.a}-${sc.b} can't be a half-time score. The two numbers must add up to 12.`);
    return done(...scoreQ(sc.a, sc.b, e.k === 'mapwin' ? 'map' : e.scope));
  }

  // what is asked about
  const outcomes = { first: 'first', plant: 'plant', defuse: 'defuse', explode: 'explode', time: 'time', elim: 'elim', flawless: 'flawless' };

  // conditions inside a half
  const piste = take('pistol'), res = take('results'), rn = take('round');
  if (piste || res || rn) {
    if (r.round && r.round[0] === r.round[1] && e.k === 'win') { e = { k: 'round', n: r.round[0] }; delete r.round; delete rr.round; }
    if (r.round || r.inHalf) unclear(NONSENSE);
    const base = {}, results = {};
    if (piste) { results[1] = piste.v; if (piste.half) base.half = piste.half; }
    const add = (n, v) => { if (n > 24 || n < 1) unclear('Rounds 1 to 24 have numbers here.'); if (n > 12) { base.half = 2; n -= 12; } else if (!piste && !(res && res.pistol) && !base.half) base.half = r.half || 1; results[n] = v; };
    if (res) Object.entries(res.v).forEach(([n, v]) => add(+n, v));
    if (rn) add(rn.n, rn.v);
    if (r.half) base.half = r.half;
    const last = Math.max(...Object.keys(results));
    const prev = take('prev'); if (prev) unclear(NONSENSE);
    if (cond.length) { // for example: the plant rate or the 4v5s after a lost pistol
      for (const c of cond) if (c.k === 'first' || c.k === 'plant') base[c.k] = c.v; else unclear(NONSENSE);
      if (!piste || last > 1 || !['win', ...Object.keys(outcomes)].includes(e.k)) unclear(NONSENSE);
      return done(sideFor(e, roundQ(e.k === 'win' ? 'win' : outcomes[e.k], { ...base, pistol: piste.v, inHalf: [2, 12] })));
    }
    if (e.k === 'round') {
      const n = e.n > 12 ? e.n - 12 : e.n; if (e.n > 12) base.half = 2;
      if (n <= last) unclear(`Round ${e.n} comes before the condition. Ask it the other way round.`);
      return done(roundQ('win', { ...base, inHalf: [n, n], results }));
    }
    const row = Object.keys(results).length === 1 && last === 1 ? { ...base, inHalf: [1, 1], win: results[1] } : { ...base, inHalf: [last, last], results };
    if (e.k === 'next') return done(roundQ('next', row));
    if (e.k === 'halfwin') return done(roundQ('halfwin', row));
    if (e.k === 'half' && (base.half || 1) === 1 && e.half === 1) return done(roundQ('halfwin', { ...row, half: 1 }));
    if (e.k === 'mapwin') return done(roundQ('mapwin', row));
    if (e.k === 'pistol' && piste && !res && !rn && e.half === 2 && piste.half !== 2) { m.p1 = piste.v; return done(roundQ('win', { half: 2, inHalf: [1, 1] })); }
    if (e.k === 'win' && e.scope === 'round') return done(roundQ('rest', row));
    if (e.k === 'win') return done(roundQ('next', row), roundQ('rest', row), roundQ('mapwin', row));
    if (outcomes[e.k] && piste && last === 1) return done(sideFor(e, roundQ(outcomes[e.k], { ...base, pistol: piste.v, inHalf: [2, 12] })));
    unclear(NONSENSE);
  }

  // a round that was just played, and the one after it
  const alive = take('us'), just = cond.find(c => c.k === 'win' && c.scope !== 'map');
  if (just) {
    cond = cond.filter(c => c !== just);
    const row = { win: just.v, ...(alive ? { us: alive.v } : {}) };
    for (const c of cond) if (c.k === 'first' || c.k === 'plant') row[c.k] = c.v; else unclear(NONSENSE);
    if (e.k === 'win' && e.scope !== 'map' || e.k === 'next') return done(roundQ('next', row));
    if (e.k === 'halfwin' && r.round) return done(roundQ('halfwin', row));
    unclear(NONSENSE);
  }
  if (alive) unclear('Say whether that round was won or lost, such as "next round win rate after losing a round with 2 players alive".');

  const extra = {};
  for (const c of cond) {
    if (c.k === 'first' || c.k === 'plant') { if (extra[c.k] !== undefined && extra[c.k] !== c.v) unclear(NONSENSE); extra[c.k] = c.v; } else if (c.k === 'prev') extra.prev = c.v;
    else if (c.k === 'streak') { if (c.n > 11) unclear('Streaks only count within a half here, so the longest is 11.'); extra.streak = c.v ? [c.n, 12] : [-12, -c.n]; } else unclear(NONSENSE);
  }
  if (r.plant && extra.plant === 0) unclear(NONSENSE);
  // "Win after planting" is about the team that planted, unless a side or "the other team" says otherwise.
  if ((extra.plant !== undefined || r.plant !== undefined) && rr.side === undefined && by !== 'side') rr.side = +cond.some(c => c.other);
  const inRound = Object.keys(extra).length > 0;

  if (outcomes[e.k]) {
    if (e.k === 'plant' && extra.plant !== undefined || e.k === 'first' && extra.first !== undefined) unclear(NONSENSE);
    if (wholeMap()) unclear(NONSENSE);
    // With no team, side or condition to look from, count the round itself and not each team's half of it.
    const eitherTeam = !inRound && side === null && !w.teams && !w.opps && !w.agents && !w.noAgents && !w.oppAgents && !w.comp && !['side', 'team', 'agent', 'comp'].includes(by);
    if (e.k === 'flawless' && eitherTeam) return done(roundQ('anyflawless'));
    if (e.k === 'elim' && !eitherTeam) return done(roundQ('elimwin', extra));
    return done(sideFor(e, roundQ(outcomes[e.k], extra)));
  }
  switch (e.k) {
    case 'next': return inRound ? done(roundQ('next', extra)) : unclear('The round after what? Add it, such as "after losing a round with 2 players alive".');
    case 'round': if (r.round || r.inHalf) unclear(NONSENSE); return done(roundQ('win', { ...extra, round: [e.n, e.n] }));
    case 'pistol': if (inRound && (extra.prev !== undefined || extra.streak)) unclear(NONSENSE); return done(roundQ('win', { ...extra, inHalf: [1, 1], ...(e.half ? { half: e.half } : {}) }));
    case 'winot': if (inRound) unclear(NONSENSE); m.ot = 1; return done(mapQ('mapwin'));
    case 'ot': if (inRound) unclear(NONSENSE); return done(mapQ('ot', p.howMany && !by ? { number: true } : {}));
    case 'final': if (inRound) unclear(NONSENSE); if (e.s[1] > 11) unclear('A regulation map ends at 13 with the other team on 11 or fewer.'); return done(mapQ('score', { score: e.s, number: p.howMany }));
    case 'pistols': if (inRound || e.v === 1) unclear(NONSENSE); return done({ ...mapQ(w.teams || w.opps || w.agents || w.noAgents || w.oppAgents || w.comp || ['team', 'agent', 'comp'].includes(by) || wholeMap() ? (e.v ? 'bothpistols' : 'nopistols') : 'onesided'), invert: false });
    case 'half': if (inRound || e.half === 2 || m.halfLead) unclear('I can answer that for the first half only.'); return done(mapQ('halfwin'));
    case 'mapwin': if (inRound) unclear('That condition happens many times in a map, so I can\'t tie it to one map result. Ask for the round win rate, or name the round.'); return done(mapQ('mapwin'));
    case 'halfwin': unclear('Which half, or after what? Try "how often do teams win the first half after winning pistol".');
  }
  if (e.k !== 'win') unclear(NONSENSE);

  if (wholeMap() && e.scope !== 'round' && !inRound && side === null && !Object.keys(r).length) return done(mapQ('mapwin'));
  if (inRound || side !== null || Object.keys(r).length || e.scope === 'round' || by === 'side' || by === 'round') {
    if (by === 'side') delete rr.side;
    return done(roundQ('win', extra));
  }
  if (w.teams || w.opps || w.agents || w.noAgents || w.oppAgents || w.comp || ['team', 'agent', 'comp'].includes(by)) return done(mapQ('mapwin'), roundQ('win'));
  return done(roundQ('win'));

  // Only one side can plant, defuse or let the time run out, so conditions belong to that side.
  function sideFor(ev, x) {
    const own = { plant: 0, explode: 0, defuse: 1, time: 1 }[ev.k];
    if (own === undefined) return x;
    const given = x.where.r.side;
    if (given !== undefined && given !== own) { if (ev.k === 'plant') return x; unclear(own ? 'Only defenders do that.' : 'Only attackers do that.'); }
    x.where.r.side = given === undefined ? own : given;
    return x;
  }
}

const api = { parse, vocabulary, normalise, list };
if (typeof module !== 'undefined') module.exports = api; else root.Ask = Object.assign(root.Ask || {}, api);
})(typeof self !== 'undefined' ? self : this);

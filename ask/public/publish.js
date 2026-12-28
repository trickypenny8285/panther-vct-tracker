// What leaves the server. The full answer has exact counts for tiny samples and unrounded figures;
// a visitor gets only what the page shows, so single matches can't be read out of the answers.
'use strict';
const { from } = require('../answer.js'), { MIN_SERIES } = require('../engine.js');

const bar = v => v && v.map(x => +x.toFixed(3));
const row = r => ({ label: r.label, value: r.value, lo: r.lo, hi: r.hi, sample: r.sample, v: bar(r.v) });

function publishOne(x) {
  if (x.count && !(x.series >= MIN_SERIES)) return { text: 'Too few matches to give a count.', notes: [] };
  const { value, text, detail, rule, lo, hi, extra, verdict, mean, notes } = x;
  return { value, text, detail, rule, lo, hi, extra, verdict, mean, notes, v: bar(x.v), rows: x.rows && x.rows.map(row), from: lo && from(x) };
}
const publish = a => a.ok ? { ok: true, answers: a.answers.map(publishOne) } : { ok: false, kind: a.kind, message: a.message };
module.exports = { publish };

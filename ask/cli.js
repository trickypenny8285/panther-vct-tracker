#!/usr/bin/env node
// Ask from a terminal:   node ask/cli.js DATA.json "how often do teams win the map after losing both pistols"
// Or run a query directly, for questions the page can't read:   node ask/cli.js DATA.json --query '{"unit":"round",...}'
'use strict';
const fs = require('fs'), { load } = require('./engine.js'), { vocabulary } = require('./parse.js'), { ask, answerOne, asText } = require('./answer.js');
const [file, ...rest] = process.argv.slice(2);
if (!file || !rest.length) { console.error('usage: node ask/cli.js DATA.json "question"   or   --query JSON'); process.exit(1); }
const db = load(JSON.parse(fs.readFileSync(file, 'utf8')));
if (rest[0] === '--query') console.log(asText({ ok: true, answers: [answerOne(db, JSON.parse(rest[1]))] }));
else console.log(asText(ask(db, vocabulary(db.d), rest.join(' '))));

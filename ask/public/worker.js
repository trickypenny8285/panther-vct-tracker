// The public copy: the match records stay in this Worker's own storage, and a visitor gets worked-out answers only.
// Deploy and refresh: see README.md in this folder.
import { DurableObject } from 'cloudflare:workers';
import engine from '../engine.js';
import parser from '../parse.js';
import answers from '../answer.js';
import publisher from './publish.js';
import html from '../index.html';

const PER_PERSON = 150, EVERYONE = 1500;   // questions a day. The second keeps it inside what the Cloudflare plan already includes.
const CHUNK = 1_000_000;

const PAGE = html.replace(/<script src="[^"]+"><\/script>\n/g, '').replace(/<meta name="claude:search"[^>]*>\n/, '<meta name="robots" content="noindex, nofollow">\n')
  .replace('Private copy for study. Data provided', 'Data provided');
const HEADERS = {
  'X-Robots-Tag': 'noindex, nofollow', 'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer',
  'Content-Security-Policy': "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
};
const json = (body, status = 200) => Response.json(body, { status, headers: { ...HEADERS, 'Cache-Control': 'no-store' } });
const sorry = (message, status) => json({ ok: false, kind: 'limit', message }, status);
const hex = b => [...new Uint8Array(b)].map(x => x.toString(16).padStart(2, '0')).join('');
const sha = async s => hex(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(s)));

export default {
  async fetch(request, env) {
    const { pathname } = new URL(request.url), is = (m, p) => request.method === m && pathname === p;
    const stats = () => env.STATS.get(env.STATS.idFromName('stats'));
    if (is('GET', '/') || is('HEAD', '/')) return new Response(request.method === 'HEAD' ? null : PAGE, { headers: { ...HEADERS, 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-cache' } });
    if (is('GET', '/about') || is('POST', '/ask')) {
      // One home on IPv6 has a whole /64, so that is what counts as one person.
      const ip = request.headers.get('CF-Connecting-IP') || '', who = ip.includes(':') ? ip.split(':').slice(0, 4).join(':') : ip;
      if (!(await env.PER_MINUTE.limit({ key: who })).success) return sorry('That was a lot of questions at once. Wait a minute and ask again.', 429);
      if (pathname === '/about') { const a = await stats().about(); return a ? json(a) : sorry('No match data yet.', 503); }
      const q = await request.json().then(b => b.q, () => null);
      if (typeof q !== 'string' || !q.trim() || q.length > 200) return sorry('Ask a question of up to 200 characters.', 400);
      return json(...await stats().ask(q, who));
    }
    // Open only while UPLOAD_HASH is set: the SHA-256 of a one-time key that is never stored here.
    if (is('PUT', '/data') && env.UPLOAD_HASH && await sha(request.headers.get('X-Upload-Key') || '') === env.UPLOAD_HASH) return json(await stats().store(await request.text()));
    return new Response('Not found', { status: 404, headers: HEADERS });
  },
};

export class Stats extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    this.sql = ctx.storage.sql;
    this.sql.exec('CREATE TABLE IF NOT EXISTS data (part INTEGER PRIMARY KEY, body TEXT); CREATE TABLE IF NOT EXISTS asked (day TEXT, who TEXT, n INTEGER, PRIMARY KEY (day, who)); CREATE TABLE IF NOT EXISTS salt (day TEXT PRIMARY KEY, v TEXT)');
  }
  db() {
    if (!this.loaded) {
      const text = this.sql.exec('SELECT body FROM data ORDER BY part').toArray().map(r => r.body).join('');
      if (!text) return null;
      const d = JSON.parse(text);
      this.loaded = { db: engine.load(d), voc: parser.vocabulary(d) };
    }
    return this.loaded;
  }
  about() {
    const l = this.db(); if (!l) return null;
    return { M: l.db.M, R: l.db.R, from: l.db.d.from, to: l.db.d.to, left_out: l.db.d.left_out };
  }
  store(text) {
    const d = JSON.parse(text), { M, R } = engine.load(d);   // throws, and keeps the old data, if it isn't usable
    this.ctx.storage.transactionSync(() => {
      this.sql.exec('DELETE FROM data');
      for (let i = 0; i * CHUNK < text.length; i++) this.sql.exec('INSERT INTO data VALUES (?, ?)', i, text.slice(i * CHUNK, (i + 1) * CHUNK));
    });
    this.loaded = null;
    return { maps: M, rounds: R };
  }
  // Addresses are kept only as a hash with that day's random salt, and both go the next day.
  async allowed(who) {
    const day = new Date().toISOString().slice(0, 10);
    this.sql.exec('DELETE FROM asked WHERE day < ?', day); this.sql.exec('DELETE FROM salt WHERE day < ?', day);
    this.sql.exec('INSERT OR IGNORE INTO salt VALUES (?, ?)', day, crypto.randomUUID());
    const id = await sha(this.sql.exec('SELECT v FROM salt WHERE day = ?', day).one().v + who);
    const add = k => this.sql.exec('INSERT INTO asked VALUES (?, ?, 1) ON CONFLICT DO UPDATE SET n = n + 1 RETURNING n', day, k).one().n;
    if (add(id) > PER_PERSON) return `That is ${PER_PERSON} questions today, which is the limit for one person. It starts again at midnight UTC.`;
    if (add('all') > EVERYONE) return "Everyone together has reached today's limit. It starts again at midnight UTC.";
    return null;
  }
  async ask(q, who) {
    const l = this.db(); if (!l) return [{ ok: false, kind: 'limit', message: 'No match data yet.' }, 503];
    const no = await this.allowed(who); if (no) return [{ ok: false, kind: 'limit', message: no }, 429];
    try { return [publisher.publish(answers.ask(l.db, l.voc, q)), 200]; } catch (e) {
      console.error(e);
      return [{ ok: false, kind: 'unclear', message: 'Something went wrong working that out, so there is no answer. Try wording it another way.' }, 200];
    }
  }
}

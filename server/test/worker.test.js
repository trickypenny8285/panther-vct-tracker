import test from "node:test";
import assert from "node:assert/strict";
import { createApp } from "../src/worker.js";
import { fakeRiot, API_KEY } from "./fake-riot.js";
import { d1 } from "./d1.js";
import engine from "../../site/habits/engine.js";
import sample from "../../site/habits/sample.js";

const SITE = "https://site.test", API = "https://api.test";
function setup(options = {}) {
  const riot = fakeRiot(options.riot), clock = { t: Date.UTC(2027, 0, 5) };
  const env = { DB: d1(), SIGN_IN: "on", SITE_ORIGIN: SITE, SITE_PAGE: SITE + "/habits.html", API_ORIGIN: API, RSO_CLIENT_ID: "client", RSO_CLIENT_SECRET: "secret", RSO_SCOPE: "openid", RIOT_API_KEY: API_KEY, RIOT_AUTH: "https://auth.riot.test", RIOT_API: "https://{region}.riot.test", ...options.env };
  const app = createApp({ now: () => clock.t, fetch: (u, init) => riot.handle(new Request(u, init)) });
  const browser = () => {
    const jar = new Map();
    return {
      jar,
      async go(path, { method = "GET", origin = SITE, headers = {} } = {}) {
        const res = await app.fetch(new Request(path.startsWith("http") ? path : API + path, { method, headers: { ...(method === "POST" && origin ? { Origin: origin } : {}), Cookie: [...jar].map(([k, v]) => `${k}=${v}`).join("; "), ...headers } }), env);
        for (const c of res.headers.getSetCookie()) { const [k, v] = c.split(";")[0].split("="); if (/Max-Age=0/.test(c)) jar.delete(k); else jar.set(k, v); }
        return res;
      },
      async signIn() {
        const toRiot = await this.go("/auth/riot");
        const back = await riot.handle(new Request(toRiot.headers.get("Location")));
        return this.go(back.headers.get("Location"));
      },
      async refreshAll() { let r, n = 0; do { r = await (await this.go("/api/refresh", { method: "POST" })).json(); n++; } while (r.left && n < 50); return { ...r, calls: n }; },
    };
  };
  return { riot, env, app, clock, browser, rows: (t) => env.DB.raw.prepare(`SELECT * FROM ${t}`).all() };
}

test("sign in, read every match, and get the same habits as the page works out itself", async () => {
  const { riot, browser, rows } = setup(), b = browser();
  const res = await b.signIn();
  assert.equal(res.headers.get("Location"), SITE + "/habits.html");
  assert.deepEqual(await (await b.go("/api/me")).json(), { open: true, name: "Sample#TEST" });
  const done = await b.refreshAll();
  assert.equal(done.calls, 4);
  assert.equal(rows("matches").length, 40);
  const got = await (await b.go("/api/habits")).json();
  assert.deepEqual(got, JSON.parse(JSON.stringify(engine.analyze(riot.matches, sample.ME, sample.content))));
  const split = await (await b.go("/api/habits?map=Split&last=20")).json();
  assert.ok(split.matches.length && split.matches.every((m) => m.map === "Split"));
});

test("nothing stored or sent names another player, and no Riot token is stored", async () => {
  const { env, browser, rows } = setup(), b = browser();
  await b.signIn(); await b.refreshAll();
  const stored = JSON.stringify(["players", "sessions", "matches", "shared"].map(rows));
  const sent = await (await b.go("/api/habits")).text();
  for (const text of [stored, sent]) assert.ok(!/sample-\d+-(Red|Blue)|access-/.test(text));
  assert.ok(!sent.includes(sample.ME), "the player's own account id isn't sent either");
  assert.ok(!stored.includes(b.jar.get("__Host-habits")), "the session cookie is stored only as a hash");
  assert.ok(!stored.includes(env.RIOT_API_KEY));
});

test("cookies are locked down", async () => {
  const { browser } = setup(), b = browser();
  const cookies = [...(await b.go("/auth/riot")).headers.getSetCookie(), ...(await b.signIn()).headers.getSetCookie()];
  assert.equal(cookies.length, 3);
  for (const c of cookies) assert.match(c, /^__Host-.*Path=\/;.*HttpOnly; Secure; SameSite=Lax$/);
});

test("a login that this browser didn't start is refused", async () => {
  const { riot, browser, rows } = setup(), a = browser(), victim = browser();
  const toRiot = await a.go("/auth/riot"), back = await riot.handle(new Request(toRiot.headers.get("Location")));
  const res = await victim.go(back.headers.get("Location"));
  assert.equal(res.headers.get("Location"), SITE + "/habits.html#sign-in-failed");
  await victim.go("/auth/riot");
  assert.match((await victim.go(back.headers.get("Location"))).headers.get("Location"), /failed/);
  assert.equal(rows("players").length, 0);
});

test("a cancelled or failed login saves nothing", async () => {
  const { riot, browser, rows } = setup(), b = browser();
  const state = new URL((await b.go("/auth/riot")).headers.get("Location")).searchParams.get("state");
  assert.match((await b.go(`/auth/callback?error=access_denied&state=${state}`)).headers.get("Location"), /failed/);
  riot.fail = (p) => (p === "/token" ? new Response("{}", { status: 500 }) : null);
  assert.match((await b.signIn()).headers.get("Location"), /failed/);
  assert.equal(rows("players").length + rows("sessions").length, 0);
});

test("everything private needs a session", async () => {
  const { browser } = setup(), b = browser();
  for (const [path, method] of [["/api/habits", "GET"], ["/api/refresh", "POST"], ["/api/delete", "POST"]]) assert.equal((await b.go(path, { method })).status, 401);
  b.jar.set("__Host-habits", "made-up");
  assert.equal((await b.go("/api/habits")).status, 401);
});

test("other sites can't press buttons or read answers", async () => {
  const { browser, rows } = setup(), b = browser();
  await b.signIn();
  for (const origin of ["https://evil.test", null]) assert.equal((await b.go("/api/delete", { method: "POST", origin })).status, 403);
  assert.equal((await b.go("/api/me", { headers: { Origin: "https://evil.test" } })).headers.get("Access-Control-Allow-Origin"), SITE);
  assert.equal(rows("players").length, 1);
});

test("delete removes that player everywhere, right away, and nobody else", async () => {
  const { env, browser, rows } = setup(), a = browser(), phone = browser();
  await a.signIn(); await phone.signIn(); await a.refreshAll();
  env.DB.raw.exec("INSERT INTO players (id, puuid, name, shard, created, seen) VALUES (99, 'x', 'Other', 'na', 0, 0); INSERT INTO matches VALUES (99, 'm', 0, 1, NULL)");
  assert.equal((await a.go("/api/delete", { method: "POST" })).status, 200);
  assert.deepEqual([rows("players").map((p) => p.id), rows("sessions").length, rows("matches").length], [[99], 0, 1]);
  assert.equal((await phone.go("/api/habits")).status, 401);
});

test("sign out ends that session only", async () => {
  const { browser } = setup(), a = browser(), phone = browser();
  await a.signIn(); await phone.signIn();
  const old = a.jar.get("__Host-habits");
  await a.go("/api/signout", { method: "POST" });
  a.jar.set("__Host-habits", old);
  assert.equal((await a.go("/api/habits")).status, 401);
  assert.equal((await phone.go("/api/habits")).status, 200);
});

test("a 429 stops every call to Riot until the wait is over, and what arrived is kept", async () => {
  const { riot, browser, clock, rows } = setup(), b = browser();
  await b.signIn();
  let n = 0;
  riot.fail = (p) => (p.startsWith("/val/match/v1/matches/") && ++n > 3 ? new Response("{}", { status: 429, headers: { "Retry-After": "7" } }) : null);
  const res = await b.go("/api/refresh", { method: "POST" });
  assert.equal(res.status, 503);
  assert.equal((await res.json()).wait, 7);
  assert.equal(rows("matches").length, 3);
  riot.fail = null;
  const before = riot.calls.length;
  clock.t += 6000;
  assert.equal((await b.go("/api/refresh", { method: "POST" })).status, 503);
  assert.equal(riot.calls.length, before);
  clock.t += 2000;
  await b.refreshAll();
  assert.equal(rows("matches").length, 40);
});

test("matches that can't be used are remembered, not fetched again", async () => {
  const ms = sample.generate({ seed: 2, matches: 5 });
  ms[0].matchInfo.isCompleted = false; ms[1].matchInfo.queueId = "unrated";
  const { riot, browser, clock, rows } = setup({ riot: { matches: ms } }), b = browser();
  await b.signIn();
  riot.fail = (p) => (p.endsWith("/sample-match-2") ? new Response("{}", { status: 404 }) : null);
  await b.refreshAll();
  assert.deepEqual([rows("matches").length, rows("matches").filter((m) => m.digest).length], [4, 2]);
  clock.t += 300000; riot.calls.length = 0;
  await b.refreshAll();
  assert.deepEqual(riot.calls.map((c) => c.split("/")[4]), ["matchlists"]);
});

test("a match that fails for a moment is tried again", async () => {
  const { riot, browser, rows } = setup({ riot: { matches: sample.generate({ seed: 2, matches: 4 }) } }), b = browser();
  await b.signIn();
  let once = true;
  riot.fail = (p) => (once && p.endsWith("/sample-match-1") ? ((once = false), new Response("{}", { status: 500 })) : null);
  const first = await (await b.go("/api/refresh", { method: "POST" })).json();
  assert.deepEqual([first.added, first.left], [3, 1]);
  await b.refreshAll();
  assert.equal(rows("matches").length, 4);
});

test("only the newest 100 matches are kept, and a second look within two minutes asks Riot nothing", async () => {
  const ms = sample.generate({ seed: 6, matches: 104 });
  const { riot, browser, clock, rows } = setup({ riot: { matches: ms.slice(0, 100) } }), b = browser();
  await b.signIn(); await b.refreshAll();
  riot.matches = ms; riot.calls.length = 0;
  await b.refreshAll();
  assert.equal(riot.calls.length, 0);
  clock.t += 121000;
  await b.refreshAll();
  const ids = rows("matches").map((m) => m.match_id);
  assert.equal(ids.length, 100);
  assert.ok(ids.includes("sample-match-103") && !ids.includes("sample-match-3"));
});

test("two tabs don't read the same matches at once", async () => {
  const { riot, browser } = setup(), b = browser();
  await b.signIn();
  let answer, asked;
  const reached = new Promise((ok) => (asked = ok));
  riot.fail = () => (asked(), new Promise((ok) => (answer = ok)));
  const first = b.go("/api/refresh", { method: "POST" });
  await reached;
  assert.equal((await b.go("/api/refresh", { method: "POST" })).status, 409);
  riot.fail = null; answer(null);
  assert.equal((await first).status, 200);
  assert.equal((await b.go("/api/refresh", { method: "POST" })).status, 200);
});

test("a changed habit definition rebuilds stored matches", async () => {
  const { env, browser, clock, rows } = setup({ riot: { matches: sample.generate({ seed: 2, matches: 6 }) } }), b = browser();
  await b.signIn(); await b.refreshAll();
  env.DB.raw.exec("UPDATE matches SET version = 0, digest = '{}'");
  clock.t += 121000;
  await b.refreshAll();
  assert.ok(rows("matches").every((m) => m.version === engine.VERSION && m.digest.length > 100));
});

test("sessions end after 30 days, and idle accounts are deleted after a year", async () => {
  const { app, env, browser, clock, rows } = setup(), b = browser();
  await b.signIn();
  clock.t += 31 * 86400000;
  assert.equal((await b.go("/api/habits")).status, 401);
  await app.scheduled({}, env);
  assert.deepEqual([rows("sessions").length, rows("players").length], [0, 1]);
  clock.t += 335 * 86400000;
  await app.scheduled({}, env);
  assert.equal(rows("players").length, 0);
});

test("with sign-in off, nobody can sign in and Riot is never called", async () => {
  const { riot, browser } = setup({ env: { SIGN_IN: "off" } }), b = browser();
  assert.equal((await b.go("/auth/riot")).headers.get("Location"), SITE + "/habits.html");
  assert.deepEqual(await (await b.go("/api/me")).json(), { open: false, name: null });
  assert.equal(riot.calls.length, 0);
});

test("older clients send a secret, newer ones a signed statement that checks out", async () => {
  const old = setup(); await old.browser().signIn();
  assert.equal(old.riot.tokenRequests[0].auth, "Basic " + btoa("client:secret"));
  for (const [make, verify, alg] of [
    [{ name: "ECDSA", namedCurve: "P-256" }, { name: "ECDSA", hash: "SHA-256" }, "ES256"],
    [{ name: "RSASSA-PKCS1-v1_5", modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: "SHA-256" }, "RSASSA-PKCS1-v1_5", "RS256"],
  ]) {
    const pair = await crypto.subtle.generateKey(make, true, ["sign", "verify"]);
    const s = setup({ env: { RSO_PRIVATE_JWK: JSON.stringify(await crypto.subtle.exportKey("jwk", pair.privateKey)) } });
    await s.browser().signIn();
    const { form, auth } = s.riot.tokenRequests[0], [h, p, sig] = form.get("client_assertion").split(".");
    const claims = JSON.parse(Buffer.from(p, "base64url"));
    assert.equal(auth, null);
    assert.equal(JSON.parse(Buffer.from(h, "base64url")).alg, alg);
    assert.deepEqual([claims.iss, claims.sub, claims.aud, claims.exp - claims.iat], ["client", "client", "https://auth.riot.test", 300]);
    assert.ok(await crypto.subtle.verify(verify, pair.publicKey, Buffer.from(sig, "base64url"), Buffer.from(`${h}.${p}`)));
  }
});

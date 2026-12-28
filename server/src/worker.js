/* Sign in with Riot, fetch the player's own ranked matches, and answer with their habits.
   Raw matches are boiled down in memory by site/habits/engine.js and never stored. */
import engine from "../../site/habits/engine.js";
import { riot, RiotError } from "./riot.js";

const KEEP = 100;       // newest ranked matches kept for each player
const BATCH = 10;       // matches read per call; the page calls again until none are left
const FRESH = 120000;   // after a full refresh, don't ask Riot again for two minutes
const LOCK = 60000;
const SESSION_DAYS = 30, IDLE_DAYS = 365, DAY = 86400000;

const b64url = (bytes) => btoa(String.fromCharCode(...bytes)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const random = () => b64url(crypto.getRandomValues(new Uint8Array(32)));
const hash = async (text) => b64url(new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text))));
const cookie = (req, name) => ((req.headers.get("Cookie") || "").split(/;\s*/).find((c) => c.startsWith(name + "=")) || "").slice(name.length + 1);
const setCookie = (name, value, seconds) => `${name}=${value}; Path=/; Max-Age=${seconds}; HttpOnly; Secure; SameSite=Lax`;
const SESSION = "__Host-habits", STATE = "__Host-habits-state";

class Stop extends Error {
  constructor(status, message, wait) { super(message); this.status = status; this.wait = wait; }
}

export function createApp(deps = {}) {
  const now = deps.now || Date.now;
  const fetcher = deps.fetch || ((...a) => fetch(...a));

  async function whoIs(req, env) {
    const token = cookie(req, SESSION);
    if (!token) return null;
    return env.DB.prepare("SELECT p.* FROM sessions s JOIN players p ON p.id = s.player_id WHERE s.hash = ? AND s.expires > ?").bind(await hash(token), now()).first();
  }
  const mustBe = (player) => { if (!player) throw new Stop(401, "Sign in with Riot first."); return player; };

  async function startSignIn(env) {
    const state = random();
    return new Response(null, { status: 302, headers: { Location: riot(env, { fetch: fetcher, now }).authorizeUrl(state, env.API_ORIGIN + "/auth/callback"), "Set-Cookie": setCookie(STATE, state, 600), "Cache-Control": "no-store" } });
  }

  async function finishSignIn(req, env, url) {
    const back = (hashPart, cookies) => {
      const headers = new Headers({ Location: env.SITE_PAGE + hashPart, "Cache-Control": "no-store", "Referrer-Policy": "no-referrer" });
      for (const c of [setCookie(STATE, "", 0), ...cookies]) headers.append("Set-Cookie", c);
      return new Response(null, { status: 302, headers });
    };
    const state = cookie(req, STATE), code = url.searchParams.get("code");
    if (!state || state !== url.searchParams.get("state") || !code) return back("#sign-in-failed", []);
    let who;
    try { who = await riot(env, { fetch: fetcher, now }).whoSignedIn(code, env.API_ORIGIN + "/auth/callback"); } catch (e) {
      console.error("sign-in failed:", e.message);
      return back("#sign-in-failed", []);
    }
    const player = await env.DB.prepare(`INSERT INTO players (puuid, name, shard, created, seen) VALUES (?1, ?2, ?3, ?4, ?4)
      ON CONFLICT(puuid) DO UPDATE SET name = ?2, shard = ?3, seen = ?4 RETURNING id`).bind(who.puuid, who.name, who.shard, now()).first();
    const token = random();
    await env.DB.prepare("INSERT INTO sessions (hash, player_id, expires) VALUES (?, ?, ?)").bind(await hash(token), player.id, now() + SESSION_DAYS * DAY).run();
    return back("", [setCookie(SESSION, token, SESSION_DAYS * 86400)]);
  }

  async function refresh(env, player) {
    if (now() - player.checked < FRESH) return { added: 0, left: 0, have: null };
    const lock = await env.DB.prepare("UPDATE players SET busy = ?1 WHERE id = ?2 AND busy < ?3").bind(now() + LOCK, player.id, now()).run();
    if (!lock.meta.changes) throw new Stop(409, "Your matches are already being read in another tab.", 5);
    try {
      const api = riot(env, { fetch: fetcher, now });
      const wanted = (await api.rankedMatches(player)).slice(0, KEEP);
      const { results } = await env.DB.prepare("SELECT match_id FROM matches WHERE player_id = ? AND version = ?").bind(player.id, engine.VERSION).all();
      const have = new Set(results.map((r) => r.match_id));
      const missing = wanted.filter((h) => !have.has(h.matchId)), batch = missing.slice(0, BATCH);
      let added = 0;
      if (batch.length) {
        const content = await api.content(player.shard);
        const done = await Promise.allSettled(batch.map(async (h) => {
          let digest = null;
          try { digest = engine.digest(await api.match(player, h.matchId), player.puuid, content); } catch (e) {
            if (!(e instanceof RiotError) || e.status !== 404) throw e; // 404: Riot no longer has it
          }
          await env.DB.prepare(`INSERT INTO matches (player_id, match_id, start, version, digest) VALUES (?1, ?2, ?3, ?4, ?5)
            ON CONFLICT(player_id, match_id) DO UPDATE SET version = ?4, digest = ?5`)
            .bind(player.id, h.matchId, h.gameStartTimeMillis, engine.VERSION, digest && JSON.stringify(digest)).run();
        }));
        added = done.filter((d) => d.status === "fulfilled").length;
        const failed = done.filter((d) => d.status === "rejected").map((d) => d.reason);
        for (const e of failed) if (!(e instanceof RiotError)) console.error("match failed:", e.message);
        /* What did arrive is saved. Only stop when nothing did, or Riot says to wait. */
        const slow = failed.find((e) => e.status === 429);
        if (slow) throw slow;
        if (!added) throw failed[0];
      }
      const left = missing.length - added;
      if (!left) {
        await env.DB.batch([
          env.DB.prepare("DELETE FROM matches WHERE player_id = ?1 AND (version <> ?2 OR match_id NOT IN (SELECT match_id FROM matches WHERE player_id = ?1 ORDER BY start DESC LIMIT ?3))").bind(player.id, engine.VERSION, KEEP),
          env.DB.prepare("UPDATE players SET checked = ? WHERE id = ?").bind(now(), player.id),
        ]);
      }
      return { added, left, have: have.size + added };
    } finally {
      await env.DB.prepare("UPDATE players SET busy = 0 WHERE id = ?").bind(player.id).run();
    }
  }

  async function habits(env, player, url) {
    const q = url.searchParams, last = Number(q.get("last")) || 0;
    if (![0, 20, 30].includes(last)) throw new Stop(400, "That match range isn't available.");
    const { results } = await env.DB.prepare("SELECT digest FROM matches WHERE player_id = ? AND version = ? AND digest IS NOT NULL").bind(player.id, engine.VERSION).all();
    return engine.judge(results.map((r) => JSON.parse(r.digest)), { last: last || null, map: q.get("map") || null, agent: q.get("agent") || null });
  }

  async function api(req, env, url) {
    const path = `${req.method} ${url.pathname}`;
    /* A page on another site can't press these buttons for someone who is signed in. */
    if (req.method === "POST" && req.headers.get("Origin") !== env.SITE_ORIGIN) throw new Stop(403, "This request didn't come from the site.");
    const player = await whoIs(req, env);
    switch (path) {
      case "GET /api/me":
        if (player) await env.DB.prepare("UPDATE players SET seen = ? WHERE id = ?").bind(now(), player.id).run();
        return { body: { open: env.SIGN_IN === "on", name: player ? player.name : null } };
      case "POST /api/refresh": return { body: await refresh(env, mustBe(player)) };
      case "GET /api/habits": return { body: await habits(env, mustBe(player), url) };
      case "POST /api/signout":
        await env.DB.prepare("DELETE FROM sessions WHERE hash = ?").bind(await hash(cookie(req, SESSION))).run();
        return { body: {}, cookie: setCookie(SESSION, "", 0) };
      case "POST /api/delete": await erase(env, mustBe(player).id); return { body: {}, cookie: setCookie(SESSION, "", 0) };
      default: throw new Stop(404, "Nothing here.");
    }
  }

  const erase = (env, id) => env.DB.batch(["matches WHERE player_id", "sessions WHERE player_id", "players WHERE id"].map((t) => env.DB.prepare(`DELETE FROM ${t} = ?`).bind(id)));

  return {
    async fetch(req, env) {
      const url = new URL(req.url);
      const headers = { "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Access-Control-Allow-Origin": env.SITE_ORIGIN, "Access-Control-Allow-Credentials": "true", Vary: "Origin" };
      const json = (status, body, extra = {}) => new Response(JSON.stringify(body), { status, headers: { ...headers, "Content-Type": "application/json", ...extra } });
      try {
        if (env.PER_ADDRESS && !(await env.PER_ADDRESS.limit({ key: req.headers.get("CF-Connecting-IP") || "none" })).success) throw new Stop(429, "Too many requests.", 30);
        if (url.pathname.startsWith("/auth/")) {
          if (req.method !== "GET") throw new Stop(405, "Not allowed.");
          if (env.SIGN_IN !== "on") return Response.redirect(env.SITE_PAGE, 302);
          if (url.pathname === "/auth/riot") return await startSignIn(env);
          if (url.pathname === "/auth/callback") return await finishSignIn(req, env, url);
          throw new Stop(404, "Nothing here.");
        }
        const out = await api(req, env, url);
        return json(200, out.body, out.cookie ? { "Set-Cookie": out.cookie } : {});
      } catch (e) {
        if (e instanceof Stop) return json(e.status, { error: e.message, wait: e.wait });
        if (e instanceof RiotError && e.status === 429) return json(503, { error: "Riot asked us to slow down.", wait: e.wait });
        console.error(e instanceof RiotError ? e.message : e.stack);
        return json(502, { error: e instanceof RiotError ? "Riot didn't answer. Try again in a few minutes." : "Something went wrong on our side. Try again in a few minutes." });
      }
    },

    async scheduled(event, env) {
      const { results } = await env.DB.prepare("SELECT id FROM players WHERE seen < ?").bind(now() - IDLE_DAYS * DAY).all();
      for (const p of results) await erase(env, p.id);
      await env.DB.prepare("DELETE FROM sessions WHERE expires < ?").bind(now()).run();
    },
  };
}

export default createApp();

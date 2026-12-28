/* Every call to Riot. Nothing here logs or returns a token, a key or a PUUID. */
import habitContent from "../../site/habits/content.js";

export class RiotError extends Error {
  constructor(status, wait) { super(`Riot answered ${status}`); this.status = status; this.wait = wait; }
}

const SHARDS = new Set(["na", "eu", "ap", "kr", "br", "latam"]);
const DAY = 86400000;
const enc = new TextEncoder();
const b64url = (bytes) => btoa(String.fromCharCode(...new Uint8Array(bytes))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");

export function riot(env, { fetch, now }) {
  const url = (region, path) => env.RIOT_API.replace("{region}", region) + path;

  /* A 429 pauses every call until Retry-After has passed. Riot can switch off apps that don't wait. */
  async function get(region, path, headers = { "X-Riot-Token": env.RIOT_API_KEY }) {
    const pause = await env.DB.prepare("SELECT until FROM shared WHERE key = 'pause'").first();
    if (pause && pause.until > now()) throw new RiotError(429, Math.ceil((pause.until - now()) / 1000));
    const res = await fetch(url(region, path), { headers });
    if (res.status === 429) {
      const wait = Math.min(600, Math.max(1, Number(res.headers.get("Retry-After")) || 10));
      await env.DB.prepare("INSERT INTO shared (key, value, until) VALUES ('pause', '', ?1) ON CONFLICT(key) DO UPDATE SET until = max(until, ?1)").bind(now() + wait * 1000).run();
      throw new RiotError(429, wait);
    }
    if (!res.ok) throw new RiotError(res.status);
    return res.json();
  }

  /* Newer RSO clients sign a short-lived JWT; older ones have a secret */
  async function clientAuth() {
    if (!env.RSO_PRIVATE_JWK) return { headers: { Authorization: "Basic " + btoa(`${env.RSO_CLIENT_ID}:${env.RSO_CLIENT_SECRET}`) }, form: {} };
    const jwk = JSON.parse(env.RSO_PRIVATE_JWK), ec = jwk.kty === "EC";
    const algorithm = ec ? { name: "ECDSA", namedCurve: "P-256", hash: "SHA-256" } : { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" };
    const key = await crypto.subtle.importKey("jwk", { ...jwk, key_ops: undefined, use: undefined }, algorithm, false, ["sign"]);
    const at = Math.floor(now() / 1000), part = (o) => b64url(enc.encode(JSON.stringify(o)));
    const body = part({ alg: ec ? "ES256" : "RS256", typ: "JWT", ...(jwk.kid ? { kid: jwk.kid } : {}) }) + "." +
      part({ iss: env.RSO_CLIENT_ID, sub: env.RSO_CLIENT_ID, aud: env.RIOT_AUTH, iat: at, exp: at + 300, jti: crypto.randomUUID() });
    const signature = await crypto.subtle.sign(algorithm, key, enc.encode(body));
    return { headers: {}, form: { client_assertion_type: "urn:ietf:params:oauth:client-assertion-type:jwt-bearer", client_assertion: body + "." + b64url(signature) } };
  }

  return {
    authorizeUrl(state, redirect) {
      return `${env.RIOT_AUTH}/authorize?` + new URLSearchParams({ client_id: env.RSO_CLIENT_ID, redirect_uri: redirect, response_type: "code", scope: env.RSO_SCOPE, state });
    },

    /* Login code -> who it is. The access token is used once, here, and then dropped. */
    async whoSignedIn(code, redirect) {
      const auth = await clientAuth();
      const res = await fetch(`${env.RIOT_AUTH}/token`, { method: "POST", headers: auth.headers, body: new URLSearchParams({ grant_type: "authorization_code", code, redirect_uri: redirect, ...auth.form }) });
      if (!res.ok) throw new RiotError(res.status);
      const { access_token } = await res.json();
      const me = await get("americas", "/riot/account/v1/accounts/me", { Authorization: `Bearer ${access_token}` });
      const { activeShard } = await get("americas", `/riot/account/v1/active-shards/by-game/val/by-puuid/${encodeURIComponent(me.puuid)}`);
      if (!me.puuid || !SHARDS.has(activeShard)) throw new RiotError(404);
      return { puuid: me.puuid, name: me.gameName ? `${me.gameName}#${me.tagLine}` : "Riot player", shard: activeShard };
    },

    /* Newest first */
    async rankedMatches(player) {
      const { history } = await get(player.shard, `/val/match/v1/matchlists/by-puuid/${encodeURIComponent(player.puuid)}`);
      return history.filter((h) => h.queueId === "competitive").sort((a, b) => b.gameStartTimeMillis - a.gameStartTimeMillis);
    },

    match: (player, id) => get(player.shard, `/val/match/v1/matches/${encodeURIComponent(id)}`),

    /* Names for agent and map ids, kept for a day. Riot writes ids in capitals here and in small letters in matches. */
    async content(shard) {
      const saved = await env.DB.prepare("SELECT value, until FROM shared WHERE key = 'content'").first();
      let names = saved && JSON.parse(saved.value);
      if (!saved || saved.until < now()) {
        try {
          const c = await get(shard, "/val/content/v1/contents?locale=en-US");
          names = { agents: Object.fromEntries(c.characters.map((x) => [x.id.toLowerCase(), x.name])), maps: Object.fromEntries(c.maps.filter((x) => x.assetPath).map((x) => [x.assetPath, x.name])) };
          await env.DB.prepare("INSERT INTO shared (key, value, until) VALUES ('content', ?1, ?2) ON CONFLICT(key) DO UPDATE SET value = ?1, until = ?2").bind(JSON.stringify(names), now() + DAY).run();
        } catch (e) { if (!names) throw e; } // yesterday's names are better than none
      }
      return { agents: new Proxy(names.agents, { get: (o, id) => o[String(id).toLowerCase()] }), maps: { ...habitContent.MAPS, ...names.maps }, roleOf: habitContent.roleOf };
    },
  };
}

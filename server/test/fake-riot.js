/* A stand-in for Riot: sign-in page, account, match list, matches and content, serving made-up matches. */
import sample from "../../site/habits/sample.js";

export const API_KEY = "fake-key";
const upper = (o) => Object.entries(o);

export function fakeRiot({ matches = sample.generate(sample.PROFILES.duelist), puuid = sample.ME, shard = "na" } = {}) {
  const codes = new Map(), tokens = new Set();
  const riot = {
    calls: [], matches, tokenRequests: [], fail: null, // fail: (path) => Response | null, or a promise of one
    async handle(req) {
      const url = new URL(req.url), path = url.pathname;
      riot.calls.push(`${url.host.split(".")[0]} ${path}`);
      const json = (body, status = 200, headers = {}) => new Response(JSON.stringify(body), { status, headers });
      const broken = riot.fail && (await riot.fail(path));
      if (broken) return broken;
      if (path === "/authorize") {
        const code = "code-" + codes.size;
        codes.set(code, url.searchParams.get("redirect_uri"));
        return new Response(null, { status: 302, headers: { Location: `${url.searchParams.get("redirect_uri")}?code=${code}&state=${encodeURIComponent(url.searchParams.get("state"))}` } });
      }
      if (path === "/token") {
        const form = new URLSearchParams(await req.text());
        riot.tokenRequests.push({ form, auth: req.headers.get("Authorization") });
        if (codes.get(form.get("code")) !== form.get("redirect_uri")) return json({ error: "invalid_grant" }, 400);
        codes.delete(form.get("code")); // a code works once
        const t = "access-" + Math.random();
        tokens.add(t);
        return json({ access_token: t, token_type: "Bearer", expires_in: 600 });
      }
      if (path === "/riot/account/v1/accounts/me") {
        return tokens.has((req.headers.get("Authorization") || "").slice(7)) ? json({ puuid, gameName: "Sample", tagLine: "TEST" }) : json({}, 401);
      }
      if (req.headers.get("X-Riot-Token") !== API_KEY) return json({}, 403);
      if (path === `/riot/account/v1/active-shards/by-game/val/by-puuid/${puuid}`) return json({ puuid, game: "val", activeShard: shard });
      if (path === "/val/content/v1/contents") {
        return json({ characters: upper(sample.content.agents).map(([id, name]) => ({ id: id.toUpperCase(), name })), maps: upper(sample.content.maps).map(([assetPath, name]) => ({ id: "x", name, assetPath })) });
      }
      if (path === `/val/match/v1/matchlists/by-puuid/${puuid}`) {
        return json({ puuid, history: riot.matches.map((m) => ({ matchId: m.matchInfo.matchId, gameStartTimeMillis: m.matchInfo.gameStartMillis, queueId: m.matchInfo.queueId })) });
      }
      const m = path.startsWith("/val/match/v1/matches/") && riot.matches.find((x) => x.matchInfo.matchId === path.split("/").pop());
      return m ? json(m) : json({}, 404);
    },
  };
  return riot;
}

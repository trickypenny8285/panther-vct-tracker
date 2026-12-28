# Ranked habits server

A Cloudflare Worker with a D1 database. It signs players in with Riot, reads their own ranked matches, and answers with their habits. It has no dependencies. It is not deployed.

## What it keeps

- **For each player:** Riot account ID, Riot ID (name and tag), region, first and last visit.
- **For each of their newest 100 ranked matches:** Riot's match ID and the counts from `site/habits/engine.js`. No other player's ID, name or agent.
- **Never kept:** Riot tokens, passwords, or the match files themselves.

Deleting removes all of it at once. Accounts not used for 12 months are deleted automatically. D1's own point-in-time backups can still hold deleted rows for up to 30 days.

## Setup, once Riot approves the app

1. `npx wrangler@4 d1 create round-theory-habits`, and put the id it prints in `wrangler.jsonc` as `database_id`.
2. `npx wrangler@4 d1 migrations apply round-theory-habits --remote`
3. Put the RSO client id in `RSO_CLIENT_ID`. In Riot's RSO form, the redirect address is `https://habits-api.mossmaiolo.com/auth/callback`.
4. Secrets: `npx wrangler@4 secret put RIOT_API_KEY`, then `RSO_PRIVATE_JWK` (newer clients) or `RSO_CLIENT_SECRET` (older ones). Never put them in this repo.
5. `npx wrangler@4 deploy`. Sign-in is off until `SIGN_IN` is `"on"`.

`SIGN_IN` set to `"off"` is also the emergency stop: nobody can start a sign-in, and players already signed in keep access to delete their data.

## To confirm with the real Riot

These couldn't be tested without a key:

- `openid` alone is enough for `/riot/account/v1/accounts/me`. If not, set `RSO_SCOPE` to `openid offline_access`.
- The signed login statement (`RSO_PRIVATE_JWK`) uses the key type Riot hands out. ES256 and RS256 are supported.
- The account ID from sign-in matches the one the API key sees.
- Everything `tools/check-match.mjs` checks.

## Deleting someone who writes in

Riot can also pass on deletion requests. By Riot ID:

```sh
npx wrangler@4 d1 execute round-theory-habits --remote --command "DELETE FROM players WHERE name = 'Name#TAG'"
```

Their sessions and matches go with it.

## Tests

`node --test server/test/*.test.js` runs the server against a fake Riot in `test/fake-riot.js`.

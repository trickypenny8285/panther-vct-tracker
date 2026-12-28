# The public copy: ask.mossmaiolo.com

A Cloudflare Worker. The match records sit in its own private storage, and a visitor's question is answered there. What goes back is the figure, its likely range, the sample size and the wording. `publish.js` decides that, and drops exact counts for samples too small to show.

Limits, so the records can't be rebuilt from answers and the cost stays inside the Cloudflare plan: 30 requests a minute and 150 a day for one person, and 1,500 a day for everyone. Search engines are told not to list it.

GRID's terms: no current public text says whether computed figures may be shown (checked 2026-12-28). Riot names "a stats tool or feature that helps fans follow the game" as an example of what the data is for. GRID's 2022 agreement treats the data itself as confidential and limits use to the purpose given at sign-up, so the records must never be downloadable. No betting use.

## Deploy

Live since 2026-12-28 as the Worker `ask-valorant`. `npx wrangler deploy` in this folder updates it, once signed in to Cloudflare. The first deploy went through Cloudflare's API with the same settings as `wrangler.jsonc`. Pushing here or merging doesn't deploy it.

The per-minute limit is approximate, because each Cloudflare location counts on its own. The daily limits are exact.

## Put in new data

The upload address only exists while `UPLOAD_HASH` holds the SHA-256 of a one-time key.

```sh
KEY=$(openssl rand -hex 32)
npx wrangler deploy --var UPLOAD_HASH:$(printf %s "$KEY" | sha256sum | cut -d' ' -f1)
curl -X PUT -H "X-Upload-Key: $KEY" --data-binary @data.json https://ask.mossmaiolo.com/data
npx wrangler deploy     # closes it again
```

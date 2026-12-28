# Riot production key application

This is everything needed to apply for a Riot **production key** for the Team scrims page (`site/scrims.html`) and the Ranked habits page (`site/habits.html`). Until Riot approves it, both run on made-up sample data.

**Status, December 28, 2026:** App ID 926611 was filed December 20 under the old name, "Panther Esports Stats", and does not mention ranked habits. Riot says new features must be audited through the product's portal page, and that a key covers only the use case in its description. The updated answers are below.

## What Riot requires

These rules come from Riot's developer docs and policy pages, checked December 20, 2026:

- **VALORANT has no personal keys.** Only production keys are offered, and personal-key applications for VALORANT are rejected.
- **Every VALORANT app must use Riot Sign On (RSO).** Players opt in on Riot's own login page, and RSO is only available with a production key.
- **The app must be public and not exclusive.** Riot does not approve apps that are "designed for personal use only." That is why any player can sign in to see their own matches, and any team can use the scrim stats.
- **No scouting.** Riot does not allow showing an opponent's stats before a match. The page never names or lists players from the other team.
- **You need a working website.** A GitHub repo or source code is not enough. Before approval you can show placeholder data, screenshots or a video. The site must link to its Terms of Service and Privacy Policy.
- **You must prove you own the domain.** Riot gives you a text string to upload to your site. There is no other way to verify.
- **Review usually takes about a week**, and can take up to three weeks.
- **Credit Riot on the site.** Riot's ["Legal Jibber Jabber" policy](https://www.riotgames.com/en/legal) asks fan projects to show this notice, which is now in every page's footer: "Round Theory was created under Riot Games' "Legal Jibber Jabber" policy using assets owned by Riot Games. Riot Games does not endorse or sponsor this project." The same policy bars Riot logos and trademarks in the project's name, domain or social accounts.
- **One developer account per person.** The application is filed from the applicant's own Riot developer account. The repo and site are owned by the applicant's personal GitHub account (`trickypenny8285`).

Sources: [VALORANT docs](https://developer.riotgames.com/docs/valorant), [VALORANT API policy](https://support-developer.riotgames.com/hc/en-us/articles/22698769097107-VALORANT), [Production key applications](https://support-developer.riotgames.com/hc/en-us/articles/22801383038867-Production-Key-Applications), [FAQs](https://developer.riotgames.com/docs/faqs).

## What Riot's match data gives us

From the VAL-MATCH-V1 match schema, the fields we would use are:

| Stat | Field |
|---|---|
| Custom game or not | `matchInfo.provisioningFlowId`, `matchInfo.customGameName`, `matchInfo.queueId` |
| Agent comps | `players[].characterId`, `players[].teamId` |
| Round wins and how each round ended | `roundResults[].winningTeam`, `roundResults[].roundResultCode`, `roundResults[].winningTeamRole` |
| Buy types | `roundResults[].playerStats[].economy.loadoutValue`, summed for each team |
| Ult usage in each round | `roundResults[].playerStats[].ability.ultimateEffects` |
| Ults in each match | `players[].stats.abilityCasts.ultimateCasts` |

Unlike GRID Open Access, this data is stored for every finished match, so buy types and ults don't need live polling.

Riot's docs don't say whether custom games show up in every member's match list. We'll confirm that with the key once it's approved.

## Answers for the application form

**Product name:** Round Theory

**Product URL:** https://stats.mossmaiolo.com/

**Game:** VALORANT

**Product description** (paste as is):

> Round Theory is a free, non-commercial website, built and run by one person as an independent project. It is open to any VALORANT player and any team. Any player can sign in with Riot Sign On to see their own recent matches and their ranked habits: patterns in their own ranked matches that cost them rounds, such as dying first too often, dying where no teammate can trade, or losing after planting. Each habit shows how often it happened, how that compares with the average for the same role in the same matches, which rounds to rewatch, and a few options to try. It is feedback after the game only. It gives no rating, rank or MMR estimate. Any player can also create a team, or join one with an invite code from its captain. Custom games where at least three signed-in teammates played on the same side count as that team's scrims, and are combined into practice stats that only that team's members can see: agent comps by map, round win rate by buy type (from team loadout value), pistol rounds, how rounds were won or lost, and how often each agent used their ultimate and the round win rate when they did. We plan to share it with collegiate and amateur teams.
>
> Players are only included after they opt in through RSO. We show a player's match list and habits only to that player. For anyone who has not signed in, including everyone on the other team in a scrim, we keep only team totals that can't identify anyone (for example, the other team's total loadout value in a round), and counts added up by role and side that feed the averages a player is compared with. We never store or show their names or account IDs. There is no scouting: the site never shows an opponent's stats. Members can stop sharing and have their data deleted from the site at any time. There are no ads, no payments and no betting use.

**APIs used:** RSO (OAuth sign-in), ACCOUNT-V1 `/riot/account/v1/accounts/me` and active shard, VAL-MATCH-V1 matchlist by PUUID and match by ID, VAL-CONTENT-V1 for agent and map names.

**User flow** (paste as is, and add the screenshots from step 3):

> 1. A player opens the Team scrims or Ranked habits page, reads the notice next to the button that linking their Riot account makes their player data public, and presses Sign in with Riot.
> 2. They log in on Riot's page and agree to share their data.
> 3. Our backend reads their match list and match details.
> 4. They see their own recent matches, and on the Ranked habits page their habits, with the rounds to rewatch.
> 5. Optionally, they create a team or join one with an invite code. Custom games where at least three signed-in teammates were on the same side are added to that team's scrim stats, which only its members can see.
> 6. They can press "Stop sharing and delete my data" at any time.

**Monetization:** None. The site is free, with no ads and no paid features.

**Expected users:** about 30 to 60 players at first, then more as teams sign up. Usage is light: match history is refreshed after scrims, not polled constantly.

**Message to send on the app's page in the portal** (once; Riot says several messages can push an app back in the queue):

> Hello, I'd like to update this pending application (App ID 926611) before it is reviewed. The product is now called Round Theory, formerly Panther Esports Stats, at the same address: https://stats.mossmaiolo.com/. I am also adding one feature, ranked habits. A player who signs in with Riot Sign On sees which patterns cost them rounds in their own ranked matches, after the game. They are compared only with averages from those same matches. It gives no rating, rank or MMR estimate, and no other player is named or listed. If I should change the description on my side or send a new application instead, please tell me which. The full updated description is below.

Paste the product description under it.

## What gets built after approval

GitHub Pages only serves static files, but RSO needs a server to keep the client secret and swap login codes for tokens. After approval, the plan is:

1. A small serverless backend on a free tier (for example Cloudflare Workers with its database) handles RSO sign-in, opt-out and deletion, and fetches match data after scrims.
2. The backend writes the same aggregated data the sample uses. The Scrims page switches from sample to real data, and the preview banner goes away.
3. The production key and RSO client secret are stored as secrets in the backend's settings, never in the repo or in chat.

## Domain verification

Riot checks a file named `riot.txt` at the **root** of your site, for example `https://example.com/riot.txt` ([how to verify](https://developer.riotgames.com/how-to-verify-site.html)). The file holds a text string that Riot gives you after you apply.

The site is served at `https://stats.mossmaiolo.com/` (a subdomain of the operator's personal domain, set as this repo's GitHub Pages custom domain), so the root of the site is the root of that address. Riot's string goes in `site/riot.txt`, which is published at `https://stats.mossmaiolo.com/riot.txt`.

Setup, done once:

1. **Cloudflare DNS** for `mossmaiolo.com`: add a `CNAME` record, name `stats`, target `trickypenny8285.github.io`, proxy status **DNS only** (grey cloud), so GitHub can issue the HTTPS certificate.
2. **GitHub:** repo *Settings → Pages → Custom domain*: `stats.mossmaiolo.com`, then tick *Enforce HTTPS* once the certificate is ready. With the Actions deploy, this setting replaces a `CNAME` file.
3. **Recommended:** verify `mossmaiolo.com` under your account's *Settings → Pages* so no other GitHub account can claim its subdomains ([GitHub docs](https://docs.github.com/en/pages/configuring-a-custom-domain-for-your-github-pages-site/verifying-your-custom-domain-for-github-pages)).

After Riot verifies the site, its guide says to take the file down.

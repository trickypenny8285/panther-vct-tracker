# Ranked habits

`site/habits.html` finds things a player does more often than others in the same ranked matches. The page, the analysis and the sign-in server are built. Until Riot approves the app, the page runs on made-up matches and the server is not deployed.

## Files

| File | What it does |
|---|---|
| `site/habits/engine.js` | The analysis. `digest` turns one Riot match into counts, `judge` turns those counts into habits |
| `site/habits/sample.js` | Simulates made-up matches in Riot's format |
| `site/habits/content.js` | Map names and agent roles |
| `site/habits/page.js` | The page. Uses sample matches, or the server once `config.js` has its address |
| `server/` | Sign in with Riot, match fetching, deletion. See [server/README.md](../server/README.md) |
| `server/tools/check-match.mjs` | Checks our assumptions about Riot's data on real matches |

Tests: `node --test tests/habits/*.test.js server/test/*.test.js`

## Habits

| Habit | Counted when | Compared with |
|---|---|---|
| Dying first | first of all ten to die | same role and side |
| Dying untraded | no teammate kills your killer within 5 s | same role and side |
| Dying far from teammates | nearest living teammate over about 20 m away | same role and side |
| Giving the first kill back | you die within 10 s of your own first kill | same role and side |
| Dying with a big lead | you die while two or more players up | same role and side |
| Dying right after the plant | you die within 10 s of your team's plant | same role and side |
| Quiet attack or defense rounds | no kill, assist, survival or trade | same role and side |
| Buying out of step | you save when the team buys and you had the money, or the reverse | same role and side |
| Losing after the first kill, after planting, or to a save | your team loses that round | the teams you faced |
| Playing on after two losses, or four or more in a row | quiet rounds in those matches | your other matches |
| Losing on one map | rounds lost there | your other maps |

## How a habit is judged

- **Uncertainty:** worked out from match to match, because rounds in one match are not independent.
- **Many habits at once:** Benjamini-Hochberg keeps the expected share of false habits among "clear" ones at 5%. With a filter on, the bar is higher.
- **Small gaps don't count:** "clear" also needs a gap reliably bigger than a tenth of the comparison rate, or 3 points if that is less.
- **Friends are left out:** players in your party don't count toward the average.
- **Too little data:** at least 8 matches (5 for a map or a streak) and 20 chances, or the page says so. A comparison rate from fewer than 5 matches is withheld, because it would describe particular people.
- **Can't tell:** "no big gap" is only said when the data rules out a gap of a third of the comparison rate, or 8 points if that is less.
- **Win rates:** the page shows how often rounds were won with and without the event. That is a link, not proof of cause, so there is no "rounds lost" figure.
- **Getting better or worse:** the last 10 matches against the player's own earlier ones, at 0.3% in each direction.

How often this is right, check by check: [ranked-habits-accuracy.md](ranked-habits-accuracy.md).

**Not included:** ultimate use (Riot gives casts per match, not ult points, and ult costs differ by agent) and headshot rate (it depends mostly on the weapon).

## Known limits

- Riot does not record revives. A round where someone dies twice is left out of the habits that need a count of living players, but a revived player who survives still counts as dead.
- An agent missing from `ROLES` in `content.js` is left out of role comparisons. Add new agents there and raise `VERSION` in `engine.js`, which makes the server rebuild stored matches while Riot still has them.
- Meters assume one map unit is a centimeter. The checker tests this.

## Riot's rules (checked December 28, 2026)

- Showing a player their own match history and stats after Riot Sign On is an approved use. Feedback after a game is allowed; live instructions during one are not.
- No skill rating or rank estimate. The page has none.
- No other player is named or listed. They count only toward averages.
- Tips are options, not one correct answer, because products may not remove decisions from the player.
- New features must be audited through the product's portal page, and a key covers only the use case in its description.

Sources: [general policies](https://developer.riotgames.com/policies/general), [VALORANT docs](https://developer.riotgames.com/docs/valorant), [VALORANT API policy](https://support-developer.riotgames.com/hc/en-us/articles/22698769097107-VALORANT), [FAQs](https://developer.riotgames.com/docs/faqs).

## Going live, in order

1. Update the application in Riot's portal: the new name and the ranked habits feature ([answers](riot-application.md)).
2. Wait for approval of the key and the RSO client.
3. Run `check-match.mjs` on your own matches and fix anything it marks CHECK.
4. Deploy the server with sign-in off, then test it with your own account ([steps](../server/README.md)).
5. Put the server's address in `site/habits/config.js` and link the page from the other pages' menus.

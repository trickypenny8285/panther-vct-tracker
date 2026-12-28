# How far to trust each habit check

Tested December 28, 2026 on about 12,500 made-up players. Real ranked matches haven't been tested, because that needs Riot's key. The simulator is simpler than real play, so treat these as best-case numbers.

**Trust a clear habit more than a missing one.** A player with no habit was wrongly shown a clear one 1.6% of the time in messy lobbies. But at 40 matches most checks miss a medium habit, so the page now says "Can't tell" instead of "No sign of a problem".

## What each check can do

"Medium" and "strong" are the habits planted in the simulator, with the resulting rates. "Found" means shown as clear or possible.

| Check | Medium, found at 40 / 100 matches | Strong, found at 40 / 100 matches | Verdict |
|---|---|---|---|
| Dying untraded | 75% vs 63%: 99% / 100% | 88% vs 63%: 100% / 100% | Reliable |
| Dying far from teammates | 31% vs 25%: 51% / 90% | 37% vs 25%: 99% / 100% | Reliable for a strong habit, if Riot sends positions |
| Buying out of step | 5% vs 2%: 63% / 96% | 8% vs 2%: 100% / 100% | Reliable for a strong habit |
| Dying first | 13% vs 10%: 37% / 54% | 17% vs 10%: 86% / 98% | Good for a strong habit, but your agent can cause it |
| Losing to a save | 45% vs 33%: 33% / 65% | 63% vs 35%: 96% / 100% | Finds only big gaps |
| Losing on one map | 60% vs 50%: 18% / 53% | 71% vs 50%: 63% / 98% | Finds only big gaps, needs 100 matches |
| Dying with a big lead | 28% vs 24%: 14% / 43% | 33% vs 24%: 63% / 99% | Needs 100 matches |
| Quiet attack rounds | 26% vs 22%: 15% / 33% | 30% vs 22%: 55% / 95% | Needs 100 matches |
| Quiet defense rounds | 25% vs 22%: 11% / 31% | 30% vs 22%: 56% / 95% | Needs 100 matches |
| Losing after planting | 37% vs 32%: 11% / 26% | 43% vs 32%: 54% / 88% | Needs 100 matches, and it's a team result |
| Losing after the first kill | 36% vs 33%: 11% / 9% | 40% vs 33%: 35% / 76% | Weak, and it's a team result |
| Playing four or more in a row | 26% vs 23%: 9% / 28% | 31% vs 23%: 45% / 89% | Weak |
| Playing on after two losses | 26% vs 23%: 1% / 18% | 31% vs 23%: 9% / 50% | Weak |
| Giving the first kill back | 44% vs 40%: 8% / 13% | 48% vs 40%: 17% / 41% | Weak, too few first kills to judge |
| Dying right after the plant | 22% vs 20%: 6% / 20% | 24% vs 19%: 16% / 39% | Weak, too few plants to judge |

The weak checks rarely raise a false alarm. They just stay quiet when they shouldn't, so read nothing into their silence.

## False alarms

Share of players with no habit who were shown a "clear" one, at 40 matches unless noted:

| Lobby | Wrongly shown a clear habit |
|---|---|
| Even lobbies | 0.5% |
| 8 to 12 matches | 2.3% |
| 100 matches | 0% of 150 |
| Plays every role | 0% of 200 |
| One main agent, a few games on others | 1.0% |
| Players who differ a lot from each other | 1.0% |
| Same friend in the same role every match | 1.0% |
| Much weaker friend every match | 2.5% |
| Maps that favor one side by a lot | 1.0% |
| One-sided matches | 1.0% |
| Someone does nothing in 1 of 4 matches | 0% of 200 |
| Revives in 4 of 10 rounds | 1.0% |
| Missing positions, missing money, early endings | 1.5% |
| A mix of the above | 1.6% (800 players) |
| A mix, with 8 to 15 matches | 3.0% |
| Agent that goes first more than others in its role | 4.0% |
| Player much weaker than the lobby | 6.5% |

Most rows are 200 players, so each is good to within about 2 points. "Possible" is looser: about one is listed for every three players with no habit.

## What was wrong, and what changed

| Problem | Before | After |
|---|---|---|
| A clear habit shown to players with none, mixed lobbies | 11.0% | 1.6% |
| "Possible" habits per player with none, mixed lobbies | 1.58 | 0.32 |
| Queueing with the same friend in the same role made you look like you die first | 49% of players | 0.5% |
| Checking after every match for 40 matches shows a false clear habit at some point | 35% | 8% |
| Trying every filter shows a false clear habit somewhere | 40% (after the other fixes) | 6.3% |
| Getting better or worse shown when nothing changed, mixed lobbies | 14.0% (at an already tighter setting) | 2.9% |

- **Friends:** players in your party no longer count toward the average you're compared with.
- **Size:** a clear habit must now be reliably bigger than a small gap: a tenth of the comparison rate, or 3 points if that is less.
- **Rounds lost:** removed. The page said dying first cost the sample player about 17 rounds. In a simulation where dying first cost nothing, that formula still claimed 11.5 rounds. The page now shows how many extra times it happened, and the win rates with and without it.

The cost of fewer false alarms is that fewer real habits are called clear. In mixed lobbies at 40 matches, a strong "dying first" habit went from 71% to 51% marked clear, with 86% still shown as clear or possible.

## What it still can't tell you

- **Why:** a gap can come from your agent, your teammates or your level. A player far below the lobby looks quiet and dies first without one specific mistake.
- **Exact size:** a habit found early looks bigger than it is. A medium "dying first" habit marked clear at 40 matches looked 2.8 times its real size on average.
- **Agent style:** how much agents differ within a role was a guess here. Real matches have to settle it.

## What pro play adds

The [pro round study](https://github.com/trickypenny8285/panther-vct-tracker/pull/16) covers 101,012 pro rounds. It shows links, not causes, and it may not carry over to ranked.

- The opening kill swings a pro round by about 43 points, so first deaths are worth watching as a team. It doesn't show that one player's habit costs that much.
- Strong pro teams beat weak ones by only about 3 points at closing 5v4s, and 2.6 points after planting. The checks here need gaps of roughly 7 to 10 points at 100 matches. They can catch a serious problem after the first kill or plant, not a normal difference between teams.

## Running it again

`node tests/habits/stress.js` takes about 15 minutes and prints every number in the first two tables. The "before" figures come from the same kinds of players run on the December 28 morning version, 200 to 600 players each.

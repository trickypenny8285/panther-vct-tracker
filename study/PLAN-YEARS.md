# Repeating the study on 2022 to 2025

Written and committed on 2026-12-28 before any result was computed. Seen beforehand: row counts, which fields are
filled in which year, and how rounds ended. It follows `PLAN.md`. 2026 is left to the main study, so its held-back
matches are not touched here.

## Data
The final GRID records already saved by the win-probability work, so nothing is downloaded. What GRID did not record
is left blank, not guessed: opening kills start in the middle of 2024, orbs in late 2024, patch numbers in September 2024.

A map counts if its score is a legal final score, its rounds add up to that score, sides swap at half-time, both teams
have five known agents, it isn't a repeat of another map in the series, and it isn't a test or show match.

## Split
30% of series are held back by a hash of the series id. Results are shown for both parts, and verdicts use only the
held-back part.

## What is too thin to show
A figure is left out unless it has at least 300 rounds (60 maps for map-level figures) from at least 20 series, and
its 95% range is no wider than 5 points either way. A verdict also needs enough data to see an effect of the size
found over all years: if the standard error is above that size divided by 2.8 (80% power), the verdict is "too few
rounds", not "failed". "No effect" claims need a standard error under 0.7 points.

## Tests
Rows are rounds (or maps), errors are clustered by series, and every model allows for map, side and team strength.
Strength is one rating per team per year, fitted without the series being rated (10 folds, ridge). Effects are in
percentage points for evenly rated teams.

| Id | Claim | Measure | Expected |
|---|---|---|---|
| pistol_next | Pistol winner wins rounds 2 and 3 of the half | win rate minus 50 | above 0 |
| pistol_late | That edge is gone in rounds 5 to 12 of the half | win rate minus 50 | within 2 |
| opening | Opening kill swings the round | attack win rate with it minus without it | above 0 |
| plant_behind | Planting after losing the opening duel | attack win rate, plant minus no plant | above 0 |
| saving | Survivors of a lost round help the next one | points per survivor, regulation, same half | above 0 |
| momentum | Three wins in a row add nothing | winners of the last round: streak of 3+ minus shorter, rounds 5 to 12 of the half | within 2 |
| two_duelists, two_controllers, no_sentinel | Team makeup hardly matters | round share, team with it minus team without | within 2 |
| agents | Best and worst agent-map picks repeat | the 10 clearest cells from the exploring part, signed, on held-back maps | above 0 |
| orbs | More ult orbs than the opponent in a round | win rate over the next three rounds of the half, allowing for who won the round | above 0 |

`PLAN.md` also lists copying the other team's agents. Both teams share that trait, so it can't move round share either
way. It is not tested.

Comebacks from 3-9, 4-8 and 5-7 are described next to coin-flip rounds, with no verdict.

Team habits (opening kill rate, 5v4 conversion, 4v5 steals, plant rate, post-plant, retakes, pistols) use teams with 10
or more maps in a year. Two numbers each: how well odd and even maps agree, and the link between the habit in one half
of a team's series and strength in the other half. A year needs 30 teams. The held-back split isn't used, since the
two halves already are separate matches.

## Verdicts
- Effect claims hold in a year if the held-back part has the expected direction and a Holm-corrected p under 0.05
  (corrected over that year's claims).
- "No effect" claims hold if the 95% range on held-back matches stays within 2 points. They fail if the range is
  wholly outside. Otherwise they are unclear.
- "Holds in every year" means it holds in every year with enough data, and in at least two years.
- Patches: each claim is estimated per recorded patch, using all its matches, where the "too thin" rule allows it. A
  finding is called patch-dependent only if patches differ more than luck allows (Cochran's Q, Holm-corrected).
  Otherwise differences between patches are treated as noise. Years are compared the same way.

## Extra checks
Within-map comparison (each map as its own baseline) for opening, plant_behind and saving; tier 1 against tier 2; and
made-up seasons with no effect and with a known effect, to prove the code finds only what is there.

## Changes
Made on 2026-12-28 after seeing the first results. The estimates and ranges did not change, only the labels.

1. Agents: "enough data" is now judged against the effect the exploring part promised (about 3 points), not against the
   effect found over all years. The latter is near zero exactly when the claim is wrong, so the old rule could never
   say "fails".
2. A result that passes its test holds, even if its standard error misses the 80% power line. Power only explains a
   miss. This moves "saving" in 2023 and 2025 from "too few rounds" to "holds".
3. "Too few rounds" now only means that the figure itself is too thin to show. An effect too small to confirm or rule
   out is "unclear", and counts against "holds in every year".

# Part two: the 2026 findings, tested on earlier years

Written and committed on 2026-12-28, after reading the 2026 report and before running this. The 2026 study defined some
claims differently (it looks at rounds 2 and 3 apart, for example), so its own 30 claims are now run on earlier years
with its own code, unchanged (`claims.py`, `questions.py`).

- The claims come from the first 70% of 2026. No earlier match helped to form them, so every match of 2022 to 2025 is
  a new match, and each year is tested whole. Team strength is fitted within each year.
- Verdict per year, by the 2026 rule: right direction and p under 0.05 after a Holm correction over that year's claims,
  or, for "no effect" claims, a 95% range inside 2 points. I add two labels for a miss: "too few" when the figure rests on
  fewer than 1,000 rounds (60 maps for map counts) or 20 series, and "unclear" when the standard error is above the 2026
  effect divided by 2.8, so that a real effect of that size could have been missed. A "no effect" claim fails only if
  its range is wholly outside 2 points; otherwise it is unclear.
- "Holds in every year" means it held up on the held-back 2026 matches and holds in every earlier year with enough
  data, and there is at least one such year. "Too few" years are named, not counted.
- Check on the reading code: the same path is run on 2026 and has to give the published 2026 numbers.

Changes after the first run: the agent pattern counts agent-and-map pairs, not rounds, so the 1,000-round rule had
wrongly labelled it "too few". It is now judged by its range like the rest. The findings that held up in every year were also
compared patch by patch, 2026 included, with the rule from part one, and rates over all five years were added for the site.

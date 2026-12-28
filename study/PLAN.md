# Analysis plan

Written and committed on 2026-12-28 while the data was still downloading, before any result was
seen (only the raw records of two series had been opened, to check which fields exist). Anything
added later is listed under "Changes" and labelled as exploratory in the report.

## Question
What is linked to winning rounds and maps in 2026 pro VALORANT, after allowing for team strength
and luck, and which of it can a college team practice?

Out of scope: predicting series, live win chances (a separate project), vetoes, ults and money
(too little data).

## Data
GRID's final record of every 2026 series. A map counts only if its record fits the rules of the
game (the tracker's own checks), both teams have five known agents, and it isn't a test match or
showmatch. Per round: side, winner, how it ended, opening kill, plant, defuse, orbs, kills,
survivors, weapon of each kill, damage.

## Held-back matches
Series are split by a hash of their id: 30% are held back, 70% are used to explore. A whole series
is always on one side. Every claim in the report shows both numbers. The held-back part is looked
at once, after the claims and their direction are written down in `claims.py`.

## Separating an effect from team strength
- Strength: a ridge model of round share per map, with one rating per team. A series is always
  rated by a model that never saw that series (10 folds).
- Round-level effects: regress the round result on the event, with map-by-side effects and the
  strength gap, one row per round. Errors are clustered by series.
- Map-level effects: the same with one row per map.
- Within-team check: where possible repeat inside the same map (each map its own baseline), which
  removes anything fixed about the two teams that day.
- Few-game cells (agent on map, team habits) are shrunk toward the average.

## Claims to test
1. Pistol: the winner wins rounds 2 and 3 far above expectation. The edge is gone by rounds 5 to
   12 (placebo: a lasting edge would mean we only measured team strength).
2. Opening kill: the size of the edge on attack and on defense, and by map.
3. Plant: attackers who lose the opening duel but still get the plant win much more often than
   those who don't. Planting is partly a result of already winning the round, so this is a
   benchmark, not proof.
4. Saving: after a lost round, more survivors are linked to winning the next one.
5. Momentum: three round wins in a row add nothing once strength, side and the economy after a
   pistol are allowed for.
6. Team makeup: two duelists, two controllers, no sentinel, and copying the other team's agents
   have no effect on round share larger than 2 points.
7. Agents by map: the best and worst agent-map picks found in the exploring part keep their
   direction in the held-back part.
8. Comebacks: how often a team behind 3-9, 4-8 or 5-7 at half-time wins, next to what coin-flip
   rounds would give.
9. Orbs: taking more ult orbs than the other team in a round is linked to winning later rounds.
10. Which habits separate strong teams: for opening kill rate, 5v4 conversion, 4v5 steals, plant
    rate, post-plant, retake and pistols, (a) do a team's odd and even maps agree, and (b) does it
    go with strength measured on other series?

Claims are judged on the held-back part with a Holm correction across the whole list. "Held up"
means same direction and corrected p < 0.05. For the "no effect" claims it means the 95% interval
stays inside 2 points of round share.

## Changes
Made on 2026-12-28 after looking at the exploring part and before the held-back part was opened.
- Claim 1 was wrong about round 3: the pistol winner loses it more often than not. The claim to test
  now says so, and round 4 was added.
- Claim 5: a win is followed by a win a little more often than chance (one-round streaks). Tested as
  "+". The original "no momentum" claim stays for three wins in a row. Both use a shuffle of the
  rounds inside each half instead of a regression, because regressing on a team's own earlier
  rounds is biased in short sequences.
- Claim 6: "copying the other team's agents" was dropped. It is the same for both teams, so it can't
  move round share. Two or more initiators was added because it stood out ("-").
- Claim 10: ratings now come from a separate half of the series (the first version let a team's own
  results into both sides of the comparison), and the question became how much of the gap between
  good and weak teams comes from opening duels and how much from play after them.
- Added from exploring: extra rounds after a pistol, kills in a lost round 2, planting in a lost
  round, attackers' and defenders' conversion, three map sides, and which side to have second when
  trailing.
- The full list and directions are in `claims.py`. The commit that adds this section comes before
  the held-back run.

Made after the held-back run:
- Rounds are numbered by order. One exploring map skipped a number, which put a round in the wrong
  place.
- A round where the spike went off or was defused now always counts as planted. A few dozen rounds
  were missing the plant.
- The claims were run again after these fixes. No verdict changed.

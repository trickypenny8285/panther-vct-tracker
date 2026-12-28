# Ask pro VALORANT stats

A page where you type a question in plain English and get the figure, its likely range, the number of rounds behind it, and how the question was read. No AI runs when you ask, so a question costs nothing.

**This page carries the match records, so it is private and not part of the public site.** The tracker workflow only publishes `site/`. The page needs `data.json`, which holds GRID's records round by round, with team and player names. The project doesn't redistribute raw data, so never commit that file or put it on the public site. The copy at ask.mossmaiolo.com keeps the records on its server and sends answers only: see [public/README.md](public/README.md).

## How a question becomes an answer

1. `parse.js` turns the words into a query. Every word must be understood. If one is left over, there is no answer, because a skipped word gives the right number for the wrong question.
2. `engine.js` counts the rounds or maps that fit and works out the likely range (95%). Rounds from one series aren't independent, so the range comes from how much whole series differ.
3. `answer.js` words the result. The sentence under the figure is written from the query and not from your words, so it shows a misreading.

Rules it follows:

- No figure when the range reaches more than 10 points either way, or with fewer than 10 series.
- Rounds where both teams fit the description (both play Jett) are left out of win rates, because one of them always wins.
- A question with more than one sensible meaning gets each answer. "Win after losing pistol" gives the next round, the rest of the half and the map.
- In a ranking, it says which gaps could be luck, allowing for the number of pairs compared.

## Use it

```sh
python -m study.fetch RAW          # from the round-winning study; needs GRID_API_KEY
python -m ask.build RAW ask        # writes ask/data.json (ignored by git)
python -m http.server -d ask       # then open http://localhost:8000
node ask/cli.js ask/data.json "retake win rate on Haven"
```

For a question the page can't read, write the query yourself: `node ask/cli.js ask/data.json --query '{"unit":"round","outcome":"win","where":{"maps":["Haven"],"r":{"side":1,"plant":1}}}'`. The conditions are `ROUND`, `MAP` and `mapTest` in `engine.js`.

## Checks

`python -m ask.check RAW ask/data.json` counts everything again from GRID's records with separate code. On 2026-12-28:

- 130 questions with hand-written answers: all match (243 figures).
- 85 questions it shouldn't answer: none got a figure.
- 116 of those questions again with a meaningless phrase added: all refused.

`tests/test_ask.py` runs a smaller version on made-up matches.

The questions were written by the same author as the parser, so expect real questions it refuses or reads differently. Check the sentence under the figure. When it misreads one, add the question to `check.py` with its answer, then fix `parse.js`.

## What the data can't answer

Money and buys, ults and abilities, sites and positions, trades, clutches, and timing inside a round aren't in GRID's records of past matches. VCT Pacific Stage 1 2026 isn't in GRID's list. It covers 2026 only.

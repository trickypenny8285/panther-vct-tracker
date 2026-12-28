-- One row per signed-in player. Riot tokens are never stored.
CREATE TABLE players (
  id INTEGER PRIMARY KEY,
  puuid TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  shard TEXT NOT NULL,
  created INTEGER NOT NULL,
  seen INTEGER NOT NULL,              -- last visit; idle accounts are deleted after 12 months
  checked INTEGER NOT NULL DEFAULT 0, -- last time every match was up to date
  busy INTEGER NOT NULL DEFAULT 0     -- a refresh is running until this time
);
CREATE TABLE sessions (
  hash TEXT PRIMARY KEY,              -- SHA-256 of the cookie, so a leaked table can't sign anyone in
  player_id INTEGER NOT NULL REFERENCES players(id) ON DELETE CASCADE,
  expires INTEGER NOT NULL
);
CREATE INDEX sessions_player ON sessions(player_id);
-- What engine.js keeps from one match: counts, with no other player's id, name or agent.
-- digest is NULL for a match that can't be used, so it isn't fetched again.
CREATE TABLE matches (
  player_id INTEGER NOT NULL REFERENCES players(id) ON DELETE CASCADE,
  match_id TEXT NOT NULL,
  start INTEGER NOT NULL,
  version INTEGER NOT NULL,
  digest TEXT,
  PRIMARY KEY (player_id, match_id)
);
-- Shared by everyone: Riot's names for agents and maps, and when to stop calling Riot.
CREATE TABLE shared (key TEXT PRIMARY KEY, value TEXT NOT NULL, until INTEGER NOT NULL);

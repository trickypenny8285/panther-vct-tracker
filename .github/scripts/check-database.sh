#!/usr/bin/env bash
# Compare the restored database with what the site shows now and with the monthly snapshot.
#   check-database.sh [database]
# A database that was lost or emptied looks like a normal run otherwise: it would be published,
# saved as the newest copy, and would push the good backups out. This never fails. It adds one of
# these to $GITHUB_ENV for the rest of the job:
#   DB_SMALLER=lost   much less than before: record live matches, but publish nothing and save under another name
#   DB_SMALLER=some   live records are missing: carry on, and mark the run as failed
#   DB_ACCEPTED=true  less than before, and ACCEPT=true says to carry on with it
set -uo pipefail
db=${1:-data/tracker.db}
args=(backup/stats.json)

url=${SITE_DATA_URL:-}
if [ -z "$url" ]; then
  site=$(gh api "repos/${GITHUB_REPOSITORY}/pages" --jq .html_url 2>/dev/null || true)
  if [ -n "$site" ]; then url="${site%/}/data.json"; fi
fi
if [ -n "$url" ] && curl -fsSL --max-time 30 -o live-site.json "$url"; then
  args+=(--site live-site.json)
else
  echo "Could not read the live site's data; comparing with the monthly snapshot only."
fi

code=0
python -m tracker --db "$db" floor "${args[@]}" > floor.json || code=$?
if [ "$code" = 0 ]; then
  echo "The database holds at least what it did before: $(jq -c .counts floor.json)"
  exit 0
fi
if [ "$code" = 3 ] || [ "$code" = 4 ]; then
  jq -r '.missing[] | "Missing: " + .' floor.json
else
  echo "The database can't be read."   # treat it like a lost one
  code=3
  # Collecting and live capture can't start on a damaged file. Without it they begin a new one.
  if [ -f "$db" ] && ! python -c 'import sqlite3, sys
sys.exit(sqlite3.connect(sys.argv[1]).execute("PRAGMA quick_check").fetchone()[0] != "ok")' "$db" 2>/dev/null; then
    echo "The file is damaged. It is moved out of the way, and this run starts with an empty database."
    mv "$db" "$db.damaged"
  fi
fi

if [ "${ACCEPT:-}" = "true" ]; then
  echo "::warning::The database holds less than before. Carrying on with it, as asked."
  echo "DB_ACCEPTED=true" >> "$GITHUB_ENV"
elif [ "$code" = 4 ]; then
  echo "::error::Live records that the site showed are missing from the database (listed in the \"Compare the database\" step). They can't be collected again. The run carries on with what is left."
  echo "DB_SMALLER=some" >> "$GITHUB_ENV"
else
  echo "::error::The saved database is gone or holds much less than before (listed in the \"Compare the database\" step). Nothing is published and the site stays as it is. This run still records live matches, saved under another name. To carry on with a new database, start this workflow by hand with \"accept_smaller_database\" ticked and a backfill date."
  echo "DB_SMALLER=lost" >> "$GITHUB_ENV"
fi
exit 0

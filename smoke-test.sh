#!/usr/bin/env bash
# Live smoke test for the Prospect Discovery API.
# Requires the server already running on http://127.0.0.1:4000
# (start it with the real keys sourced from the test-2 .env, e.g.:
#   set -a; source ../dxora-link-analysis/.env; set +a
#   TEST_MODE=0 .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 4000)
# Saves one JSON file per query plus a summary log.
set -u
BASE="${BASE:-http://127.0.0.1:4000}"
OUTDIR="$(dirname "$0")/live-smoke-test"
mkdir -p "$OUTDIR"
LOG="$OUTDIR/smoke-test.log"

: > "$LOG"
echo "Prospect Discovery live smoke test — $(date -u +%Y-%m-%dT%H:%M:%SZ)" | tee -a "$LOG"
echo "Base URL: $BASE" | tee -a "$LOG"

run_query() {
  local slug="$1" query="$2"
  echo "--- $slug: $query" | tee -a "$LOG"
  local start end elapsed code
  start=$(date +%s)
  code=$(curl -s -o "$OUTDIR/$slug.json" -w "%{http_code}" --max-time 300 \
    -H 'Content-Type: application/json' \
    -d "{\"query\": \"$query\"}" "$BASE/prospect-discovery")
  end=$(date +%s)
  elapsed=$((end - start))
  echo "  HTTP $code in ${elapsed}s" | tee -a "$LOG"
  if [ "$code" = "200" ]; then
    .venv/bin/python - "$OUTDIR/$slug.json" <<'EOF' | tee -a "$LOG"
import json, sys
d = json.load(open(sys.argv[1]))
print(f"  total_prospects: {d['total_prospects']}")
print(f"  provider: {d['meta']['provider']} model: {d['meta']['model']} "
      f"mock: {d['meta']['mock']} understanding_source: {d['meta']['understanding_source']}")
print(f"  search_backend: {d['meta']['search_backend']} "
      f"cost_usd: {d['meta'].get('estimated_cost_usd')}")
for name, st in sorted(d['meta']['platforms'].items()):
    print(f"  platform {name}: {st['status']} ({st['results']} results)")
for p in d['prospects']:
    plats = ",".join(sorted({l['platform'] for l in p['social_link']}))
    print(f"  - {p['name']} [{plats}] score={p['relevance_score']}")
EOF
  else
    echo "  FAILED — see $OUTDIR/$slug.json" | tee -a "$LOG"
  fi
}

run_query football-washington-dc "Football lovers in Washington DC in USA"
run_query digital-marketing-new-york "Digital marketing agency owners in New York USA"
run_query startup-founders-london "Startup founders in London UK"
run_query cricket-ahmedabad "Cricket lovers in Ahmedabad India"
run_query restaurant-dubai "Restaurant owners in Dubai UAE"

echo "Done. Responses in $OUTDIR" | tee -a "$LOG"

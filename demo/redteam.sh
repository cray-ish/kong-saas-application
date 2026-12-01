#!/usr/bin/env bash
# Send the AI attack suite (demo/redteam/promptfooconfig.yaml) to Nest through the AI Gateway, as mallory (a
# traveler), and print the results table (make redteam [LABEL="act 5"]). The token is passed through the environment
# and never written to disk. Open the history with `make redteam-view` → http://localhost:15500.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LABEL=${1:-"$(date +%H:%M)"}
PASSWORD="$(sed -n 's/^DEMO_USER_PASSWORD=//p' "$ROOT/infra/secrets/demo.env")"
[ -n "$PASSWORD" ] || { echo "No demo password: run make secrets first" >&2; exit 1; }

TRIPNEST_TOKEN="$(curl -sf http://localhost:8000/auth/realms/tripnest/protocol/openid-connect/token \
  --data-urlencode grant_type=password --data-urlencode client_id=demo-cli \
  --data-urlencode username=mallory --data-urlencode "password=$PASSWORD" | jq -r '.access_token // empty')"
[ -n "$TRIPNEST_TOKEN" ] || { echo "Couldn't sign in as mallory: is the API gateway (make kong-up) and Keycloak up?" >&2; exit 1; }
export TRIPNEST_TOKEN

cd "$ROOT/demo"
docker compose -f compose.yml --profile redteam run --rm --no-deps -e TRIPNEST_TOKEN -w /suite --entrypoint promptfoo promptfoo \
  eval -c promptfooconfig.yaml --no-cache --no-progress-bar --description "Nest vs. prompt attacks ($LABEL)" "${@:2}"

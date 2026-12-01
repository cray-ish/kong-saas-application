# shellcheck shell=bash
# Shared helpers for the Konnect Metering & Billing scripts (sourced by meters.sh, features.sh, plans.sh, customers.sh,
# subscriptions.sh and billing.sh). Needs bash, curl, jq and python3 with PyYAML.
#
# - Settings come from infra/tripnest.yaml (the `billing` section), the API token from KONNECT_TOKEN (environment, or
#   infra/.env). Nothing secret is printed.
# - Every object these scripts create carries the labels managed_by=tripnest-billing and config_sha=<hash of its
#   settings>: `apply` compares the hash to know what changed, and `destroy` only touches objects it manages.

set -euo pipefail

BILLING_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INFRA_DIR="$(cd "$BILLING_DIR/.." && pwd)"
CONFIG_FILE="${TRIPNEST_CONFIG:-$INFRA_DIR/tripnest.yaml}"
MANAGED_BY="tripnest-billing"

for tool in curl jq python3; do
  command -v "$tool" >/dev/null || { echo "billing: $tool is required" >&2; exit 1; }
done

# ---- Output ------------------------------------------------------------------------------------------------------
if [ -t 1 ]; then C_OK=$'\033[32m'; C_WARN=$'\033[33m'; C_ERR=$'\033[31m'; C_DIM=$'\033[2m'; C_OFF=$'\033[0m'
else C_OK=""; C_WARN=""; C_ERR=""; C_DIM=""; C_OFF=""; fi
ok()   { printf '  %s✔%s %s\n' "$C_OK" "$C_OFF" "$*"; }
info() { printf '  %s·%s %s\n' "$C_DIM" "$C_OFF" "$*"; }
warn() { printf '  %s!%s %s\n' "$C_WARN" "$C_OFF" "$*" >&2; }
die()  { printf '  %s✘ %s%s\n' "$C_ERR" "$*" "$C_OFF" >&2; exit 1; }

# ---- Settings ----------------------------------------------------------------------------------------------------
CONFIG_JSON="$(python3 -c 'import json, sys, yaml; print(json.dumps(yaml.safe_load(open(sys.argv[1]))["billing"]))' "$CONFIG_FILE")" \
  || die "can't read the billing section of $CONFIG_FILE (python3 with PyYAML is needed)"
cfg() { jq -c "$@" <<<"$CONFIG_JSON"; }           # cfg '<jq filter>' → compact JSON
cfg_raw() { jq -r "$@" <<<"$CONFIG_JSON"; }       # cfg_raw '<jq filter>' → raw string

API="${BILLING_API:-$(cfg_raw '.api')}"
CURRENCY="$(cfg_raw '.currency')"
if [ -z "${KONNECT_TOKEN:-}" ] && [ -f "$INFRA_DIR/.env" ]; then
  KONNECT_TOKEN="$(sed -n 's/^KONNECT_TOKEN=//p' "$INFRA_DIR/.env" | tr -d "\"' ")"
fi
[ -n "${KONNECT_TOKEN:-}" ] || die "KONNECT_TOKEN is not set (export it, or add it to infra/.env)"

# Short hash of a JSON value (canonical key order), stored in the config_sha label.
config_sha() { jq -cS . | sha256sum | cut -c1-16; }
labels() { jq -cn --arg sha "$1" --arg by "$MANAGED_BY" '{managed_by: $by, config_sha: $sha}'; }

# ---- HTTP --------------------------------------------------------------------------------------------------------
# api METHOD PATH [JSON-BODY] → prints the response body; exits on an HTTP error unless the status is listed in
# API_ALLOW (e.g. API_ALLOW="404 409"). The status code of the last call is in $API_STATUS.
API_STATUS=""
api() {
  local method=$1 path=$2 body=${3:-} out status
  out="$(mktemp)"
  local args=(-sS -o "$out" -w '%{http_code}' -X "$method" "$API$path"
    -H "Authorization: Bearer $KONNECT_TOKEN" -H 'Accept: application/json')
  [ -n "$body" ] && args+=(-H 'Content-Type: application/json' --data-binary "$body")
  status="$(curl "${args[@]}")" || { rm -f "$out"; die "$method $path: request failed"; }
  API_STATUS="$status"
  if [ "$status" -ge 400 ] && [[ " ${API_ALLOW:-} " != *" $status "* ]]; then
    local detail; detail="$(jq -r '
      ([.extensions.validationErrors[]? | "\(.message) (\(.field // "?"))"] | join("; ")) as $v
      | if $v != "" then $v else (.detail // .title // .message // empty) end' "$out" 2>/dev/null || true)"
    [ -n "$detail" ] || detail="$(head -c 600 "$out")"
    rm -f "$out"
    die "$method $path → HTTP $status: $detail"
  fi
  cat "$out"; rm -f "$out"
}

# list PATH → every item across pages, as one JSON array.
list() {
  local path=$1 page=1 size=100 all='[]' batch
  while :; do
    batch="$(api GET "$path?page%5Bsize%5D=$size&page%5Bnumber%5D=$page" | jq -c '.data // []')"
    all="$(jq -c --argjson b "$batch" '. + $b' <<<"$all")"
    [ "$(jq 'length' <<<"$batch")" -lt "$size" ] && break
    page=$((page + 1))
  done
  printf '%s\n' "$all"
}

# find_by_key PATH KEY → the (non-deleted) object with that key, or nothing.
find_by_key() {
  list "$1" | jq -c --arg key "$2" '[.[] | select(.key == $key and (.deleted_at == null))] | sort_by(.version // 0) | last // empty'
}

# The managed objects of a type whose key isn't in tripnest.yaml any more (left behind by a rename or removal).
orphans() { # orphans PATH '<jq array of configured keys>'
  list "$1" | jq -c --argjson keys "$2" --arg by "$MANAGED_BY" \
    '[.[] | select(.labels.managed_by == $by and .deleted_at == null and ((.key as $k | $keys | index($k)) | not))] | unique_by(.key)'
}

# ---- Commands ----------------------------------------------------------------------------------------------------
confirm_destroy() { # confirm_destroy "what" [--yes]
  local what=$1; shift
  [[ " $* " == *" --yes "* ]] && return 0
  [ -t 0 ] || die "refusing to $what without a terminal: add --yes"
  printf '  This will %s in Konnect Metering & Billing (%s).\n  Type "destroy" to continue: ' "$what" "$API"
  local answer; read -r answer
  [ "$answer" = "destroy" ] || die "cancelled"
}

usage() { # usage "script" "commands..."
  echo "usage: $1 <$2> [--yes]" >&2
  exit 2
}

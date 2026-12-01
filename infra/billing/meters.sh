#!/usr/bin/env bash
# Meters: what Konnect counts from the gateways' usage events (billing.meters in infra/tripnest.yaml).
#
#   meters.sh apply     create missing meters; update name/description/dimensions of changed ones
#   meters.sh status    show each meter, and managed meters no longer in tripnest.yaml
#   meters.sh destroy   delete the meters in tripnest.yaml (features using them must go first: features.sh destroy)
#
# A meter's event_type, aggregation and value_property can't be changed in Konnect. Changing them in tripnest.yaml
# needs the meter deleted and created again (it then only counts new events).
source "$(dirname "$0")/lib.sh"

PATH_METERS=/meters
KEYS="$(cfg '.meters | keys')"

desired() { # desired KEY → the create request body
  cfg --arg k "$1" '.meters[$k] as $m | {
      key: $k, name: $m.name, description: ($m.description // null), event_type: $m.event_type,
      aggregation: $m.aggregation, value_property: ($m.value_property // null), dimensions: ($m.dimensions // {})
    } | with_entries(select(.value != null))'
}

apply() {
  echo "meters"
  for key in $(jq -r '.[]' <<<"$KEYS"); do
    local body sha current
    body="$(desired "$key")"; sha="$(config_sha <<<"$body")"
    current="$(find_by_key "$PATH_METERS" "$key")"
    if [ -z "$current" ]; then
      api POST "$PATH_METERS" "$(jq -c --argjson l "$(labels "$sha")" '. + {labels: $l}' <<<"$body")" >/dev/null
      ok "$key: created"
      continue
    fi
    if [ "$(jq -r '.labels.config_sha // ""' <<<"$current")" = "$sha" ]; then
      info "$key: up to date"; continue
    fi
    # Immutable parts: report, don't pretend to update them.
    local drift
    drift="$(jq -rn --argjson d "$body" --argjson c "$current" '[ "event_type", "aggregation", "value_property"
      | select((($d[.] // null) | tostring) != (($c[.] // null) | tostring)) ] | join(", ")')"
    if [ -n "$drift" ]; then
      warn "$key: $drift changed, which Konnect can't update. Run: meters.sh destroy (after features.sh destroy), then apply"
      continue
    fi
    api PUT "$PATH_METERS/$(jq -r '.id' <<<"$current")" "$(jq -c --argjson l "$(labels "$sha")" \
      '{name, description, dimensions, labels: $l} | with_entries(select(.value != null))' <<<"$body")" >/dev/null
    ok "$key: updated"
  done
}

status() {
  echo "meters"
  local all; all="$(list "$PATH_METERS")"
  for key in $(jq -r '.[]' <<<"$KEYS"); do
    jq -r --arg k "$key" '[.[] | select(.key == $k and .deleted_at == null)] | last
      | if . == null then "  ✘ \($k): missing (run apply)" else "  ✔ \($k): \(.aggregation) of \(.event_type)\(if .value_property then " (\(.value_property))" else "" end)  id \(.id)" end' <<<"$all"
  done
  orphans "$PATH_METERS" "$KEYS" | jq -r '.[] | "  ! \(.key): managed but no longer in tripnest.yaml"'
}

destroy() {
  confirm_destroy "delete the meters $(jq -r 'join(", ")' <<<"$KEYS")" "$@"
  echo "meters"
  for key in $(jq -r '.[]' <<<"$KEYS"); do
    local current; current="$(find_by_key "$PATH_METERS" "$key")"
    [ -n "$current" ] || { info "$key: not there"; continue; }
    [ "$(jq -r '.labels.managed_by // ""' <<<"$current")" = "$MANAGED_BY" ] || { warn "$key: not created by these scripts, left alone"; continue; }
    API_ALLOW="404 409" api DELETE "$PATH_METERS/$(jq -r '.id' <<<"$current")" >/dev/null
    case "$API_STATUS" in
      409) warn "$key: still used by a feature, so Konnect keeps it. Run features.sh destroy first." ;;
      *) ok "$key: deleted" ;;
    esac
  done
}

cmd=${1:-}; shift || true
case "$cmd" in
  apply) apply ;; status) status ;; destroy) destroy "$@" ;;
  *) usage meters.sh "apply|status|destroy" ;;
esac

#!/usr/bin/env bash
# Features: what plans sell, each on a meter (billing.features in infra/tripnest.yaml).
#
#   features.sh apply     create missing features
#   features.sh status    show each feature and its meter, and managed features no longer in tripnest.yaml
#   features.sh destroy   delete the features in tripnest.yaml (plans using them must be archived first: plans.sh destroy)
#
# Konnect can't change a feature's name or meter after creation. When tripnest.yaml changes them (or the meter was
# re-created and has a new ID), apply says so: destroy the plans and the feature, then apply again.
source "$(dirname "$0")/lib.sh"

PATH_FEATURES=/features
KEYS="$(cfg '.features | keys')"

meter_id() { find_by_key /meters "$1" | jq -r '.id // empty'; }

desired() { # desired KEY → the create request body
  local key=$1 meter id
  meter="$(cfg_raw --arg k "$key" '.features[$k].meter')"
  id="$(meter_id "$meter")"
  [ -n "$id" ] || die "$key: meter $meter doesn't exist yet (run meters.sh apply first)"
  cfg --arg k "$key" --arg mid "$id" '.features[$k] as $f
    | {key: $k, name: $f.name, description: ($f.description // null), meter: {id: $mid}}
    | with_entries(select(.value != null))'
}

apply() {
  echo "features"
  for key in $(jq -r '.[]' <<<"$KEYS"); do
    local body sha current
    body="$(desired "$key")"; sha="$(config_sha <<<"$body")"
    current="$(find_by_key "$PATH_FEATURES" "$key")"
    if [ -z "$current" ]; then
      api POST "$PATH_FEATURES" "$(jq -c --argjson l "$(labels "$sha")" '. + {labels: $l}' <<<"$body")" >/dev/null
      ok "$key: created"
    elif [ "$(jq -r '.labels.config_sha // ""' <<<"$current")" = "$sha" ]; then
      info "$key: up to date"
    else
      warn "$key: its name or meter changed (or the meter was re-created), which Konnect can't update on a feature."
      warn "  Run: billing.sh destroy (or plans.sh destroy, then features.sh destroy), then billing.sh apply"
    fi
  done
}

status() {
  echo "features"
  local all meters; all="$(list "$PATH_FEATURES")"; meters="$(list /meters)"
  for key in $(jq -r '.[]' <<<"$KEYS"); do
    jq -r --arg k "$key" --argjson m "$meters" '[.[] | select(.key == $k and .deleted_at == null)] | last
      | if . == null then "  ✘ \($k): missing (run apply)"
        else (.meter.id as $id | ($m | map(select(.id == $id)) | first // null)) as $meter
          | if $meter == null then "  ! \($k): its meter no longer exists (re-create the feature)"
            else "  ✔ \($k): on meter \($meter.key)  id \(.id)" end end' <<<"$all"
  done
  orphans "$PATH_FEATURES" "$KEYS" | jq -r '.[] | "  ! \(.key): managed but no longer in tripnest.yaml"'
}

destroy() {
  confirm_destroy "delete the features $(jq -r 'join(", ")' <<<"$KEYS")" "$@"
  echo "features"
  for key in $(jq -r '.[]' <<<"$KEYS"); do
    local current; current="$(find_by_key "$PATH_FEATURES" "$key")"
    [ -n "$current" ] || { info "$key: not there"; continue; }
    [ "$(jq -r '.labels.managed_by // ""' <<<"$current")" = "$MANAGED_BY" ] || { warn "$key: not created by these scripts, left alone"; continue; }
    API_ALLOW="404" api DELETE "$PATH_FEATURES/$(jq -r '.id' <<<"$current")" >/dev/null
    ok "$key: deleted"
  done
}

cmd=${1:-}; shift || true
case "$cmd" in
  apply) apply ;; status) status ;; destroy) destroy "$@" ;;
  *) usage features.sh "apply|status|destroy" ;;
esac

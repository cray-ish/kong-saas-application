#!/usr/bin/env bash
# Plans: the price list, one per partner tier (billing.plans in infra/tripnest.yaml). Each plan has one monthly phase:
# a flat monthly fee (if any) plus one usage rate card per priced feature.
#
#   plans.sh apply     create and publish missing plans; when prices change, publish a new version
#                      (existing subscriptions stay on their version until subscriptions.sh apply moves them)
#   plans.sh status    show each plan's versions and their status
#   plans.sh archive   stop selling the plans: new subscriptions are refused, current ones keep running
#   plans.sh destroy   archive every version, then delete it (Konnect refuses while subscriptions use it:
#                      subscriptions.sh cancel first)
#
# Konnect keeps versions: a published plan can't be edited, so a change becomes version N+1.
source "$(dirname "$0")/lib.sh"

PATH_PLANS=/plans
KEYS="$(cfg '.plans | keys')"

versions() { # versions KEY → every non-deleted version of the plan, oldest first
  list "$PATH_PLANS" | jq -c --arg k "$1" '[.[] | select(.key == $k and .deleted_at == null)] | sort_by(.version)'
}

desired() { # desired KEY → the plan body (create / update)
  local key=$1 features='{}' fkey id
  for fkey in $(cfg_raw --arg k "$key" '.plans[$k].prices | keys[]'); do
    id="$(find_by_key /features "$fkey" | jq -r '.id // empty')"
    [ -n "$id" ] || die "$key: feature $fkey doesn't exist yet (run features.sh apply first)"
    features="$(jq -c --arg k "$fkey" --arg id "$id" '. + {($k): $id}' <<<"$features")"
  done
  cfg --arg k "$key" --arg cur "$CURRENCY" --argjson fid "$features" '
    .features as $feat | .plans[$k] as $p
    | {
        key: $k, name: $p.name, description: ($p.description // null), currency: $cur, billing_cadence: "P1M",
        phases: [{
          key: "monthly", name: "Monthly",
          rate_cards: (
            (if ($p.monthly_fee // 0) > 0 then [{
              key: "monthly_fee", name: "Monthly fee", billing_cadence: "P1M", payment_term: "in_advance",
              price: {type: "flat", amount: ($p.monthly_fee | tostring)}
            }] else [] end)
            + [ $p.prices | to_entries[] | .key as $f | .value as $price | $feat[$f] as $fc | {
                key: $f, name: $fc.name, feature: {id: $fid[$f]}, billing_cadence: "P1M",
                price: (if $price == 0 then {type: "free"} else {type: "unit", amount: ($price | tostring)} end)
              }
              + (if ($fc.price_per // 1) > 1 and $price > 0 then {unit_config: {operation: "divide",
                  conversion_factor: ($fc.price_per | tostring), display_unit: ($fc.unit // null)}} else {} end)
              + (if ($p.included[$f] // 0) > 0 then {discounts: {usage: ($p.included[$f] | tostring)}} else {} end)
            ]
          )
        }]
      } | with_entries(select(.value != null))'
}

publish() { api POST "$PATH_PLANS/$1/publish" >/dev/null; }

apply() {
  echo "plans"
  for key in $(jq -r '.[]' <<<"$KEYS"); do
    local body sha all latest status
    body="$(desired "$key")"; sha="$(config_sha <<<"$body")"
    body="$(jq -c --argjson l "$(labels "$sha")" '. + {labels: $l}' <<<"$body")"
    all="$(versions "$key")"; latest="$(jq -c 'last // empty' <<<"$all")"
    if [ -z "$latest" ]; then
      local created; created="$(api POST "$PATH_PLANS" "$body")"
      publish "$(jq -r '.id' <<<"$created")"
      ok "$key: created and published (version $(jq -r '.version' <<<"$created"))"
      continue
    fi
    status="$(jq -r '.status' <<<"$latest")"
    if [ "$(jq -r '.labels.config_sha // ""' <<<"$latest")" = "$sha" ] && [ "$status" = "active" ]; then
      info "$key: up to date (version $(jq -r '.version' <<<"$latest"))"; continue
    fi
    if [ "$status" = "draft" ]; then # a draft from an earlier run: update it, then publish
      api PUT "$PATH_PLANS/$(jq -r '.id' <<<"$latest")" "$(jq -c 'del(.key, .currency)' <<<"$body")" >/dev/null
      publish "$(jq -r '.id' <<<"$latest")"
      ok "$key: draft version $(jq -r '.version' <<<"$latest") updated and published"
      continue
    fi
    # Published (or archived) and different: Konnect makes a new version for the same key.
    local next; next="$(api POST "$PATH_PLANS" "$body")"
    publish "$(jq -r '.id' <<<"$next")"
    ok "$key: prices changed, version $(jq -r '.version' <<<"$next") published (subscriptions.sh apply moves subscribers)"
  done
}

status() {
  echo "plans"
  for key in $(jq -r '.[]' <<<"$KEYS"); do
    local all; all="$(versions "$key")"
    if [ "$(jq 'length' <<<"$all")" -eq 0 ]; then echo "  ✘ $key: missing (run apply)"; continue; fi
    jq -r --arg k "$key" '"  ✔ \($k): " + (map("v\(.version) \(.status)") | join(", "))' <<<"$all"
    jq -r 'last | .phases[0].rate_cards[] | "      \(.key): \(.price.type)\(if .price.amount then " " + .price.amount else "" end)\(if .unit_config then " per " + .unit_config.conversion_factor else "" end)\(if .discounts.usage then ", " + .discounts.usage + " included" else "" end)"' <<<"$all"
  done
  orphans "$PATH_PLANS" "$KEYS" | jq -r '.[] | "  ! \(.key): managed but no longer in tripnest.yaml"'
}

archive_versions() { # archive_versions KEY → archive the active/scheduled versions
  local key=$1
  for id in $(versions "$key" | jq -r '.[] | select(.status == "active" or .status == "scheduled") | .id'); do
    api POST "$PATH_PLANS/$id/archive" >/dev/null
    ok "$key: version $(versions "$key" | jq -r --arg id "$id" '.[] | select(.id == $id) | .version') archived"
  done
}

archive() {
  confirm_destroy "archive the plans $(jq -r 'join(", ")' <<<"$KEYS") (no new subscriptions; current ones keep running)" "$@"
  echo "plans"
  for key in $(jq -r '.[]' <<<"$KEYS"); do archive_versions "$key"; done
}

destroy() {
  confirm_destroy "archive and delete the plans $(jq -r 'join(", ")' <<<"$KEYS")" "$@"
  echo "plans"
  for key in $(jq -r '.[]' <<<"$KEYS"); do
    local all; all="$(versions "$key")"
    [ "$(jq 'length' <<<"$all")" -gt 0 ] || { info "$key: not there"; continue; }
    [ "$(jq -r 'last | .labels.managed_by // ""' <<<"$all")" = "$MANAGED_BY" ] || { warn "$key: not created by these scripts, left alone"; continue; }
    archive_versions "$key"
    for id in $(versions "$key" | jq -r '.[].id'); do
      API_ALLOW="404 409 400" api DELETE "$PATH_PLANS/$id" >/dev/null
      case "$API_STATUS" in
        404|2*) ok "$key: version deleted ($id)" ;;
        *) warn "$key: Konnect keeps version $id (HTTP $API_STATUS): cancel its subscriptions first (subscriptions.sh cancel)" ;;
      esac
    done
  done
}

cmd=${1:-}; shift || true
case "$cmd" in
  apply) apply ;; status) status ;; archive) archive "$@" ;; destroy) destroy "$@" ;;
  *) usage plans.sh "apply|status|archive|destroy" ;;
esac

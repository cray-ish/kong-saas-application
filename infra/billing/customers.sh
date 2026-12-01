#!/usr/bin/env bash
# Customers: who gets billed (billing.customers in infra/tripnest.yaml). The key is the partner's Keycloak client ID,
# which is also the subject of its usage events, so the gateways' metering lands on the right customer.
#
#   customers.sh apply     create missing customers; update name/subject of changed ones
#   customers.sh status    show each customer and its current subscription
#   customers.sh destroy   delete the customers in tripnest.yaml (cancel their subscriptions first: subscriptions.sh cancel)
#
# Deleting a customer removes it from Konnect's customer list; invoices already issued stay in Konnect.
source "$(dirname "$0")/lib.sh"

PATH_CUSTOMERS=/customers
KEYS="$(cfg '.customers | keys')"

desired() { # desired KEY → the customer body
  cfg --arg k "$1" --arg cur "$CURRENCY" '.customers[$k] as $c
    | {key: $k, name: $c.name, primary_email: ($c.email // null), currency: $cur,
       usage_attribution: {subject_keys: [$k]}}
    | with_entries(select(.value != null))'
}

apply() {
  echo "customers"
  for key in $(jq -r '.[]' <<<"$KEYS"); do
    local body sha current
    body="$(desired "$key")"; sha="$(config_sha <<<"$body")"
    body="$(jq -c --argjson l "$(labels "$sha")" '. + {labels: $l}' <<<"$body")"
    current="$(find_by_key "$PATH_CUSTOMERS" "$key")"
    if [ -z "$current" ]; then
      api POST "$PATH_CUSTOMERS" "$body" >/dev/null
      ok "$key: created"
    elif [ "$(jq -r '.labels.config_sha // ""' <<<"$current")" = "$sha" ]; then
      info "$key: up to date"
    else
      api PUT "$PATH_CUSTOMERS/$(jq -r '.id' <<<"$current")" "$body" >/dev/null
      ok "$key: updated"
    fi
  done
}

status() {
  echo "customers"
  local all subs; all="$(list "$PATH_CUSTOMERS")"; subs="$(list /subscriptions)"
  for key in $(jq -r '.[]' <<<"$KEYS"); do
    jq -r --arg k "$key" --argjson s "$subs" '[.[] | select(.key == $k and .deleted_at == null)] | last
      | if . == null then "  ✘ \($k): missing (run apply)"
        else .id as $id | ($s | map(select(.customer_id == $id and (.status == "active" or .status == "scheduled")))) as $mine
          | "  ✔ \($k): \(.name), subject \(.usage_attribution.subject_keys | join(","))  "
            + (if ($mine | length) == 0 then "(no subscription)" else ($mine | map("on \(.plan.key // "?") v\(.plan.version // "?") (\(.status))") | join(", ")) end)
        end' <<<"$all"
  done
  orphans "$PATH_CUSTOMERS" "$KEYS" | jq -r '.[] | "  ! \(.key): managed but no longer in tripnest.yaml"'
}

destroy() {
  confirm_destroy "delete the customers $(jq -r 'join(", ")' <<<"$KEYS")" "$@"
  echo "customers"
  for key in $(jq -r '.[]' <<<"$KEYS"); do
    local current; current="$(find_by_key "$PATH_CUSTOMERS" "$key")"
    [ -n "$current" ] || { info "$key: not there"; continue; }
    [ "$(jq -r '.labels.managed_by // ""' <<<"$current")" = "$MANAGED_BY" ] || { warn "$key: not created by these scripts, left alone"; continue; }
    local resp tries=0 tmp; tmp="$(mktemp)"
    while :; do
      # Not $(api …): that runs in a subshell and loses $API_STATUS.
      API_ALLOW="404 409 400" api DELETE "$PATH_CUSTOMERS/$(jq -r '.id' <<<"$current")" >"$tmp"; resp="$(cat "$tmp")"
      # Canceling a subscription creates its final draft invoice a few seconds later: discard it and try again.
      if [ "$API_STATUS" = "400" ] && grep -q "not in final state" <<<"$resp" && [ "$tries" -lt 4 ] && [ "${DISCARD_DRAFTS:-}" = 1 ]; then
        tries=$((tries + 1)); sleep 4
        "$(dirname "$0")/invoices.sh" discard --yes >/dev/null
        continue
      fi
      break
    done
    rm -f "$tmp"
    case "$API_STATUS" in
      404|2*) ok "$key: deleted" ;;
      400) if grep -q "gathering state" <<<"$resp"; then
             warn "$key: Konnect is still collecting its last usage (the billing profile invoices hourly after a"
             warn "  cancellation). Run billing.sh destroy again in up to an hour: it skips what's already gone."
           elif grep -q "not in final state" <<<"$resp"; then
             warn "$key: Konnect keeps it: it has an invoice that isn't final. Run invoices.sh discard (drafts), or mark an"
             warn "  issued one uncollectible in the Konnect UI"
           else warn "$key: Konnect keeps it: $(jq -r '.detail // .' <<<"$resp")"; fi ;;
      *) warn "$key: Konnect keeps it (HTTP $API_STATUS): cancel its subscription first (subscriptions.sh cancel)" ;;
    esac
  done
}

cmd=${1:-}; shift || true
case "$cmd" in
  apply) apply ;; status) status ;; destroy) destroy "$@" ;;
  *) usage customers.sh "apply|status|destroy" ;;
esac

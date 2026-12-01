#!/usr/bin/env bash
# Subscriptions: each customer on its plan (billing.customers.<key>.plan in infra/tripnest.yaml).
#
#   subscriptions.sh apply     subscribe customers without one; move a customer to another plan when tripnest.yaml
#                              says so; move subscribers to the latest version of their plan after a price change
#   subscriptions.sh status    show each customer's subscription
#   subscriptions.sh cancel    cancel the customers' subscriptions (Konnect has no delete for subscriptions)
#
# Plan changes and cancellations take effect immediately; add --at-period-end to schedule them for the end of the
# current billing period instead. The usage until then is still invoiced.
source "$(dirname "$0")/lib.sh"

PATH_SUBS=/subscriptions
KEYS="$(cfg '.customers | keys')"
TIMING=immediate
[[ " $* " == *" --at-period-end "* ]] && TIMING=next_billing_cycle

current_sub() { # current_sub CUSTOMER_ID → the customer's active or scheduled subscription, if any
  list "$PATH_SUBS" | jq -c --arg id "$1" '[.[] | select(.customer_id == $id and (.status == "active" or .status == "scheduled"))] | first // empty'
}
customer_id() { find_by_key /customers "$1" | jq -r '.id // empty'; }
latest_version() { list /plans | jq -r --arg k "$1" '[.[] | select(.key == $k and .status == "active")] | max_by(.version) | .version // empty'; }

apply() {
  echo "subscriptions"
  for key in $(jq -r '.[]' <<<"$KEYS"); do
    local plan cid sub latest
    plan="$(cfg_raw --arg k "$key" '.customers[$k].plan')"
    cid="$(customer_id "$key")"; [ -n "$cid" ] || die "$key: customer doesn't exist yet (run customers.sh apply first)"
    latest="$(latest_version "$plan")"; [ -n "$latest" ] || die "$key: plan $plan isn't published (run plans.sh apply first)"
    sub="$(current_sub "$cid")"
    if [ -z "$sub" ]; then
      local sha; sha="$(jq -cn --arg c "$key" --arg p "$plan" '{customer: $c, plan: $p}' | config_sha)"
      api POST "$PATH_SUBS" "$(jq -cn --arg c "$key" --arg p "$plan" --argjson l "$(labels "$sha")" \
        '{customer: {key: $c}, plan: {key: $p}, labels: $l}')" >/dev/null
      ok "$key: subscribed to $plan v$latest"
      continue
    fi
    local on_plan on_version id
    on_plan="$(jq -r '.plan.key // ""' <<<"$sub")"; on_version="$(jq -r '.plan.version // 0' <<<"$sub")"; id="$(jq -r '.id' <<<"$sub")"
    if [ "$on_plan" != "$plan" ]; then
      api POST "$PATH_SUBS/$id/change" "$(jq -cn --arg c "$key" --arg p "$plan" --arg t "$TIMING" \
        '{customer: {key: $c}, plan: {key: $p}, timing: $t}')" >/dev/null
      ok "$key: moved from $on_plan to $plan ($TIMING)"
    elif [ "$on_version" -lt "$latest" ]; then
      api POST "$PATH_SUBS/$id/migrate" "$(jq -cn --arg t "$TIMING" '{timing: $t}')" >/dev/null
      ok "$key: moved from $plan v$on_version to v$latest ($TIMING)"
    else
      info "$key: on $plan v$on_version, up to date"
    fi
  done
}

status() {
  echo "subscriptions"
  local subs customers; subs="$(list "$PATH_SUBS")"; customers="$(list /customers)"
  for key in $(jq -r '.[]' <<<"$KEYS"); do
    jq -r --arg k "$key" --argjson c "$customers" --arg want "$(cfg_raw --arg k "$key" '.customers[$k].plan')" '
      ($c | map(select(.key == $k and .deleted_at == null)) | last) as $cust
      | if $cust == null then "  ✘ \($k): no customer"
        else [.[] | select(.customer_id == $cust.id)] | sort_by(.created_at) as $all
          | ($all | map(select(.status == "active" or .status == "scheduled")) | first) as $cur
          | if $cur == null then "  ✘ \($k): no active subscription (wants \($want))"
            else "  ✔ \($k): \($cur.plan.key) v\($cur.plan.version) (\($cur.status) since \($cur.active_from[:10]))"
              + (if $cur.plan.key != $want then "  → wants \($want): run apply" else "" end) end
        end' <<<"$subs"
  done
}

cancel() {
  confirm_destroy "cancel the subscriptions of $(jq -r 'join(", ")' <<<"$KEYS") ($TIMING)" "$@"
  echo "subscriptions"
  for key in $(jq -r '.[]' <<<"$KEYS"); do
    local cid sub; cid="$(customer_id "$key")"
    [ -n "$cid" ] || { info "$key: no customer"; continue; }
    sub="$(current_sub "$cid")"
    [ -n "$sub" ] || { info "$key: no active subscription"; continue; }
    api POST "$PATH_SUBS/$(jq -r '.id' <<<"$sub")/cancel" "$(jq -cn --arg t "$TIMING" '{timing: $t}')" >/dev/null
    ok "$key: $(jq -r '.plan.key' <<<"$sub") subscription canceled ($TIMING)"
  done
}

cmd=${1:-}; shift || true
case "$cmd" in
  apply) apply ;; status) status ;; cancel|destroy) cancel "$@" ;;
  *) usage subscriptions.sh "apply|status|cancel" ;;
esac

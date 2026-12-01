#!/usr/bin/env bash
# Invoices of the customers in infra/tripnest.yaml. Konnect creates them from subscriptions and usage; these scripts
# never create or edit them.
#
#   invoices.sh status    each customer's invoices: status and total
#   invoices.sh discard   delete the customers' DRAFT invoices (not sent yet), so the customers can be deleted
#
# Issued, paid and void invoices are billing history and are never touched. Konnect refuses to delete a customer that
# still has an invoice that isn't final (draft or issued and unpaid): drafts are discarded here; an issued, unpaid
# invoice can only be marked uncollectible in the Konnect UI (the API has no call for it).
source "$(dirname "$0")/lib.sh"

PATH_INVOICES=/billing/invoices
KEYS="$(cfg '.customers | keys')"
FINAL='["paid", "void", "uncollectible", "deleted"]'

customer_ids() { # → {"<customer id>": "<key>"} for the customers in tripnest.yaml
  list /customers | jq -c --argjson keys "$KEYS" \
    '[.[] | select(.deleted_at == null and ((.key as $k | $keys | index($k)) != null)) | {(.id): .key}] | add // {}'
}

status() {
  echo "invoices"
  local ids; ids="$(customer_ids)"
  list "$PATH_INVOICES" | jq -r --argjson ids "$ids" '
    [.[] | . as $i | ($i.customer.id // $i.customer_id) as $cid | select($ids[$cid] != null) | . + {ckey: $ids[$cid]}]
    | if length == 0 then "  · no invoices" else sort_by(.ckey, .created_at)[]
      | "  \(if .status == "draft" then "·" else "✔" end) \(.ckey): \(.status) \(.totals.total // "?") \(.currency // "")  \(.number // .id)"
      end'
}

discard() {
  confirm_destroy "delete the DRAFT invoices of $(jq -r 'join(", ")' <<<"$KEYS") (issued and paid invoices are kept)" "$@"
  echo "invoices"
  local ids invoices; ids="$(customer_ids)"
  invoices="$(list "$PATH_INVOICES" | jq -c --argjson ids "$ids" \
    '[.[] | . as $i | ($i.customer.id // $i.customer_id) as $cid | select($ids[$cid] != null) | . + {ckey: $ids[$cid]}]')"
  local n=0
  while read -r inv; do
    [ -n "$inv" ] || continue
    local key status id; key="$(jq -r '.ckey' <<<"$inv")"; status="$(jq -r '.status' <<<"$inv")"; id="$(jq -r '.id' <<<"$inv")"
    if [ "$status" = "draft" ]; then
      API_ALLOW="404" api DELETE "$PATH_INVOICES/$id" >/dev/null
      ok "$key: draft invoice $id deleted"; n=$((n + 1))
    elif ! jq -e --arg s "$status" 'index($s)' <<<"$FINAL" >/dev/null; then
      warn "$key: invoice $id is $status. Konnect's API can't close it: mark it uncollectible in the Konnect UI"
    fi
  done < <(jq -c '.[]' <<<"$invoices")
  [ "$n" -gt 0 ] || info "no draft invoices"
}

cmd=${1:-}; shift || true
case "$cmd" in
  status) status ;; discard) discard "$@" ;;
  *) usage invoices.sh "status|discard" ;;
esac

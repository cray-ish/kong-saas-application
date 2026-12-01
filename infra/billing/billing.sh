#!/usr/bin/env bash
# Konnect Metering & Billing for TripNest, from the billing section of infra/tripnest.yaml.
# Runs the per-object scripts in dependency order (make billing / billing-status / billing-archive / billing-destroy).
#
#   billing.sh apply     meters → features → plans → customers → subscriptions (safe to re-run)
#   billing.sh status    every object, and whatever is missing or out of date
#   billing.sh archive   stop selling the plans (no new subscriptions); customers and subscriptions keep running
#   billing.sh destroy   cancel subscriptions → delete draft invoices → delete customers → archive and delete plans
#                        → delete features → delete meters (issued and paid invoices are kept)
#
# Teardown asks for confirmation unless --yes is given; --at-period-end cancels at the end of the billing period
# instead of now. Usage events already received and invoices already issued stay in Konnect.
source "$(dirname "$0")/lib.sh"

DIR="$(dirname "$0")"
cmd=${1:-}; shift || true

case "$cmd" in
  apply)
    for part in meters features plans customers subscriptions; do "$DIR/$part.sh" apply; done ;;
  status)
    echo "Konnect Metering & Billing: $API"
    for part in meters features plans customers subscriptions invoices; do "$DIR/$part.sh" status; done ;;
  archive)
    "$DIR/plans.sh" archive "$@" ;;
  destroy)
    confirm_destroy "cancel the subscriptions, delete draft invoices, and delete the customers, plans, features and meters in tripnest.yaml (issued and paid invoices are kept)" "$@"
    "$DIR/subscriptions.sh" cancel --yes "$@"
    "$DIR/invoices.sh" discard --yes
    DISCARD_DRAFTS=1 "$DIR/customers.sh" destroy --yes
    "$DIR/plans.sh" destroy --yes
    "$DIR/features.sh" destroy --yes
    "$DIR/meters.sh" destroy --yes ;;
  *) usage billing.sh "apply|status|archive|destroy" ;;
esac

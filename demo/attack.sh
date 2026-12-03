#!/usr/bin/env bash
# Run one act's cast of personas without the web UI, for a fixed time, then print what got through and what Kong
# stopped (make attack SCENARIO=act2 [DURATION=60s] [USERS=30]).
#
#   baseline  travelers and partners going about their day (no trouble): run it in any act
#   act2      visitors, travelers + a price-scraping bot + a scraper      → bot-detection, per-IP rate limit, cache
#   act3      travelers + Mallory + a Free and a Premium partner          → token checks, header stripping, plans, ACL
#   act4      travelers + Nest users                                      → answers from Auto through the AI Gateway
#   act5      Nest users + a prompt attacker + a Free partner burning AI  → prompt guard, PII sanitizer, token budget
#   act6      partners + Nest users                                       → usage events for Metering & Billing
#   act7      a Free and a Premium agent over MCP                         → tools for Premium only
#   all       everyone at once
#
# Run it before the act's `make act N=…` to show the problem, and again after to show the fix.
set -euo pipefail

SCENARIO=${1:-baseline}
DURATION=${2:-60s}
USERS=${3:-30}

case "$SCENARIO" in
  baseline) CLASSES="Traveler PremiumPartner" ;;
  act2) CLASSES="Visitor Traveler PriceGrabberBot StealthScraper" ;;
  act3) CLASSES="Traveler Mallory FreePartner PremiumPartner" ;;
  act4) CLASSES="Traveler NestUser" ;;
  act5) CLASSES="NestUser PromptAttacker TokenBurner" ;;
  act6) CLASSES="FreePartner PremiumPartner NestUser" ;;
  act7) CLASSES="FreeAgent PremiumAgent" ;;
  all) CLASSES="" ;; # every class
  *) echo "usage: attack.sh <baseline|act2|act3|act4|act5|act6|act7|all> [duration, e.g. 60s] [users]" >&2; exit 2 ;;
esac

cd "$(dirname "$0")"
echo "Scenario $SCENARIO: ${CLASSES:-all personas}, $USERS users for $DURATION"
# shellcheck disable=SC2086
docker compose -f compose.yml run --rm --no-deps locust \
  -f locustfile.py --headless -u "$USERS" -r "$USERS" -t "$DURATION" --only-summary --stop-timeout 5 $CLASSES

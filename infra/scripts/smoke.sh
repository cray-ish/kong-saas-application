#!/usr/bin/env bash
# End-to-end smoke test through the single public origin (web today, Kong later).
#   BASE_URL=http://localhost:8080 ./infra/scripts/smoke.sh
set -euo pipefail

BASE_URL="${BASE_URL:-http://localhost:8080}"
AS_ALICE=(-H "X-User-Id: smoke-alice" -H "X-User-Email: alice@tripnest.dev")
AS_BOB=(-H "X-User-Id: smoke-bob")

json() { python3 -c "import sys,json; d=json.load(sys.stdin); print($1)"; }
status() { curl -s -o /dev/null -w '%{http_code}' "$@"; }
day() { python3 -c "import datetime as d; print(d.date.today() + d.timedelta(days=$1))"; }
expect() { # expect <actual> <expected> <description>
  if [ "$1" = "$2" ]; then printf "  \033[32m✔\033[0m %s\n" "$3"
  else printf "  \033[31m✘\033[0m %s (expected '%s', got '%s')\n" "$3" "$2" "$1"; exit 1; fi
}

echo "TripNest smoke test → $BASE_URL"

FLIGHT=$(curl -fsS "$BASE_URL/api/flights?origin=DXB&destination=LHR&date=$(day 7)&limit=1")
FLIGHT_ID=$(echo "$FLIGHT" | json "d['items'][0]['id']")
expect "$(echo "$FLIGHT" | json "d['total'] > 0")" "True" "flight search DXB→LHR returns flights (picked #$FLIGHT_ID)"

expect "$(curl -fsS "$BASE_URL/api/airports?q=dha" | json "d[0]['iata']")" "DAC" "airport lookup 'dha' → DAC"

HOTEL=$(curl -fsS "$BASE_URL/api/hotels?city=London&checkin=$(day 8)&checkout=$(day 10)&limit=1")
ROOM_ID=$(echo "$HOTEL" | json "d['items'][0]['rooms'][0]['room_type_id']")
expect "$(echo "$HOTEL" | json "d['items'][0]['nights']")" "2" "hotel search London, 2 nights (room type #$ROOM_ID)"

BODY=$(cat <<EOF
{"flight":{"flight_id":$FLIGHT_ID,"fare_class":"ECONOMY"},
 "hotel":{"room_type_id":$ROOM_ID,"checkin":"$(day 8)","checkout":"$(day 10)"},
 "passengers":[{"first_name":"Alice","last_name":"Rahman","date_of_birth":"1990-04-12","nationality":"BD","passport_number":"A01234567"}],
 "payment_token":"tok_visa"}
EOF
)

expect "$(status -X POST "$BASE_URL/api/bookings" -H 'Content-Type: application/json' -d "$BODY")" "401" "booking without identity is rejected"

BOOKING=$(curl -fsS -X POST "$BASE_URL/api/bookings" -H 'Content-Type: application/json' "${AS_ALICE[@]}" -d "$BODY")
REF=$(echo "$BOOKING" | json "d['reference']")
expect "$(echo "$BOOKING" | json "d['status']")" "CONFIRMED" "booking $REF confirmed (flight + hotel, \$$(echo "$BOOKING" | json "d['total_amount']"))"
expect "$(echo "$BOOKING" | json "d['passengers'][0]['passport_number']")" "•••••4567" "passport number is masked"
expect "$(status "$BASE_URL/api/bookings/$REF" "${AS_BOB[@]}")" "404" "another user can't see the booking"

DECLINED=$(curl -sS -X POST "$BASE_URL/api/bookings" -H 'Content-Type: application/json' "${AS_ALICE[@]}" -d "${BODY/tok_visa/tok_declined}")
expect "$(echo "$DECLINED" | json "d['error']['code']")" "payment_declined" "declined card fails cleanly (holds released)"

CANCELLED=$(curl -fsS -X POST "$BASE_URL/api/bookings/$REF/cancel" "${AS_ALICE[@]}")
expect "$(echo "$CANCELLED" | json "d['status']")" "CANCELLED" "cancellation releases the seat and the room"

INTERNAL=$(status -X POST "$BASE_URL/internal/holds" -H 'Content-Type: application/json' -d "{\"flight_id\":$FLIGHT_ID,\"fare_class\":\"ECONOMY\",\"seats\":1}")
expect "$([ "${INTERNAL:0:1}" = "2" ] && echo exposed || echo blocked)" "blocked" "internal hold API is not reachable from outside ($INTERNAL)"

echo "All good."

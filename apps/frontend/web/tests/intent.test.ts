// Unit tests for smart-search parsing. Run with `make web-test` (node --test; Node 22.18+ runs TypeScript directly).
import assert from "node:assert/strict";
import { test } from "node:test";

import { buildMessages, IntentError, parseIntent } from "../src/features/smartsearch/intent.ts";

const TODAY = "2026-11-29";

test("reads a clean JSON answer", () => {
  const intent = parseIntent(
    '{"origin":"dxb","destination":"BKK","date":"2026-12-12","passengers":2,"max_price_usd":800,' +
      '"fare_class":"economy","reason":"Bangkok is warm and cheap in December."}',
    TODAY,
  );
  assert.deepEqual(intent, {
    origin: "DXB",
    destination: "BKK",
    date: "2026-12-12",
    passengers: 2,
    maxPrice: 800,
    fareClass: "ECONOMY",
    reason: "Bangkok is warm and cheap in December.",
  });
});

test("tolerates code fences and chatter around the JSON", () => {
  const intent = parseIntent('Sure! Here you go:\n```json\n{"destination":"LHR","fare_class":"BUSINESS"}\n```', TODAY);
  assert.equal(intent.destination, "LHR");
  assert.equal(intent.fareClass, "BUSINESS");
  assert.equal(intent.origin, null);
});

test("drops anything that is not a well-formed filter", () => {
  const intent = parseIntent(
    '{"origin":"Dubai","destination":"BKK","date":"next week","passengers":12,"max_price_usd":"$1,200",' +
      '"fare_class":"FIRST","reason":42}',
    TODAY,
  );
  assert.equal(intent.origin, null); // a city name is not an IATA code
  assert.equal(intent.date, null);
  assert.equal(intent.passengers, null); // more than 9
  assert.equal(intent.maxPrice, 1200); // "$1,200" is understood
  assert.equal(intent.fareClass, null); // not a TripNest fare class
  assert.equal(intent.reason, "");
});

test("never searches in the past or on impossible dates", () => {
  assert.equal(parseIntent('{"destination":"BKK","date":"2026-11-01"}', TODAY).date, null);
  assert.equal(parseIntent('{"destination":"BKK","date":"2027-02-30"}', TODAY).date, null);
  assert.equal(parseIntent('{"destination":"BKK","date":"2026-11-29"}', TODAY).date, "2026-11-29");
});

test("needs somewhere to go", () => {
  assert.throws(() => parseIntent("I'd love a holiday", TODAY), IntentError);
  assert.throws(() => parseIntent('{"origin":"DXB","destination":null}', TODAY), IntentError);
  assert.throws(() => parseIntent('{"origin":"DXB","destination":"DXB"}', TODAY), IntentError);
  assert.throws(() => parseIntent("{not json}", TODAY), IntentError);
});

test("prompt carries today's date and the home airport, and caps the traveler's text", () => {
  const [instructions, user] = buildMessages(`  ${"x".repeat(900)}  `, { today: TODAY, homeAirport: "DAC" });
  assert.equal(instructions.role, "system");
  assert.match(instructions.content, /Today is 2026-11-29/);
  assert.match(instructions.content, /use DAC/);
  assert.equal(user.role, "user");
  assert.equal(user.content.length, 500);
});

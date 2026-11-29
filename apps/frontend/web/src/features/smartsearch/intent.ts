/**
 * Smart search: turning "somewhere warm in December, 2 of us, under $800" into flight search filters.
 *
 * The LLM is reached through Kong's AI Gateway (/ai/chat). This module only builds the request and checks the answer;
 * it has no browser or network code, so it can be unit-tested (tests/intent.test.ts). LLM output is untrusted:
 * anything that isn't a well-formed filter is dropped, never passed on to the flights API.
 */

export type FareClassIntent = "ECONOMY" | "PREMIUM_ECONOMY" | "BUSINESS";

export interface ChatMessage {
  role: "system" | "user";
  content: string;
}

export interface TripIntent {
  origin: string | null; // IATA code
  destination: string | null; // IATA code
  date: string | null; // YYYY-MM-DD, never in the past
  passengers: number | null; // 1-9
  maxPrice: number | null; // USD per traveler
  fareClass: FareClassIntent | null;
  reason: string; // one short sentence from the model, shown to the traveler
}

export class IntentError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "IntentError";
  }
}

const FARE_CLASSES: readonly FareClassIntent[] = ["ECONOMY", "PREMIUM_ECONOMY", "BUSINESS"];

export function buildMessages(description: string, context: { today: string; homeAirport: string }): ChatMessage[] {
  const instructions = [
    "You turn a traveler's trip description into flight search filters for TripNest.",
    `Today is ${context.today}. If the traveler doesn't say where they fly from, use ${context.homeAirport}.`,
    "Reply with exactly one JSON object and nothing else, using these keys:",
    '{"origin": "3-letter IATA code or null", "destination": "3-letter IATA code or null",',
    ' "date": "YYYY-MM-DD departure date or null", "passengers": "number 1-9 or null",',
    ' "max_price_usd": "budget per traveler in USD, number or null",',
    ' "fare_class": "ECONOMY, PREMIUM_ECONOMY, BUSINESS or null", "reason": "one short sentence"}.',
    "If the traveler describes a kind of place instead of a city (for example somewhere warm), choose one",
    "well-known destination that fits and use its main airport. For a month without a day, use a date early in",
    "that month that is after today.",
  ].join("\n");
  return [
    { role: "system", content: instructions },
    { role: "user", content: description.trim().slice(0, 500) },
  ];
}

/** Reads the model's reply. Throws IntentError when there is no usable trip in it. */
export function parseIntent(content: string, today: string): TripIntent {
  const raw = extractJsonObject(content);
  if (!raw) throw new IntentError("Nest didn't understand that. Try naming a city or a month.");

  const intent: TripIntent = {
    origin: iata(raw.origin),
    destination: iata(raw.destination),
    date: futureDate(raw.date, today),
    passengers: integerIn(raw.passengers, 1, 9),
    maxPrice: positiveAmount(raw.max_price_usd),
    fareClass: typeof raw.fare_class === "string" && FARE_CLASSES.includes(raw.fare_class.toUpperCase() as FareClassIntent)
      ? (raw.fare_class.toUpperCase() as FareClassIntent)
      : null,
    reason: typeof raw.reason === "string" ? raw.reason.trim().slice(0, 160) : "",
  };
  if (!intent.destination) throw new IntentError("Nest couldn't tell where you want to go. Try naming a city.");
  if (intent.origin && intent.origin === intent.destination) {
    throw new IntentError("That trip starts and ends at the same airport. Where would you like to go?");
  }
  return intent;
}

/** The first {...} object in the text, tolerating code fences and chatter around it. */
function extractJsonObject(content: string): Record<string, unknown> | null {
  const start = content.indexOf("{");
  const end = content.lastIndexOf("}");
  if (start < 0 || end <= start) return null;
  try {
    const value: unknown = JSON.parse(content.slice(start, end + 1));
    return value && typeof value === "object" && !Array.isArray(value) ? (value as Record<string, unknown>) : null;
  } catch {
    return null;
  }
}

function iata(value: unknown): string | null {
  return typeof value === "string" && /^[A-Za-z]{3}$/.test(value.trim()) ? value.trim().toUpperCase() : null;
}

function futureDate(value: unknown, today: string): string | null {
  if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return null;
  const parsed = new Date(`${value}T00:00:00Z`);
  if (Number.isNaN(parsed.getTime()) || parsed.toISOString().slice(0, 10) !== value) return null; // e.g. 2026-02-30
  return value >= today ? value : null;
}

function integerIn(value: unknown, min: number, max: number): number | null {
  const n = typeof value === "string" ? Number(value) : value;
  return typeof n === "number" && Number.isInteger(n) && n >= min && n <= max ? n : null;
}

function positiveAmount(value: unknown): number | null {
  const n = typeof value === "string" ? Number(value.replace(/[$,\s]/g, "")) : value;
  return typeof n === "number" && Number.isFinite(n) && n > 0 && n < 100_000 ? Math.round(n) : null;
}

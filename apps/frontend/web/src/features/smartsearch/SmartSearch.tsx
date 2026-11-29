import { useMutation } from "@tanstack/react-query";
import { useId, useState, type FormEvent } from "react";

import { aiApi, flightsApi } from "../../api/endpoints";
import { ApiError } from "../../lib/apiClient";
import { fareLabel, money, prettyDate, today } from "../../lib/format";
import { buildMessages, IntentError, parseIntent, type TripIntent } from "./intent";

/** A trip whose airports are known to exist in TripNest's flight network. */
export interface ResolvedTrip extends TripIntent {
  origin: string;
  destination: string;
}

const EXAMPLES = [
  "Somewhere warm in December, 2 of us, under $800",
  "Business class to London next Friday",
  "A week in Bangkok from Dubai",
];

/**
 * "Describe your trip": the traveler writes what they want in their own words, Nest (through Kong's AI Gateway)
 * turns it into search filters, and the flight search runs. Kong adds the provider key, the guards and the token
 * budget; this component never knows which LLM answered.
 */
export function SmartSearch({ homeAirport, onTrip }: { homeAirport: string; onTrip: (trip: ResolvedTrip) => void }) {
  const id = useId();
  const [text, setText] = useState("");
  const interpret = useMutation({ mutationFn: (description: string) => interpretTrip(description, homeAirport), onSuccess: onTrip });

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (text.trim().length >= 3) interpret.mutate(text);
  };

  return (
    <form className="smart" onSubmit={submit}>
      <label htmlFor={id} className="smart__label">
        Describe your trip <span className="smart__badge">AI</span>
      </label>
      <div className="smart__row">
        <input
          id={id}
          value={text}
          maxLength={300}
          placeholder={EXAMPLES[0]}
          onChange={(e) => setText(e.target.value)}
          aria-describedby={`${id}-status`}
        />
        <button className="button button--primary" type="submit" disabled={interpret.isPending || text.trim().length < 3}>
          {interpret.isPending ? "Thinking…" : "Find flights"}
        </button>
      </div>
      <div id={`${id}-status`} className="smart__status" role="status" aria-live="polite">
        {interpret.isError && <p className="smart__error">{explain(interpret.error)}</p>}
        {interpret.isSuccess && <Understood trip={interpret.data} />}
        {interpret.isIdle && (
          <p className="smart__examples">
            Try:{" "}
            {EXAMPLES.map((example) => (
              <button key={example} type="button" className="smart__example" onClick={() => setText(example)}>
                {example}
              </button>
            ))}
          </p>
        )}
      </div>
    </form>
  );
}

function Understood({ trip }: { trip: ResolvedTrip }) {
  const parts = [
    `${trip.origin} → ${trip.destination}`,
    trip.date && prettyDate(trip.date),
    trip.passengers && `${trip.passengers} traveler${trip.passengers > 1 ? "s" : ""}`,
    trip.fareClass && fareLabel[trip.fareClass],
    trip.maxPrice && `under ${money(trip.maxPrice)} each`,
  ].filter(Boolean);
  return (
    <p className="smart__understood">
      <strong>Understood:</strong> {parts.join(" · ")}
      {trip.reason && <em> “{trip.reason}”</em>}
    </p>
  );
}

async function interpretTrip(description: string, homeAirport: string): Promise<ResolvedTrip> {
  const now = today();
  const completion = await aiApi.chat(buildMessages(description, { today: now, homeAirport }));
  const intent = parseIntent(completion.choices?.[0]?.message?.content ?? "", now);
  const trip: ResolvedTrip = { ...intent, origin: intent.origin ?? homeAirport, destination: intent.destination! };
  // The model may name airports TripNest doesn't serve: check against the real network before searching.
  await Promise.all([ensureServed(trip.origin, "from"), ensureServed(trip.destination, "to")]);
  return trip;
}

async function ensureServed(iata: string, direction: "from" | "to") {
  const airports = await flightsApi.airports(iata);
  if (!airports.some((a) => a.iata === iata)) throw new IntentError(`TripNest doesn't fly ${direction} ${iata} yet. Try another city.`);
}

/** What each answer from the gateway means for the traveler. */
function explain(error: unknown): string {
  if (error instanceof IntentError) return error.message;
  if (error instanceof ApiError) {
    switch (error.status) {
      case 401:
      case 403:
        return "Sign in to use smart search.";
      case 400:
        return "Nest can't help with that request."; // blocked by the prompt guards
      case 429:
        return "Your AI budget for this minute is used up. Try again in a moment.";
      case 404:
      case 405:
      case 502:
      case 503:
        return "Smart search runs through Kong's AI Gateway, which isn't switched on yet.";
    }
    return error.message;
  }
  return "Smart search is unavailable right now.";
}

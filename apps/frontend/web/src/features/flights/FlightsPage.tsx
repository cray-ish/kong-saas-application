import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useNavigate, useSearchParams } from "react-router";

import { flightsApi, type FlightSearch } from "../../api/endpoints";
import type { Fare, FareClass, Flight } from "../../api/types";
import { EmptyState, ErrorBanner, Spinner } from "../../components/Feedback";
import { addDays, fareLabel, isoDateIn, money, prettyDate, today } from "../../lib/format";
import { SmartSearch, type ResolvedTrip } from "../smartsearch/SmartSearch";
import { useTrip } from "../trip/TripContext";
import { AirportField } from "./AirportField";
import { FlightCard } from "./FlightCard";

const SORTS = [
  { value: "price", label: "Cheapest" },
  { value: "departure", label: "Earliest" },
  { value: "duration", label: "Fastest" },
] as const;

const FARE_CLASSES: FareClass[] = ["ECONOMY", "PREMIUM_ECONOMY", "BUSINESS"];

/**
 * The search lives in the URL, so results can be shared and survive reloads. The budget (from smart search) is a
 * page-side filter: the flights API has no price filter.
 */
function useFlightSearchParams(): [FlightSearch | null, number | null, (s: FlightSearch, budget?: number | null) => void] {
  const [params, setParams] = useSearchParams();
  const fareClass = params.get("fare_class") as FareClass | null;
  const search: FlightSearch | null =
    params.get("origin") && params.get("destination") && params.get("date")
      ? {
          origin: params.get("origin")!,
          destination: params.get("destination")!,
          date: params.get("date")!,
          passengers: Number(params.get("passengers") ?? 1),
          sort: (params.get("sort") as FlightSearch["sort"]) ?? "price",
          fare_class: fareClass && FARE_CLASSES.includes(fareClass) ? fareClass : undefined,
        }
      : null;
  const budget = Number(params.get("budget")) > 0 ? Number(params.get("budget")) : null;
  const update = (s: FlightSearch, nextBudget: number | null = null) =>
    setParams({
      origin: s.origin,
      destination: s.destination,
      date: s.date,
      passengers: String(s.passengers),
      sort: s.sort ?? "price",
      ...(s.fare_class ? { fare_class: s.fare_class } : {}),
      ...(nextBudget ? { budget: String(nextBudget) } : {}),
    });
  return [search, budget, update];
}

/** Price per traveler in the requested fare class, or the cheapest one. */
function priceFor(flight: Flight, fareClass?: FareClass): number {
  const fares = fareClass ? flight.fares.filter((f) => f.fare_class === fareClass) : flight.fares;
  return Math.min(...fares.map((f) => Number(f.price)));
}

export function FlightsPage() {
  const [search, budget, setSearch] = useFlightSearchParams();
  const [form, setForm] = useState<FlightSearch>(
    search ?? { origin: "DAC", destination: "DXB", date: addDays(today(), 7), passengers: 1, sort: "price" },
  );
  const [fieldsVersion, setFieldsVersion] = useState(0); // remounts the airport fields when smart search fills them
  const trip = useTrip();
  const navigate = useNavigate();

  const results = useQuery({
    queryKey: ["flights", search],
    queryFn: () => flightsApi.search(search!),
    enabled: search !== null,
  });
  const flights = results.data?.items.filter((f) => budget === null || priceFor(f, search?.fare_class) <= budget) ?? [];

  const submit = (e: FormEvent) => {
    e.preventDefault();
    setSearch({ ...form, fare_class: undefined }); // the form has no fare-class or budget field: search without them
  };

  const applyTrip = (t: ResolvedTrip) => {
    const next: FlightSearch = {
      origin: t.origin,
      destination: t.destination,
      date: t.date ?? form.date,
      passengers: t.passengers ?? form.passengers,
      fare_class: t.fareClass ?? undefined,
      sort: "price",
    };
    setForm(next);
    setFieldsVersion((v) => v + 1);
    setSearch(next, t.maxPrice);
  };

  const choose = (flight: Flight, fare: Fare) => {
    trip.chooseFlight({ flight, fare, fareClass: fare.fare_class, passengers: search!.passengers });
    const arrival = isoDateIn(flight.arrival_at, flight.destination.timezone);
    navigate(`/hotels?${new URLSearchParams({ city: flight.destination.city, checkin: arrival, checkout: addDays(arrival, 3), guests: String(search!.passengers) })}`);
  };

  return (
    <>
      <section className="hero">
        <h1>Where to next?</h1>
        <p>Real airports, live seat availability, one booking for your flight and hotel.</p>
        <SmartSearch homeAirport={form.origin} onTrip={applyTrip} />
        <p className="search__or">or search yourself</p>
        <form className="search" onSubmit={submit}>
          <AirportField key={`from-${fieldsVersion}`} label="From" value={form.origin} onChange={(origin) => setForm({ ...form, origin })} />
          <AirportField key={`to-${fieldsVersion}`} label="To" value={form.destination} onChange={(destination) => setForm({ ...form, destination })} />
          <div className="field">
            <label htmlFor="date">Depart</label>
            <input id="date" type="date" min={today()} value={form.date} onChange={(e) => setForm({ ...form, date: e.target.value })} required />
          </div>
          <div className="field field--narrow">
            <label htmlFor="pax">Travelers</label>
            <select id="pax" value={form.passengers} onChange={(e) => setForm({ ...form, passengers: Number(e.target.value) })}>
              {Array.from({ length: 9 }, (_, i) => i + 1).map((n) => (
                <option key={n}>{n}</option>
              ))}
            </select>
          </div>
          <button className="button button--primary" type="submit">
            Search flights
          </button>
        </form>
      </section>

      {search && (
        <section className="results">
          <div className="results__header">
            <h2>
              {search.origin} → {search.destination} <span>· {prettyDate(search.date)}</span>
            </h2>
            <div className="segmented" role="group" aria-label="Sort">
              {SORTS.map((s) => (
                <button key={s.value} className={search.sort === s.value ? "active" : ""} onClick={() => setSearch({ ...search, sort: s.value }, budget)}>
                  {s.label}
                </button>
              ))}
            </div>
          </div>
          {(search.fare_class || budget) && (
            <div className="filters">
              {search.fare_class && (
                <button type="button" className="filter-tag" onClick={() => setSearch({ ...search, fare_class: undefined }, budget)}>
                  {fareLabel[search.fare_class]} only <span aria-label="Remove filter">×</span>
                </button>
              )}
              {budget && (
                <button type="button" className="filter-tag" onClick={() => setSearch(search, null)}>
                  Under {money(budget)} per traveler <span aria-label="Remove filter">×</span>
                </button>
              )}
            </div>
          )}

          {results.isPending && <Spinner label="Checking fares with airlines…" />}
          {results.isError && <ErrorBanner error={results.error} />}
          {results.data && results.data.items.length === 0 && (
            <EmptyState title="No flights on this day">Try another date, or another nearby airport.</EmptyState>
          )}
          {results.data && results.data.items.length > 0 && flights.length === 0 && (
            <EmptyState title={`Nothing under ${money(budget ?? 0)} on this day`}>Remove the budget, or try another date.</EmptyState>
          )}
          {flights.length > 0 && (
            <>
              <p className="muted">
                {budget ? `${flights.length} of ${results.data!.items.length} flights within budget` : `${results.data!.total} flights`}
              </p>
              <div className="stack">
                {flights.map((flight) => (
                  <FlightCard
                    key={flight.id}
                    flight={flight}
                    passengers={search.passengers}
                    selectedFare={trip.flight?.flight.id === flight.id ? trip.flight.fareClass : undefined}
                    onSelect={(fare) => choose(flight, fare)}
                  />
                ))}
              </div>
            </>
          )}
        </section>
      )}
    </>
  );
}


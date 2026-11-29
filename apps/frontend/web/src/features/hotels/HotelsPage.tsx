import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useNavigate, useSearchParams } from "react-router";

import { hotelsApi, type HotelSearch } from "../../api/endpoints";
import type { HotelOffer, RoomOffer } from "../../api/types";
import { EmptyState, ErrorBanner, Spinner } from "../../components/Feedback";
import { addDays, prettyDate, today } from "../../lib/format";
import { useTrip } from "../trip/TripContext";
import { HotelCard } from "./HotelCard";

function useHotelSearchParams(): [HotelSearch | null, (s: HotelSearch) => void] {
  const [params, setParams] = useSearchParams();
  const search: HotelSearch | null =
    params.get("city") && params.get("checkin") && params.get("checkout")
      ? {
          city: params.get("city")!,
          checkin: params.get("checkin")!,
          checkout: params.get("checkout")!,
          guests: Number(params.get("guests") ?? 2),
          sort: (params.get("sort") as HotelSearch["sort"]) ?? "price",
        }
      : null;
  const update = (s: HotelSearch) =>
    setParams({ city: s.city, checkin: s.checkin, checkout: s.checkout, guests: String(s.guests), sort: s.sort ?? "price" });
  return [search, update];
}

export function HotelsPage() {
  const [search, setSearch] = useHotelSearchParams();
  const [form, setForm] = useState<HotelSearch>(
    search ?? { city: "Dubai", checkin: addDays(today(), 7), checkout: addDays(today(), 10), guests: 2, sort: "price" },
  );
  const trip = useTrip();
  const navigate = useNavigate();

  const cities = useQuery({ queryKey: ["cities"], queryFn: hotelsApi.cities, staleTime: Infinity });
  const results = useQuery({
    queryKey: ["hotels", search],
    queryFn: () => hotelsApi.search(search!),
    enabled: search !== null,
  });

  const submit = (e: FormEvent) => {
    e.preventDefault();
    setSearch(form);
  };

  const choose = (hotel: HotelOffer, room: RoomOffer) => {
    trip.chooseStay({
      hotel: { id: hotel.id, name: hotel.name, city: hotel.city, stars: hotel.stars, address: hotel.address },
      room,
      checkin: search!.checkin,
      checkout: search!.checkout,
      nights: hotel.nights,
      rooms: 1,
    });
    navigate("/checkout");
  };

  return (
    <>
      <section className="hero hero--compact">
        <h1>{trip.flight ? `Add a stay in ${trip.flight.flight.destination.city}?` : "Find a place to stay"}</h1>
        {trip.flight && (
          <p>
            Your flight is in the trip. Pick a hotel, or{" "}
            <button className="link-button" onClick={() => navigate("/checkout")}>
              continue without one
            </button>
            .
          </p>
        )}
        <form className="search" onSubmit={submit}>
          <div className="field">
            <label htmlFor="city">City</label>
            <select id="city" value={form.city} onChange={(e) => setForm({ ...form, city: e.target.value })}>
              {(cities.data ?? [{ city: form.city }]).map((c) => (
                <option key={c.city}>{c.city}</option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="checkin">Check-in</label>
            <input id="checkin" type="date" min={today()} value={form.checkin} onChange={(e) => setForm({ ...form, checkin: e.target.value })} required />
          </div>
          <div className="field">
            <label htmlFor="checkout">Check-out</label>
            <input id="checkout" type="date" min={addDays(form.checkin, 1)} value={form.checkout} onChange={(e) => setForm({ ...form, checkout: e.target.value })} required />
          </div>
          <div className="field field--narrow">
            <label htmlFor="guests">Guests</label>
            <select id="guests" value={form.guests} onChange={(e) => setForm({ ...form, guests: Number(e.target.value) })}>
              {[1, 2, 3, 4].map((n) => (
                <option key={n}>{n}</option>
              ))}
            </select>
          </div>
          <button className="button button--primary" type="submit">
            Search hotels
          </button>
        </form>
      </section>

      {search && (
        <section className="results">
          <div className="results__header">
            <h2>
              {search.city} <span>· {prettyDate(search.checkin)} → {prettyDate(search.checkout)}</span>
            </h2>
          </div>
          {results.isPending && <Spinner label="Checking availability…" />}
          {results.isError && <ErrorBanner error={results.error} />}
          {results.data && results.data.items.length === 0 && <EmptyState title="No rooms left for these dates" />}
          <div className="stack">
            {results.data?.items.map((hotel) => (
              <HotelCard
                key={hotel.id}
                hotel={hotel}
                selectedRoomId={trip.stay?.hotel.id === hotel.id ? trip.stay.room.room_type_id : undefined}
                onSelect={(room) => choose(hotel, room)}
              />
            ))}
          </div>
        </section>
      )}
    </>
  );
}

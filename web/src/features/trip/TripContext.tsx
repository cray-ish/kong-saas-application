import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import type { FareClass, Fare, Flight, HotelOffer, RoomOffer } from "../../api/types";
import { readJson, writeJson } from "../../lib/storage";

/** The trip being put together before checkout: an optional flight and an optional hotel stay. */

export interface SelectedFlight {
  flight: Flight;
  fare: Fare;
  fareClass: FareClass;
  passengers: number;
}

export interface SelectedStay {
  hotel: Pick<HotelOffer, "id" | "name" | "city" | "stars" | "address">;
  room: RoomOffer;
  checkin: string;
  checkout: string;
  nights: number;
  rooms: number;
}

interface Trip {
  flight: SelectedFlight | null;
  stay: SelectedStay | null;
}

interface TripContextValue extends Trip {
  passengers: number;
  total: number;
  chooseFlight: (selection: SelectedFlight) => void;
  chooseStay: (selection: SelectedStay) => void;
  removeFlight: () => void;
  removeStay: () => void;
  clear: () => void;
}

const TripContext = createContext<TripContextValue | null>(null);
const STORAGE_KEY = "tripnest.trip";
const session = () => window.sessionStorage;
const EMPTY: Trip = { flight: null, stay: null };

export function TripProvider({ children }: { children: ReactNode }) {
  const [trip, setTrip] = useState<Trip>(() => readJson(session, STORAGE_KEY, EMPTY));

  useEffect(() => writeJson(session, STORAGE_KEY, trip), [trip]);

  const value = useMemo<TripContextValue>(() => {
    const flightTotal = trip.flight ? Number(trip.flight.fare.price) * trip.flight.passengers : 0;
    const stayTotal = trip.stay ? Number(trip.stay.room.total_price) : 0;
    return {
      ...trip,
      passengers: trip.flight?.passengers ?? 1,
      total: flightTotal + stayTotal,
      chooseFlight: (flight) => setTrip((t) => ({ ...t, flight })),
      chooseStay: (stay) => setTrip((t) => ({ ...t, stay })),
      removeFlight: () => setTrip((t) => ({ ...t, flight: null })),
      removeStay: () => setTrip((t) => ({ ...t, stay: null })),
      clear: () => setTrip(EMPTY),
    };
  }, [trip]);

  return <TripContext.Provider value={value}>{children}</TripContext.Provider>;
}

export function useTrip(): TripContextValue {
  const ctx = useContext(TripContext);
  if (!ctx) throw new Error("useTrip must be used inside <TripProvider>");
  return ctx;
}

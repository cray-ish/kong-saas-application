import { api } from "../lib/apiClient";
import type { Airport, Booking, BookingRequest, City, FareClass, Flight, HotelOffer, Page } from "./types";

export interface FlightSearch {
  origin: string;
  destination: string;
  date: string;
  passengers: number;
  fare_class?: FareClass;
  sort?: "price" | "departure" | "duration";
}

export interface HotelSearch {
  city: string;
  checkin: string;
  checkout: string;
  guests: number;
  rooms?: number;
  sort?: "price" | "rating" | "stars";
}

export const flightsApi = {
  search: (q: FlightSearch) => api.get<Page<Flight>>("/api/flights", { ...q, limit: 30 }),
  airports: (q: string) => api.get<Airport[]>("/api/airports", { q, limit: 8 }),
};

export const hotelsApi = {
  search: (q: HotelSearch) => api.get<Page<HotelOffer>>("/api/hotels", { ...q, limit: 30 }),
  cities: () => api.get<City[]>("/api/hotels/cities"),
};

/** OpenAI-style chat completion, as returned by Kong's AI Gateway whatever the provider behind it. */
export interface ChatCompletion {
  choices?: { message?: { content?: string } }[];
}

export const aiApi = {
  // Kong holds the provider keys, adds the assistant's instructions and picks the model; the app sends no model.
  chat: (messages: { role: string; content: string }[]) => api.post<ChatCompletion>("/ai/chat", { messages }),
};

export const bookingsApi = {
  create: (body: BookingRequest) => api.post<Booking>("/api/bookings", body),
  list: () => api.get<Page<Booking>>("/api/bookings", { limit: 50 }),
  get: (reference: string) => api.get<Booking>(`/api/bookings/${reference}`),
  cancel: (reference: string) => api.post<Booking>(`/api/bookings/${reference}/cancel`),
};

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
  model?: string;
  choices?: { message?: { content?: string }; finish_reason?: string }[];
  usage?: { prompt_tokens?: number; completion_tokens?: number; total_tokens?: number };
}

/** A model Nest can use, as listed by the gateway (GET /ai/models). "auto" lets Kong choose. */
export interface ChatModel {
  id: string;
  label: string;
  description: string;
}

/**
 * The AI Gateway: a separate entrance from the API gateway that serves this app, so AI calls are cross-origin (the
 * gateway allows this app's origin). Built for another host with VITE_AI_GATEWAY_URL; locally it is port 8010.
 */
export const AI_GATEWAY_URL: string =
  import.meta.env.VITE_AI_GATEWAY_URL || `${window.location.protocol}//${window.location.hostname}:8010`;

export const aiApi = {
  // The list of models comes from the AI Gateway, so adding a model is a gateway change, not an app release.
  models: () => api.get<{ data: ChatModel[] }>(`${AI_GATEWAY_URL}/ai/models`),
  // OpenAI format. The app names a model ("auto" or an id from models()); the AI Gateway holds the keys, maps the name
  // to a provider and adds the assistant's instructions. The headers say which model really answered.
  chat: (model: string, messages: { role: string; content: string }[]) =>
    api.postWithHeaders<ChatCompletion>(`${AI_GATEWAY_URL}/ai/chat/completions`, { model, messages }),
};

export const bookingsApi = {
  create: (body: BookingRequest) => api.post<Booking>("/api/bookings", body),
  list: () => api.get<Page<Booking>>("/api/bookings", { limit: 50 }),
  get: (reference: string) => api.get<Booking>(`/api/bookings/${reference}`),
  cancel: (reference: string) => api.post<Booking>(`/api/bookings/${reference}/cancel`),
};

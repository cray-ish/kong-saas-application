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
  // to a provider and adds the assistant's instructions. The headers say which model really answered, and the trace.
  // X-Conversation-Id: Kong puts it on the trace (session.id), so Langfuse shows a conversation's questions together.
  chat: (model: string, messages: { role: string; content: string }[], conversationId: string) =>
    api.postWithHeaders<ChatCompletion>(
      `${AI_GATEWAY_URL}/ai/chat/completions`,
      { model, messages },
      { "X-Conversation-Id": conversationId },
    ),
};

/**
 * Langfuse, where every Nest question is traced: a thumbs up or down on a reply becomes a score on that reply's trace
 * (the X-Trace-Id Kong returned with it). Signed with the Langfuse project's public key, which can add scores and
 * nothing else; without one (VITE_LANGFUSE_PUBLIC_KEY, set by make) the app shows no feedback buttons.
 */
const LANGFUSE_URL: string =
  import.meta.env.VITE_LANGFUSE_URL || `${window.location.protocol}//${window.location.hostname}:3300`;
const LANGFUSE_PUBLIC_KEY: string = import.meta.env.VITE_LANGFUSE_PUBLIC_KEY || "";

export const feedbackApi = {
  enabled: LANGFUSE_PUBLIC_KEY !== "",
  // One score per reply: its id comes from the trace, so changing your mind replaces the score instead of adding one.
  rate: async (traceId: string, helpful: boolean): Promise<void> => {
    const response = await fetch(`${LANGFUSE_URL}/api/public/scores`, {
      method: "POST",
      headers: { Authorization: `Bearer ${LANGFUSE_PUBLIC_KEY}`, "Content-Type": "application/json" },
      body: JSON.stringify({
        id: `${traceId}-user-feedback`,
        traceId,
        name: "user-feedback",
        value: helpful ? 1 : 0,
        dataType: "BOOLEAN",
      }),
    });
    if (!response.ok) throw new Error(`Langfuse answered ${response.status}`);
  },
};

export const bookingsApi = {
  create: (body: BookingRequest) => api.post<Booking>("/api/bookings", body),
  list: () => api.get<Page<Booking>>("/api/bookings", { limit: 50 }),
  get: (reference: string) => api.get<Booking>(`/api/bookings/${reference}`),
  cancel: (reference: string) => api.post<Booking>(`/api/bookings/${reference}/cancel`),
};

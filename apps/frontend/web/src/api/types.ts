// Mirrors the services' OpenAPI contracts. Money arrives as decimal strings.

export interface Page<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export type FareClass = "ECONOMY" | "PREMIUM_ECONOMY" | "BUSINESS";

export interface Airport {
  iata: string;
  name: string;
  city: string;
  country: string;
  timezone: string;
}

export interface Fare {
  fare_class: FareClass;
  price: string;
  currency: string;
  seats_available: number;
}

export interface Flight {
  id: number;
  flight_number: string;
  airline: { iata: string; name: string };
  origin: Airport;
  destination: Airport;
  departure_at: string;
  arrival_at: string;
  duration_minutes: number;
  distance_km: number;
  aircraft: string;
  fares: Fare[];
}

export interface RoomOffer {
  room_type_id: number;
  name: string;
  bed: string;
  capacity: number;
  rooms_available: number;
  nightly_price: string;
  total_price: string;
  currency: string;
}

export interface HotelOffer {
  id: number;
  name: string;
  city: string;
  country: string;
  nearest_airport: string;
  stars: number;
  rating: string;
  address: string;
  description: string;
  amenities: string[];
  nights: number;
  from_price: string;
  currency: string;
  rooms: RoomOffer[];
}

export interface City {
  city: string;
  country: string;
  nearest_airport: string;
  hotels: number;
}

export type BookingStatus = "PENDING" | "CONFIRMED" | "FAILED" | "CANCELLED";

export interface BookingItem {
  kind: "FLIGHT" | "HOTEL";
  title: string;
  amount: string;
  currency: string;
  status: "HELD" | "CONFIRMED" | "RELEASED";
  details: Record<string, string | number>;
}

export interface Passenger {
  first_name: string;
  last_name: string;
  date_of_birth: string;
  nationality: string;
  passport_number: string;
}

export interface Booking {
  reference: string;
  status: BookingStatus;
  contact_email: string;
  total_amount: string;
  currency: string;
  failure_reason: string | null;
  created_at: string;
  updated_at: string;
  items: BookingItem[];
  passengers: Passenger[];
}

export interface PassengerInput {
  first_name: string;
  last_name: string;
  date_of_birth: string;
  nationality: string;
  passport_number: string;
}

export interface BookingRequest {
  flight?: { flight_id: number; fare_class: FareClass };
  hotel?: { room_type_id: number; checkin: string; checkout: string; rooms: number };
  passengers: PassengerInput[];
  contact_email?: string;
  payment_token: string;
}

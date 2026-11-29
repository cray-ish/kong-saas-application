import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";

import { bookingsApi } from "../../api/endpoints";
import type { BookingRequest, PassengerInput } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { EmptyState, ErrorBanner } from "../../components/Feedback";
import { useTrip } from "../trip/TripContext";
import { TripSummary } from "./TripSummary";

// Stand-ins for a card form: the payment provider turns a card into a token in the browser.
const TEST_CARDS = [
  { token: "tok_visa", label: "Visa •••• 4242" },
  { token: "tok_mastercard", label: "Mastercard •••• 4444" },
  { token: "tok_declined", label: "Card that gets declined" },
];

const emptyPassenger = (): PassengerInput => ({
  first_name: "",
  last_name: "",
  date_of_birth: "",
  nationality: "",
  passport_number: "",
});

export function CheckoutPage() {
  const trip = useTrip();
  const { user, signIn } = useAuth();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const travelerCount = trip.passengers;

  const [passengers, setPassengers] = useState<PassengerInput[]>(() => Array.from({ length: travelerCount }, emptyPassenger));
  const [paymentToken, setPaymentToken] = useState(TEST_CARDS[0].token);

  const book = useMutation({
    mutationFn: (body: BookingRequest) => bookingsApi.create(body),
    onSuccess: (booking) => {
      queryClient.invalidateQueries({ queryKey: ["bookings"] });
      trip.clear();
      navigate(`/trips/${booking.reference}`, { state: { justBooked: true } });
    },
  });

  if (!trip.flight && !trip.stay) {
    return (
      <EmptyState title="Your trip is empty">
        <Link to="/">Search flights</Link> or <Link to="/hotels">find a hotel</Link>.
      </EmptyState>
    );
  }

  const update = (index: number, patch: Partial<PassengerInput>) =>
    setPassengers((list) => list.map((p, i) => (i === index ? { ...p, ...patch } : p)));

  const submit = (e: FormEvent) => {
    e.preventDefault();
    book.mutate({
      flight: trip.flight ? { flight_id: trip.flight.flight.id, fare_class: trip.flight.fareClass } : undefined,
      hotel: trip.stay
        ? { room_type_id: trip.stay.room.room_type_id, checkin: trip.stay.checkin, checkout: trip.stay.checkout, rooms: trip.stay.rooms }
        : undefined,
      passengers,
      payment_token: paymentToken,
    });
  };

  return (
    <div className="checkout">
      <form className="checkout__form" onSubmit={submit}>
        <h1>Checkout</h1>
        {!user && (
          <div className="banner">
            <strong>Sign in to book.</strong>{" "}
            <button className="link-button" type="button" onClick={signIn}>
              Sign in with your TripNest account
            </button>
          </div>
        )}

        {passengers.map((p, i) => (
          <fieldset key={i} className="card">
            <legend>Traveler {i + 1}</legend>
            <div className="grid">
              <div className="field">
                <label>First name</label>
                <input value={p.first_name} onChange={(e) => update(i, { first_name: e.target.value })} required maxLength={64} />
              </div>
              <div className="field">
                <label>Last name</label>
                <input value={p.last_name} onChange={(e) => update(i, { last_name: e.target.value })} required maxLength={64} />
              </div>
              <div className="field">
                <label>Date of birth</label>
                <input type="date" value={p.date_of_birth} onChange={(e) => update(i, { date_of_birth: e.target.value })} required />
              </div>
              <div className="field">
                <label>Nationality</label>
                <input
                  value={p.nationality}
                  placeholder="BD"
                  onChange={(e) => update(i, { nationality: e.target.value.toUpperCase() })}
                  pattern="[A-Z]{2}"
                  title="Two-letter country code, e.g. BD"
                  maxLength={2}
                  required
                />
              </div>
              <div className="field field--wide">
                <label>Passport number</label>
                <input
                  value={p.passport_number}
                  placeholder="A01234567"
                  onChange={(e) => update(i, { passport_number: e.target.value.toUpperCase() })}
                  pattern="[A-Z0-9]{6,12}"
                  title="6-12 letters and digits"
                  required
                />
              </div>
            </div>
          </fieldset>
        ))}

        <fieldset className="card">
          <legend>Payment</legend>
          <div className="radio-list">
            {TEST_CARDS.map((card) => (
              <label key={card.token} className="radio">
                <input type="radio" name="card" value={card.token} checked={paymentToken === card.token} onChange={() => setPaymentToken(card.token)} />
                {card.label}
              </label>
            ))}
          </div>
        </fieldset>

        {book.isError && <ErrorBanner error={book.error} />}

        <button className="button button--primary button--block" type="submit" disabled={!user || book.isPending}>
          {book.isPending ? "Booking…" : "Confirm and pay"}
        </button>
      </form>

      <TripSummary />
    </div>
  );
}

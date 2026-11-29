import { Link, useLocation, useParams } from "react-router";

import type { BookingItem } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { EmptyState, ErrorBanner, Spinner } from "../../components/Feedback";
import { fareLabel, money, prettyDate } from "../../lib/format";
import { StatusBadge } from "./StatusBadge";
import { useBooking, useCancelBooking } from "./useBookings";

function ItemDetails({ item }: { item: BookingItem }) {
  const d = item.details;
  if (item.kind === "FLIGHT") {
    return (
      <small>
        {d.airline_name} · {fareLabel[String(d.fare_class)]} · {d.seats} seat(s) · departs{" "}
        {new Date(String(d.departure_at)).toUTCString().slice(0, 22)} UTC
      </small>
    );
  }
  return (
    <small>
      {d.room_name} · {prettyDate(String(d.checkin))} → {prettyDate(String(d.checkout))}
    </small>
  );
}

export function TripDetailPage() {
  const { reference = "" } = useParams();
  const { user } = useAuth();
  const location = useLocation();
  const booking = useBooking(reference);
  const cancel = useCancelBooking();

  if (!user) return <EmptyState title="Sign in to see this trip" />;
  if (booking.isPending) return <Spinner />;
  if (booking.isError) return <ErrorBanner error={booking.error} />;

  const b = booking.data;
  return (
    <section className="detail">
      {location.state?.justBooked && b.status === "CONFIRMED" && (
        <div className="banner banner--success">
          <strong>You're all set!</strong> Confirmation sent to {b.contact_email}.
        </div>
      )}
      <div className="detail__head">
        <div>
          <p className="muted">Booking reference</p>
          <h1 className="mono">{b.reference}</h1>
        </div>
        <StatusBadge status={b.status} />
      </div>
      {b.failure_reason && <div className="banner banner--error">{b.failure_reason}</div>}

      <div className="card">
        {b.items.map((item) => (
          <div key={item.title} className="summary__item">
            <div>
              <strong>{item.title}</strong>
              <ItemDetails item={item} />
            </div>
            <div className="summary__price">{money(item.amount, item.currency)}</div>
          </div>
        ))}
        <div className="summary__total">
          <span>Total paid</span>
          <strong>{money(b.total_amount, b.currency)}</strong>
        </div>
      </div>

      <div className="card">
        <h3>Travelers</h3>
        {b.passengers.map((p) => (
          <div key={p.passport_number + p.first_name} className="traveler">
            <strong>
              {p.first_name} {p.last_name}
            </strong>
            <small>
              {p.nationality} · passport <span className="mono">{p.passport_number}</span>
            </small>
          </div>
        ))}
      </div>

      {cancel.isError && <ErrorBanner error={cancel.error} />}
      <div className="actions">
        <Link to="/trips">← All trips</Link>
        {b.status === "CONFIRMED" && (
          <button
            className="button button--danger"
            disabled={cancel.isPending}
            onClick={() => window.confirm(`Cancel booking ${b.reference}? You'll get a full refund.`) && cancel.mutate(b.reference)}
          >
            {cancel.isPending ? "Cancelling…" : "Cancel booking"}
          </button>
        )}
      </div>
    </section>
  );
}

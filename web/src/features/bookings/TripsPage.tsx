import { Link } from "react-router";

import { useAuth } from "../../auth/AuthContext";
import { EmptyState, ErrorBanner, Spinner } from "../../components/Feedback";
import { money } from "../../lib/format";
import { StatusBadge } from "./StatusBadge";
import { useMyBookings } from "./useBookings";

export function TripsPage() {
  const { user } = useAuth();
  const bookings = useMyBookings();

  if (!user) return <EmptyState title="Sign in to see your trips" />;

  return (
    <section>
      <h1>My trips</h1>
      {bookings.isPending && <Spinner />}
      {bookings.isError && <ErrorBanner error={bookings.error} />}
      {bookings.data?.items.length === 0 && (
        <EmptyState title="No trips yet">
          <Link to="/">Find a flight</Link>
        </EmptyState>
      )}
      <div className="stack">
        {bookings.data?.items.map((b) => (
          <Link key={b.reference} to={`/trips/${b.reference}`} className="card trip-row">
            <div>
              <span className="mono">{b.reference}</span>
              <strong>{b.items.map((i) => i.title).join(" + ")}</strong>
              <small>Booked {new Date(b.created_at).toLocaleString()}</small>
            </div>
            <div className="trip-row__end">
              <StatusBadge status={b.status} />
              <strong>{money(b.total_amount, b.currency)}</strong>
            </div>
          </Link>
        ))}
      </div>
    </section>
  );
}

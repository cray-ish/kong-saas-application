import { dayShift, fareLabel, localDate, localTime, money, prettyDate } from "../../lib/format";
import { useTrip } from "../trip/TripContext";

export function TripSummary({ editable = true }: { editable?: boolean }) {
  const { flight, stay, total, removeFlight, removeStay } = useTrip();

  return (
    <aside className="card summary">
      <h3>Your trip</h3>
      {flight && (
        <div className="summary__item">
          <div>
            <strong>
              {flight.flight.origin.city} → {flight.flight.destination.city}
            </strong>
            <small>
              {flight.flight.airline.name} {flight.flight.flight_number} · {fareLabel[flight.fareClass]} ·{" "}
              {flight.passengers} traveler{flight.passengers > 1 ? "s" : ""}
            </small>
            <small>
              {localDate(flight.flight.departure_at, flight.flight.origin.timezone)},{" "}
              {localTime(flight.flight.departure_at, flight.flight.origin.timezone)} →{" "}
              {localTime(flight.flight.arrival_at, flight.flight.destination.timezone)}
              {dayShift(flight.flight.departure_at, flight.flight.origin.timezone, flight.flight.arrival_at, flight.flight.destination.timezone) > 0 && " (+1)"}
            </small>
          </div>
          <div className="summary__price">
            {money(Number(flight.fare.price) * flight.passengers)}
            {editable && (
              <button className="link-button" onClick={removeFlight}>
                Remove
              </button>
            )}
          </div>
        </div>
      )}
      {stay && (
        <div className="summary__item">
          <div>
            <strong>{stay.hotel.name}</strong>
            <small>
              {stay.room.name} · {stay.nights} night{stay.nights > 1 ? "s" : ""}
            </small>
            <small>
              {prettyDate(stay.checkin)} → {prettyDate(stay.checkout)}
            </small>
          </div>
          <div className="summary__price">
            {money(stay.room.total_price)}
            {editable && (
              <button className="link-button" onClick={removeStay}>
                Remove
              </button>
            )}
          </div>
        </div>
      )}
      <div className="summary__total">
        <span>Total</span>
        <strong>{money(total)}</strong>
      </div>
    </aside>
  );
}

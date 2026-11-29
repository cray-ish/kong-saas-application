import type { Fare, Flight } from "../../api/types";
import { dayShift, duration, fareLabel, localTime, money } from "../../lib/format";

interface Props {
  flight: Flight;
  passengers: number;
  selectedFare?: string;
  onSelect: (fare: Fare) => void;
}

export function FlightCard({ flight, passengers, selectedFare, onSelect }: Props) {
  const shift = dayShift(flight.departure_at, flight.origin.timezone, flight.arrival_at, flight.destination.timezone);

  return (
    <article className="card flight">
      <div className="flight__airline">
        <span className="airline-badge">{flight.airline.iata}</span>
        <div>
          <strong>{flight.airline.name}</strong>
          <small>
            {flight.flight_number} · {flight.aircraft}
          </small>
        </div>
      </div>

      <div className="flight__times">
        <div>
          <span className="time">{localTime(flight.departure_at, flight.origin.timezone)}</span>
          <small>{flight.origin.iata}</small>
        </div>
        <div className="flight__line">
          <small>{duration(flight.duration_minutes)}</small>
          <span aria-hidden />
          <small>Nonstop · {flight.distance_km.toLocaleString()} km</small>
        </div>
        <div>
          <span className="time">
            {localTime(flight.arrival_at, flight.destination.timezone)}
            {shift > 0 && <sup>+{shift}</sup>}
          </span>
          <small>{flight.destination.iata}</small>
        </div>
      </div>

      <div className="flight__fares">
        {flight.fares.map((fare) => {
          const soldOut = fare.seats_available < passengers;
          return (
            <button
              key={fare.fare_class}
              className={`fare ${selectedFare === fare.fare_class ? "fare--selected" : ""}`}
              disabled={soldOut}
              onClick={() => onSelect(fare)}
            >
              <span>{fareLabel[fare.fare_class]}</span>
              <strong>{soldOut ? "Sold out" : money(fare.price)}</strong>
              {!soldOut && fare.seats_available <= 9 && <small>{fare.seats_available} left</small>}
            </button>
          );
        })}
      </div>
    </article>
  );
}

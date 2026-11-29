"""Business logic for the flights domain."""

import time
import uuid
from datetime import UTC, date, datetime, time as dtime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session
from tripnest_common.errors import BadRequestError, ConflictError, NotFoundError

from app.core.config import Settings
from app.models import Airport, FareClass, Flight, HoldStatus, SeatHold
from app.repositories import AirportRepository, FlightRepository, HoldRepository
from app.schemas import FlightSort, FlightSummary, HoldCreate, HoldOut


class FlightSearchService:
    def __init__(self, session: Session, settings: Settings) -> None:
        self.airports = AirportRepository(session)
        self.flights = FlightRepository(session)
        self.settings = settings

    def search(
        self,
        *,
        origin: str,
        destination: str,
        departure_date: date,
        passengers: int,
        fare_class: FareClass | None,
        sort: FlightSort,
        limit: int,
        offset: int,
    ) -> tuple[list[Flight], int]:
        origin_airport = self._airport(origin)
        destination_airport = self._airport(destination)
        if origin_airport.iata == destination_airport.iata:
            raise BadRequestError("Origin and destination must be different")

        # "Flights on 1 Dec" means 1 Dec in the origin's local time zone.
        tz = ZoneInfo(origin_airport.timezone)
        day_start = datetime.combine(departure_date, dtime.min, tzinfo=tz)
        window_start = max(day_start, datetime.now(UTC))  # never offer flights that already left
        window_end = day_start + timedelta(days=1)

        self._quote_fares_from_gds()
        return self.flights.search(
            origin=origin_airport.iata,
            destination=destination_airport.iata,
            departs_from=window_start,
            departs_until=window_end,
            seats=passengers,
            fare_class=fare_class,
            sort=sort,
            limit=limit,
            offset=offset,
        )

    def get(self, flight_id: int) -> Flight:
        flight = self.flights.get(flight_id)
        if flight is None:
            raise NotFoundError(f"Flight {flight_id} not found")
        return flight

    def search_airports(self, query: str, limit: int) -> list[Airport]:
        return self.airports.search(query.strip(), limit)

    def _airport(self, iata: str) -> Airport:
        airport = self.airports.get(iata)
        if airport is None:
            raise NotFoundError(f"Unknown airport '{iata.upper()}'")
        return airport

    def _quote_fares_from_gds(self) -> None:
        """Stand-in for the round trip to an external fare provider (see Settings.gds_latency_ms)."""
        if self.settings.gds_latency_ms > 0:
            time.sleep(self.settings.gds_latency_ms / 1000)


class SeatHoldService:
    """Takes seats out of inventory for bookings, and puts them back.

    Inventory changes use row-level locks, so two concurrent bookings can never
    oversell the last seat.
    """

    def __init__(self, session: Session) -> None:
        self.session = session
        self.flights = FlightRepository(session)
        self.holds = HoldRepository(session)

    def create(self, data: HoldCreate) -> HoldOut:
        fare = self.flights.get_fare_for_update(data.flight_id, data.fare_class)
        if fare is None:
            raise NotFoundError(f"Flight {data.flight_id} has no {data.fare_class} fare")
        if fare.flight.departure_at <= datetime.now(UTC):
            raise ConflictError("Flight has already departed", code="flight_departed")
        if fare.seats_available < data.seats:
            raise ConflictError(
                f"Only {fare.seats_available} {data.fare_class} seat(s) left on this flight",
                code="sold_out",
                details={"seats_available": fare.seats_available},
            )

        fare.seats_available -= data.seats
        hold = SeatHold(
            id=uuid.uuid4(),
            flight_id=data.flight_id,
            fare_class=data.fare_class,
            seats=data.seats,
            unit_price=fare.price,
            currency=fare.currency,
            status=HoldStatus.HELD,
            reference=data.reference,
        )
        self.holds.add(hold)
        self.session.commit()
        return self.get(hold.id)

    def confirm(self, hold_id: uuid.UUID) -> HoldOut:
        hold = self._locked(hold_id)
        if hold.status == HoldStatus.RELEASED:
            raise ConflictError("Hold was already released", code="hold_released")
        hold.status = HoldStatus.CONFIRMED
        self.session.commit()
        return self.get(hold_id)

    def release(self, hold_id: uuid.UUID) -> HoldOut:
        """Returns the seats to inventory. Idempotent; also used for cancellations."""
        hold = self._locked(hold_id)
        if hold.status != HoldStatus.RELEASED:
            fare = self.flights.get_fare_for_update(hold.flight_id, hold.fare_class)
            if fare is not None:
                fare.seats_available += hold.seats
            hold.status = HoldStatus.RELEASED
        self.session.commit()
        return self.get(hold_id)

    def get(self, hold_id: uuid.UUID) -> HoldOut:
        hold = self.holds.get(hold_id)
        if hold is None:
            raise NotFoundError(f"Hold {hold_id} not found")
        flight = hold.flight
        return HoldOut(
            id=hold.id,
            flight_id=hold.flight_id,
            fare_class=hold.fare_class,
            seats=hold.seats,
            unit_price=hold.unit_price,
            total_price=hold.unit_price * hold.seats,
            currency=hold.currency,
            status=hold.status,
            reference=hold.reference,
            flight=FlightSummary(
                flight_number=flight.flight_number,
                airline_name=flight.airline.name,
                origin_iata=flight.origin_iata,
                destination_iata=flight.destination_iata,
                departure_at=flight.departure_at,
                arrival_at=flight.arrival_at,
            ),
        )

    def _locked(self, hold_id: uuid.UUID) -> SeatHold:
        hold = self.holds.get_for_update(hold_id)
        if hold is None:
            raise NotFoundError(f"Hold {hold_id} not found")
        return hold

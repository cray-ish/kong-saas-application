"""Data access for the flights domain. Repositories never commit; services own transactions."""

import uuid
from datetime import datetime

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models import Airport, FareClass, Flight, FlightFare, SeatHold
from app.schemas import FlightSort

_FLIGHT_LOAD_OPTIONS = (
    joinedload(Flight.airline),
    joinedload(Flight.origin),
    joinedload(Flight.destination),
    selectinload(Flight.fares),
)


class AirportRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, iata: str) -> Airport | None:
        return self.session.get(Airport, iata.upper())

    def search(self, query: str, limit: int) -> list[Airport]:
        prefix, contains = f"{query}%", f"%{query}%"
        relevance = case(
            (Airport.iata == query.upper(), 0),
            (Airport.city.ilike(prefix), 1),
            (Airport.iata.ilike(prefix), 2),
            (Airport.name.ilike(prefix), 3),
            else_=4,
        )
        stmt = (
            select(Airport)
            .where(or_(Airport.iata.ilike(prefix), Airport.city.ilike(contains), Airport.name.ilike(contains)))
            .order_by(relevance, Airport.city, Airport.iata)
            .limit(limit)
        )
        return list(self.session.scalars(stmt))


class FlightRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, flight_id: int) -> Flight | None:
        stmt = select(Flight).where(Flight.id == flight_id).options(*_FLIGHT_LOAD_OPTIONS)
        return self.session.scalars(stmt).first()

    def search(
        self,
        *,
        origin: str,
        destination: str,
        departs_from: datetime,
        departs_until: datetime,
        seats: int,
        fare_class: FareClass | None,
        sort: FlightSort,
        limit: int,
        offset: int,
    ) -> tuple[list[Flight], int]:
        """Flights on a route in a time window that still have `seats` available in a fare."""
        min_price = func.min(FlightFare.price).label("min_price")
        candidates = (
            select(Flight.id, Flight.departure_at, Flight.duration_minutes, min_price)
            .join(FlightFare, FlightFare.flight_id == Flight.id)
            .where(
                Flight.origin_iata == origin,
                Flight.destination_iata == destination,
                Flight.departure_at >= departs_from,
                Flight.departure_at < departs_until,
                FlightFare.seats_available >= seats,
            )
            .group_by(Flight.id)
        )
        if fare_class is not None:
            candidates = candidates.where(FlightFare.fare_class == fare_class)

        total = self.session.scalar(select(func.count()).select_from(candidates.subquery())) or 0

        order_by = {
            FlightSort.PRICE: (min_price, Flight.departure_at),
            FlightSort.DEPARTURE: (Flight.departure_at,),
            FlightSort.DURATION: (Flight.duration_minutes, Flight.departure_at),
        }[sort]
        page = self.session.execute(candidates.order_by(*order_by).limit(limit).offset(offset))
        ids = [row.id for row in page]
        if not ids:
            return [], total

        flights = {f.id: f for f in self.session.scalars(select(Flight).where(Flight.id.in_(ids)).options(*_FLIGHT_LOAD_OPTIONS))}
        return [flights[i] for i in ids], total

    def get_fare_for_update(self, flight_id: int, fare_class: FareClass) -> FlightFare | None:
        stmt = (
            select(FlightFare)
            .where(FlightFare.flight_id == flight_id, FlightFare.fare_class == fare_class)
            .with_for_update()
        )
        return self.session.scalars(stmt).first()


class HoldRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, hold: SeatHold) -> None:
        self.session.add(hold)

    def get_for_update(self, hold_id: uuid.UUID) -> SeatHold | None:
        stmt = select(SeatHold).where(SeatHold.id == hold_id).with_for_update()
        return self.session.scalars(stmt).first()

    def get(self, hold_id: uuid.UUID) -> SeatHold | None:
        stmt = select(SeatHold).where(SeatHold.id == hold_id).options(joinedload(SeatHold.flight).joinedload(Flight.airline))
        return self.session.scalars(stmt).first()

"""Data access for the hotels domain. Repositories never commit; services own transactions."""

import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import Row, func, select, update
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models import Hotel, RoomHold, RoomInventory, RoomType


@dataclass(frozen=True)
class RoomAvailability:
    room_type_id: int
    hotel_id: int
    stay_price: Decimal  # one room, all nights
    rooms_available: int


class HotelRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, hotel_id: int) -> Hotel | None:
        stmt = select(Hotel).where(Hotel.id == hotel_id).options(selectinload(Hotel.room_types))
        return self.session.scalars(stmt).first()

    def in_city(self, city: str, min_stars: int | None) -> list[Hotel]:
        stmt = select(Hotel).where(func.lower(Hotel.city) == city.lower()).options(selectinload(Hotel.room_types))
        if min_stars:
            stmt = stmt.where(Hotel.stars >= min_stars)
        return list(self.session.scalars(stmt))

    def cities(self) -> list[Row]:
        stmt = (
            select(Hotel.city, Hotel.country, func.min(Hotel.nearest_airport).label("nearest_airport"), func.count().label("hotels"))
            .group_by(Hotel.city, Hotel.country)
            .order_by(Hotel.city)
        )
        return list(self.session.execute(stmt))


class InventoryRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def availability(
        self, hotel_ids: list[int], checkin: date, checkout: date, min_capacity: int, rooms: int
    ) -> list[RoomAvailability]:
        """Room types that have `rooms` free on every night of the stay."""
        nights = (checkout - checkin).days
        stmt = (
            select(
                RoomInventory.room_type_id,
                RoomType.hotel_id,
                func.sum(RoomInventory.price).label("stay_price"),
                func.min(RoomInventory.rooms_available).label("rooms_available"),
            )
            .join(RoomType, RoomType.id == RoomInventory.room_type_id)
            .where(
                RoomType.hotel_id.in_(hotel_ids),
                RoomType.capacity >= min_capacity,
                RoomInventory.night >= checkin,
                RoomInventory.night < checkout,
            )
            .group_by(RoomInventory.room_type_id, RoomType.hotel_id)
            .having(func.count() == nights, func.min(RoomInventory.rooms_available) >= rooms)
        )
        return [RoomAvailability(*row) for row in self.session.execute(stmt)]

    def take_rooms(self, room_type_id: int, checkin: date, checkout: date, rooms: int) -> list[Decimal]:
        """Atomically decrements every night of the stay; returns nightly prices of the nights taken."""
        stmt = (
            update(RoomInventory)
            .where(
                RoomInventory.room_type_id == room_type_id,
                RoomInventory.night >= checkin,
                RoomInventory.night < checkout,
                RoomInventory.rooms_available >= rooms,
            )
            .values(rooms_available=RoomInventory.rooms_available - rooms)
            .returning(RoomInventory.price)
        )
        return list(self.session.scalars(stmt))

    def return_rooms(self, room_type_id: int, checkin: date, checkout: date, rooms: int) -> None:
        stmt = (
            update(RoomInventory)
            .where(
                RoomInventory.room_type_id == room_type_id,
                RoomInventory.night >= checkin,
                RoomInventory.night < checkout,
            )
            .values(rooms_available=RoomInventory.rooms_available + rooms)
        )
        self.session.execute(stmt)


class HoldRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, hold: RoomHold) -> None:
        self.session.add(hold)

    def get(self, hold_id: uuid.UUID) -> RoomHold | None:
        stmt = select(RoomHold).where(RoomHold.id == hold_id).options(joinedload(RoomHold.room_type).joinedload(RoomType.hotel))
        return self.session.scalars(stmt).first()

    def get_for_update(self, hold_id: uuid.UUID) -> RoomHold | None:
        return self.session.scalars(select(RoomHold).where(RoomHold.id == hold_id).with_for_update()).first()

    def room_type(self, room_type_id: int) -> RoomType | None:
        return self.session.get(RoomType, room_type_id)

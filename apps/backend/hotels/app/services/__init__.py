"""Business logic for the hotels domain."""

import uuid
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy.orm import Session
from tripnest_common.errors import BadRequestError, ConflictError, NotFoundError

from app.core.config import Settings
from app.models import HoldStatus, Hotel, RoomHold
from app.repositories import HoldRepository, HotelRepository, InventoryRepository, RoomAvailability
from app.schemas import CityOut, HoldCreate, HoldOut, HotelOffer, HotelOut, HotelSort, HotelSummary, RoomOffer, StayQuery

CENT = Decimal("0.01")


class HotelSearchService:
    def __init__(self, session: Session, settings: Settings) -> None:
        self.hotels = HotelRepository(session)
        self.inventory = InventoryRepository(session)
        self.settings = settings

    def cities(self) -> list[CityOut]:
        return [CityOut(city=r.city, country=r.country, nearest_airport=r.nearest_airport, hotels=r.hotels) for r in self.hotels.cities()]

    def search(
        self, *, city: str, stay: StayQuery, min_stars: int | None, sort: HotelSort, limit: int, offset: int
    ) -> tuple[list[HotelOffer], int]:
        self._validate_stay(stay)
        hotels = self.hotels.in_city(city, min_stars)
        if not hotels:
            return [], 0

        offers = [o for o in self._offers(hotels, stay) if o.rooms]
        sort_key = {
            HotelSort.PRICE: lambda o: (o.from_price, -o.rating),
            HotelSort.RATING: lambda o: (-o.rating, o.from_price),
            HotelSort.STARS: lambda o: (-o.stars, o.from_price),
        }[sort]
        offers.sort(key=sort_key)
        return offers[offset : offset + limit], len(offers)

    def get(self, hotel_id: int, stay: StayQuery | None) -> HotelOut | HotelOffer:
        hotel = self.hotels.get(hotel_id)
        if hotel is None:
            raise NotFoundError(f"Hotel {hotel_id} not found")
        if stay is None:
            return HotelOut.model_validate(hotel)
        self._validate_stay(stay)
        return self._offers([hotel], stay)[0]

    def _offers(self, hotels: list[Hotel], stay: StayQuery) -> list[HotelOffer]:
        availability: dict[int, RoomAvailability] = {
            a.room_type_id: a
            for a in self.inventory.availability(
                [h.id for h in hotels], stay.checkin, stay.checkout, stay.guests_per_room, stay.rooms
            )
        }
        offers: list[HotelOffer] = []
        for hotel in hotels:
            rooms = [
                RoomOffer(
                    room_type_id=rt.id,
                    name=rt.name,
                    bed=rt.bed,
                    capacity=rt.capacity,
                    rooms_available=availability[rt.id].rooms_available,
                    nightly_price=(availability[rt.id].stay_price / stay.nights).quantize(CENT, ROUND_HALF_UP),
                    total_price=availability[rt.id].stay_price * stay.rooms,
                )
                for rt in hotel.room_types
                if rt.id in availability
            ]
            rooms.sort(key=lambda r: r.total_price)
            offers.append(
                HotelOffer(
                    **HotelOut.model_validate(hotel).model_dump(),
                    nights=stay.nights,
                    from_price=rooms[0].total_price if rooms else Decimal("0"),
                    rooms=rooms,
                )
            )
        return offers

    def _validate_stay(self, stay: StayQuery) -> None:
        if stay.checkout <= stay.checkin:
            raise BadRequestError("checkout must be after checkin")
        if stay.checkin < datetime.now(UTC).date():
            raise BadRequestError("checkin can't be in the past")
        if stay.nights > self.settings.max_stay_nights:
            raise BadRequestError(f"Stays are limited to {self.settings.max_stay_nights} nights")
        if stay.guests > stay.rooms * 4:
            raise BadRequestError("Too many guests for the number of rooms (max 4 per room)")


class RoomHoldService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.inventory = InventoryRepository(session)
        self.holds = HoldRepository(session)

    def create(self, data: HoldCreate) -> HoldOut:
        room_type = self.holds.room_type(data.room_type_id)
        if room_type is None:
            raise NotFoundError(f"Room type {data.room_type_id} not found")

        nights = (data.checkout - data.checkin).days
        nightly_prices = self.inventory.take_rooms(data.room_type_id, data.checkin, data.checkout, data.rooms)
        if len(nightly_prices) != nights:
            # Some night is sold out (or outside the bookable window): undo the partial update.
            self.session.rollback()
            raise ConflictError("No rooms of this type left for all nights of the stay", code="sold_out")

        hold = RoomHold(
            id=uuid.uuid4(),
            room_type_id=data.room_type_id,
            checkin=data.checkin,
            checkout=data.checkout,
            rooms=data.rooms,
            total_price=sum(nightly_prices, Decimal("0")) * data.rooms,
            currency="USD",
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
        """Returns the rooms to inventory. Idempotent; also used for cancellations."""
        hold = self._locked(hold_id)
        if hold.status != HoldStatus.RELEASED:
            self.inventory.return_rooms(hold.room_type_id, hold.checkin, hold.checkout, hold.rooms)
            hold.status = HoldStatus.RELEASED
        self.session.commit()
        return self.get(hold_id)

    def get(self, hold_id: uuid.UUID) -> HoldOut:
        hold = self.holds.get(hold_id)
        if hold is None:
            raise NotFoundError(f"Hold {hold_id} not found")
        room_type = hold.room_type
        return HoldOut(
            id=hold.id,
            room_type_id=hold.room_type_id,
            checkin=hold.checkin,
            checkout=hold.checkout,
            nights=(hold.checkout - hold.checkin).days,
            rooms=hold.rooms,
            total_price=hold.total_price,
            currency=hold.currency,
            status=hold.status,
            reference=hold.reference,
            hotel=HotelSummary(
                hotel_id=room_type.hotel.id,
                hotel_name=room_type.hotel.name,
                city=room_type.hotel.city,
                room_name=room_type.name,
            ),
        )

    def _locked(self, hold_id: uuid.UUID) -> RoomHold:
        hold = self.holds.get_for_update(hold_id)
        if hold is None:
            raise NotFoundError(f"Hold {hold_id} not found")
        return hold

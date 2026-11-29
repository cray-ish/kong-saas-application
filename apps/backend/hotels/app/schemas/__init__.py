"""Pydantic models that define the hotels API contract."""

import enum
import uuid
from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models import HoldStatus


class _Schema(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class RoomOffer(BaseModel):
    room_type_id: int
    name: str = Field(examples=["Deluxe King"])
    bed: str = Field(examples=["1 king bed"])
    capacity: int = Field(description="Max guests per room")
    rooms_available: int
    nightly_price: Decimal = Field(description="Average price per room per night")
    total_price: Decimal = Field(description="Price for all requested rooms and nights")
    currency: str = "USD"


class HotelOut(_Schema):
    id: int
    name: str = Field(examples=["Harbor View Tokyo"])
    city: str = Field(examples=["Tokyo"])
    country: str = Field(examples=["JP"])
    nearest_airport: str = Field(description="IATA code of the nearest airport served by TripNest", examples=["HND"])
    stars: int = Field(ge=1, le=5)
    rating: Decimal = Field(description="Guest rating out of 10", examples=["8.7"])
    address: str
    description: str
    amenities: list[str]


class HotelOffer(HotelOut):
    nights: int
    from_price: Decimal = Field(description="Cheapest total price for the stay")
    currency: str = "USD"
    rooms: list[RoomOffer]


class CityOut(BaseModel):
    city: str
    country: str
    nearest_airport: str
    hotels: int


class HotelSort(enum.StrEnum):
    PRICE = "price"
    RATING = "rating"
    STARS = "stars"


class StayQuery(BaseModel):
    checkin: date
    checkout: date
    guests: int = 2
    rooms: int = 1

    @property
    def nights(self) -> int:
        return (self.checkout - self.checkin).days

    @property
    def guests_per_room(self) -> int:
        return -(-self.guests // self.rooms)  # ceiling division


# --- Internal (service-to-service) contracts -------------------------------------------


class HoldCreate(BaseModel):
    room_type_id: int
    checkin: date
    checkout: date
    rooms: int = Field(default=1, ge=1, le=5)
    reference: str | None = Field(default=None, max_length=64)

    @model_validator(mode="after")
    def _check_dates(self) -> "HoldCreate":
        if self.checkout <= self.checkin:
            raise ValueError("checkout must be after checkin")
        return self


class HotelSummary(BaseModel):
    hotel_id: int
    hotel_name: str
    city: str
    room_name: str


class HoldOut(BaseModel):
    id: uuid.UUID
    room_type_id: int
    checkin: date
    checkout: date
    nights: int
    rooms: int
    total_price: Decimal
    currency: str
    status: HoldStatus
    reference: str | None
    hotel: HotelSummary

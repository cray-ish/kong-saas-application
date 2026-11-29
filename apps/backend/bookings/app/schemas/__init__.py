"""Pydantic models that define the bookings API contract."""

import enum
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models import BookingStatus, ItemKind, ItemStatus


class FareClass(enum.StrEnum):
    ECONOMY = "ECONOMY"
    PREMIUM_ECONOMY = "PREMIUM_ECONOMY"
    BUSINESS = "BUSINESS"


class FlightSelection(BaseModel):
    flight_id: int = Field(ge=1, description="`id` from GET /api/flights")
    fare_class: FareClass


class HotelSelection(BaseModel):
    room_type_id: int = Field(ge=1, description="`rooms[].room_type_id` from GET /api/hotels")
    checkin: date
    checkout: date
    rooms: int = Field(default=1, ge=1, le=5)

    @model_validator(mode="after")
    def _check_dates(self) -> "HotelSelection":
        if self.checkout <= self.checkin:
            raise ValueError("checkout must be after checkin")
        return self


class PassengerIn(BaseModel):
    first_name: str = Field(min_length=1, max_length=64, examples=["Alice"])
    last_name: str = Field(min_length=1, max_length=64, examples=["Rahman"])
    date_of_birth: date = Field(examples=["1990-04-12"])
    nationality: str = Field(pattern=r"^[A-Z]{2}$", description="ISO 3166-1 alpha-2", examples=["BD"])
    passport_number: str = Field(pattern=r"^[A-Z0-9]{6,12}$", examples=["A01234567"])


class BookingCreate(BaseModel):
    flight: FlightSelection | None = None
    hotel: HotelSelection | None = None
    passengers: list[PassengerIn] = Field(min_length=1, max_length=9)
    contact_email: str | None = Field(
        default=None,
        pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
        description="Defaults to the signed-in user's email",
        examples=["alice@example.com"],
    )
    payment_token: str = Field(
        description="Tokenised card from the payment provider. Test tokens: `tok_visa`, `tok_mastercard` "
        "(succeed), `tok_declined`, `tok_insufficient_funds` (fail).",
        examples=["tok_visa"],
    )

    @model_validator(mode="after")
    def _needs_something_to_book(self) -> "BookingCreate":
        if self.flight is None and self.hotel is None:
            raise ValueError("A booking needs a flight, a hotel, or both")
        return self


class BookingItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    kind: ItemKind
    title: str = Field(examples=["EK048 DXB → LHR"])
    amount: Decimal
    currency: str
    status: ItemStatus
    details: dict[str, Any]


class PassengerOut(BaseModel):
    first_name: str
    last_name: str
    date_of_birth: date
    nationality: str
    passport_number: str = Field(description="Masked; the full number is never returned", examples=["•••••4567"])


class BookingOut(BaseModel):
    reference: str = Field(examples=["K7QX2M"])
    status: BookingStatus
    contact_email: str
    total_amount: Decimal
    currency: str
    failure_reason: str | None = None
    created_at: datetime
    updated_at: datetime
    items: list[BookingItemOut]
    passengers: list[PassengerOut]

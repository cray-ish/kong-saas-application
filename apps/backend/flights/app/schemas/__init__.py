"""Pydantic models that define the flights API contract."""

import enum
import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.models import FareClass, HoldStatus


class _Schema(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class AirportOut(_Schema):
    iata: str = Field(examples=["DXB"])
    name: str = Field(examples=["Dubai International Airport"])
    city: str = Field(examples=["Dubai"])
    country: str = Field(description="ISO 3166-1 alpha-2 country code", examples=["AE"])
    timezone: str = Field(description="IANA time zone", examples=["Asia/Dubai"])


class AirlineOut(_Schema):
    iata: str = Field(examples=["EK"])
    name: str = Field(examples=["Emirates"])


class FareOut(_Schema):
    fare_class: FareClass
    price: Decimal = Field(description="Price per passenger", examples=["642.00"])
    currency: str = Field(examples=["USD"])
    seats_available: int


class FlightOut(_Schema):
    id: int
    flight_number: str = Field(examples=["EK001"])
    airline: AirlineOut
    origin: AirportOut
    destination: AirportOut
    departure_at: datetime = Field(description="Departure time (UTC). Use origin.timezone for local time.")
    arrival_at: datetime = Field(description="Arrival time (UTC). Use destination.timezone for local time.")
    duration_minutes: int
    distance_km: int
    aircraft: str = Field(examples=["Airbus A380-800"])
    fares: list[FareOut]


class FlightSort(enum.StrEnum):
    PRICE = "price"
    DEPARTURE = "departure"
    DURATION = "duration"


# --- Internal (service-to-service) contracts -------------------------------------------


class HoldCreate(BaseModel):
    flight_id: int
    fare_class: FareClass
    seats: int = Field(ge=1, le=9)
    reference: str | None = Field(default=None, max_length=64, description="Caller's reference, e.g. booking reference")


class FlightSummary(_Schema):
    flight_number: str
    airline_name: str
    origin_iata: str
    destination_iata: str
    departure_at: datetime
    arrival_at: datetime


class HoldOut(_Schema):
    id: uuid.UUID
    flight_id: int
    fare_class: FareClass
    seats: int
    unit_price: Decimal
    total_price: Decimal
    currency: str
    status: HoldStatus
    reference: str | None
    flight: FlightSummary

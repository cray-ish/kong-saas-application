"""SQLAlchemy ORM models for the flights domain."""

import enum
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Identity,
    Index,
    Integer,
    MetaData,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_name)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


class FareClass(enum.StrEnum):
    ECONOMY = "ECONOMY"
    PREMIUM_ECONOMY = "PREMIUM_ECONOMY"
    BUSINESS = "BUSINESS"


class HoldStatus(enum.StrEnum):
    HELD = "HELD"
    CONFIRMED = "CONFIRMED"
    RELEASED = "RELEASED"


def _str_enum(enum_cls: type[enum.Enum]) -> Enum:
    # Stored as VARCHAR (no native PG enum) so adding values never needs a type migration.
    return Enum(enum_cls, native_enum=False, length=20, values_callable=lambda e: [m.value for m in e])


class Airport(Base):
    __tablename__ = "airports"

    iata: Mapped[str] = mapped_column(String(3), primary_key=True)
    name: Mapped[str] = mapped_column(String(128))
    city: Mapped[str] = mapped_column(String(64), index=True)
    country: Mapped[str] = mapped_column(String(2))
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    timezone: Mapped[str] = mapped_column(String(64))


class Airline(Base):
    __tablename__ = "airlines"

    iata: Mapped[str] = mapped_column(String(2), primary_key=True)
    name: Mapped[str] = mapped_column(String(64))
    country: Mapped[str] = mapped_column(String(2))


class Flight(Base):
    __tablename__ = "flights"
    __table_args__ = (Index("ix_flights_route_departure", "origin_iata", "destination_iata", "departure_at"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    flight_number: Mapped[str] = mapped_column(String(8))
    airline_iata: Mapped[str] = mapped_column(ForeignKey("airlines.iata"))
    origin_iata: Mapped[str] = mapped_column(ForeignKey("airports.iata"))
    destination_iata: Mapped[str] = mapped_column(ForeignKey("airports.iata"))
    departure_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    arrival_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    duration_minutes: Mapped[int] = mapped_column(Integer)
    distance_km: Mapped[int] = mapped_column(Integer)
    aircraft: Mapped[str] = mapped_column(String(32))

    airline: Mapped[Airline] = relationship()
    origin: Mapped[Airport] = relationship(foreign_keys=[origin_iata])
    destination: Mapped[Airport] = relationship(foreign_keys=[destination_iata])
    fares: Mapped[list["FlightFare"]] = relationship(back_populates="flight", order_by="FlightFare.price")


class FlightFare(Base):
    __tablename__ = "flight_fares"
    __table_args__ = (
        UniqueConstraint("flight_id", "fare_class", name="uq_flight_fares_flight_class"),
        CheckConstraint("seats_available >= 0 AND seats_available <= seats_total", name="seats"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    flight_id: Mapped[int] = mapped_column(ForeignKey("flights.id", ondelete="CASCADE"))
    fare_class: Mapped[FareClass] = mapped_column(_str_enum(FareClass))
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    currency: Mapped[str] = mapped_column(String(3))
    seats_total: Mapped[int] = mapped_column(Integer)
    seats_available: Mapped[int] = mapped_column(Integer)

    flight: Mapped[Flight] = relationship(back_populates="fares")


class SeatHold(Base):
    """Seats taken out of inventory for a booking that is in progress or confirmed."""

    __tablename__ = "seat_holds"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    flight_id: Mapped[int] = mapped_column(ForeignKey("flights.id"), index=True)
    fare_class: Mapped[FareClass] = mapped_column(_str_enum(FareClass))
    seats: Mapped[int] = mapped_column(Integer)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    currency: Mapped[str] = mapped_column(String(3))
    status: Mapped[HoldStatus] = mapped_column(_str_enum(HoldStatus))
    reference: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    flight: Mapped[Flight] = relationship()

"""SQLAlchemy ORM models for the hotels domain."""

import enum
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Identity,
    Integer,
    MetaData,
    Numeric,
    SmallInteger,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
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


class HoldStatus(enum.StrEnum):
    HELD = "HELD"
    CONFIRMED = "CONFIRMED"
    RELEASED = "RELEASED"


class Hotel(Base):
    __tablename__ = "hotels"

    id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    name: Mapped[str] = mapped_column(String(128))
    city: Mapped[str] = mapped_column(String(64), index=True)
    country: Mapped[str] = mapped_column(String(2))
    nearest_airport: Mapped[str] = mapped_column(String(3))
    stars: Mapped[int] = mapped_column(SmallInteger)
    rating: Mapped[Decimal] = mapped_column(Numeric(2, 1))
    address: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text)
    amenities: Mapped[list[str]] = mapped_column(JSON().with_variant(JSONB(), "postgresql"))

    room_types: Mapped[list["RoomType"]] = relationship(back_populates="hotel", order_by="RoomType.base_price")


class RoomType(Base):
    __tablename__ = "room_types"

    id: Mapped[int] = mapped_column(Integer, Identity(), primary_key=True)
    hotel_id: Mapped[int] = mapped_column(ForeignKey("hotels.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(64))
    bed: Mapped[str] = mapped_column(String(32))
    capacity: Mapped[int] = mapped_column(SmallInteger)
    base_price: Mapped[Decimal] = mapped_column(Numeric(10, 2))

    hotel: Mapped[Hotel] = relationship(back_populates="room_types")


class RoomInventory(Base):
    """Rooms of one type still available on one night, and that night's price."""

    __tablename__ = "room_inventory"
    __table_args__ = (CheckConstraint("rooms_available >= 0 AND rooms_available <= rooms_total", name="rooms"),)

    room_type_id: Mapped[int] = mapped_column(ForeignKey("room_types.id", ondelete="CASCADE"), primary_key=True)
    night: Mapped[date] = mapped_column(Date, primary_key=True)
    rooms_total: Mapped[int] = mapped_column(Integer)
    rooms_available: Mapped[int] = mapped_column(Integer)
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2))


class RoomHold(Base):
    __tablename__ = "room_holds"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    room_type_id: Mapped[int] = mapped_column(ForeignKey("room_types.id"), index=True)
    checkin: Mapped[date] = mapped_column(Date)
    checkout: Mapped[date] = mapped_column(Date)
    rooms: Mapped[int] = mapped_column(Integer)
    total_price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    currency: Mapped[str] = mapped_column(String(3))
    status: Mapped[HoldStatus] = mapped_column(
        Enum(HoldStatus, native_enum=False, length=20, values_callable=lambda e: [m.value for m in e])
    )
    reference: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    room_type: Mapped[RoomType] = relationship()

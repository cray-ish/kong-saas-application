"""Data access for bookings. Repositories never commit; services own transactions."""

from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session, selectinload

from app.models import Booking, BookingStatus


class BookingRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, booking: Booking) -> None:
        self.session.add(booking)

    def reference_exists(self, reference: str) -> bool:
        return bool(self.session.scalar(select(exists().where(Booking.reference == reference))))

    def get_owned(self, reference: str, owner_type: str, owner_id: str) -> Booking | None:
        stmt = (
            select(Booking)
            .where(Booking.reference == reference.upper(), Booking.owner_type == owner_type, Booking.owner_id == owner_id)
            .options(selectinload(Booking.items), selectinload(Booking.passengers))
        )
        return self.session.scalars(stmt).first()

    def list_owned(
        self, owner_type: str, owner_id: str, status: BookingStatus | None, limit: int, offset: int
    ) -> tuple[list[Booking], int]:
        conditions = [Booking.owner_type == owner_type, Booking.owner_id == owner_id]
        if status is not None:
            conditions.append(Booking.status == status)
        total = self.session.scalar(select(func.count()).select_from(Booking).where(*conditions)) or 0
        stmt = (
            select(Booking)
            .where(*conditions)
            .order_by(Booking.created_at.desc())
            .limit(limit)
            .offset(offset)
            .options(selectinload(Booking.items), selectinload(Booking.passengers))
        )
        return list(self.session.scalars(stmt)), total

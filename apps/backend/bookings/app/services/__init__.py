"""The booking flow: hold inventory in other services, take payment, confirm.

    create booking (PENDING)
      → hold seats in flights-svc        ┐
      → hold rooms in hotels-svc         │ any failure: release every hold,
      → charge the payment token         │ refund if charged, mark FAILED
      → confirm every hold               ┘
    → CONFIRMED

This is a simple saga with compensating actions: each step that changes another
service's data has a matching undo (release), and holds are idempotent, so
retrying an undo is always safe.
"""

import logging
import secrets
from decimal import Decimal

from opentelemetry import metrics
from sqlalchemy.orm import Session
from tripnest_common.errors import ConflictError, DomainError, NotFoundError
from tripnest_common.identity import Identity

from app.clients import FlightsClient, HotelsClient
from app.clients.payments import PaymentGateway
from app.core.security import PassportCipher
from app.models import Booking, BookingItem, BookingStatus, ItemKind, ItemStatus, Passenger
from app.repositories import BookingRepository
from app.schemas import BookingCreate, BookingItemOut, BookingOut, FlightSelection, HotelSelection, PassengerOut

logger = logging.getLogger("bookings.service")

# What the business sees (Prometheus: tripnest_bookings_total, tripnest_bookings_value_total). Every attribute has a
# handful of values: outcome, what was booked, who booked it, and for a failure the error's code, never its message.
_meter = metrics.get_meter("tripnest.bookings")
_bookings = _meter.create_counter(
    "tripnest.bookings", unit="{booking}", description="Bookings by outcome: confirmed, failed or cancelled"
)
_booked_value = _meter.create_counter(
    "tripnest.bookings.value", unit="{amount}", description="Value of confirmed bookings, in the booking's currency"
)


def _requested(data: BookingCreate) -> str:
    """What the booking is for: flight, hotel or flight+hotel."""
    return "+".join(kind for kind, chosen in (("flight", data.flight), ("hotel", data.hotel)) if chosen) or "nothing"


def _booked(booking: Booking) -> str:
    return "+".join(sorted({item.kind.lower() for item in booking.items})) or "nothing"

_REFERENCE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O, 1/I lookalikes


class BookingService:
    def __init__(
        self,
        session: Session,
        flights: FlightsClient,
        hotels: HotelsClient,
        payments: PaymentGateway,
        cipher: PassportCipher,
    ) -> None:
        self.session = session
        self.bookings = BookingRepository(session)
        self.flights = flights
        self.hotels = hotels
        self.payments = payments
        self.cipher = cipher

    # --- Commands -------------------------------------------------------------------------

    def create(self, identity: Identity, data: BookingCreate) -> Booking:
        owner_type, owner_id = identity.owner
        booking = Booking(
            reference=self._new_reference(),
            owner_type=owner_type,
            owner_id=owner_id,
            contact_email=data.contact_email or identity.email or "unknown@tripnest.invalid",
            status=BookingStatus.PENDING,
            total_amount=Decimal("0"),
            currency="USD",
            passengers=[
                Passenger(
                    first_name=p.first_name,
                    last_name=p.last_name,
                    date_of_birth=p.date_of_birth,
                    nationality=p.nationality,
                    passport_encrypted=self.cipher.encrypt(p.passport_number),
                    passport_last4=p.passport_number[-4:],
                )
                for p in data.passengers
            ],
        )
        self.bookings.add(booking)
        self.session.commit()  # the booking exists (PENDING) before we touch other services

        try:
            if data.flight:
                self._hold_flight(booking, data.flight, seats=len(data.passengers))
            if data.hotel:
                self._hold_hotel(booking, data.hotel)

            booking.total_amount = sum((item.amount for item in booking.items), Decimal("0"))
            booking.payment_ref = self.payments.charge(
                token=data.payment_token, amount=booking.total_amount, currency=booking.currency, reference=booking.reference
            )
            self.session.commit()

            for item in booking.items:
                self._client_for(item).confirm(item.hold_id)
                item.status = ItemStatus.CONFIRMED
            booking.status = BookingStatus.CONFIRMED
            self.session.commit()
        except Exception as exc:
            self._fail(booking, exc)
            reason = exc.code if isinstance(exc, DomainError) else "unexpected"
            _bookings.add(1, {"status": "failed", "items": _requested(data), "owner_type": owner_type, "reason": reason})
            if isinstance(exc, DomainError):
                exc.details = {**(exc.details or {}), "booking_reference": booking.reference}
            raise

        logger.info("Booking confirmed", extra={"fields": {"reference": booking.reference, "total": str(booking.total_amount)}})
        _bookings.add(1, {"status": "confirmed", "items": _requested(data), "owner_type": owner_type})
        _booked_value.add(float(booking.total_amount), {"currency": booking.currency, "owner_type": owner_type})
        return booking

    def cancel(self, identity: Identity, reference: str) -> Booking:
        booking = self.get(identity, reference)
        if booking.status == BookingStatus.CANCELLED:
            return booking
        if booking.status != BookingStatus.CONFIRMED:
            raise ConflictError(f"A {booking.status.lower()} booking can't be cancelled", code="not_cancellable")

        for item in booking.items:
            if item.status != ItemStatus.RELEASED:
                self._client_for(item).release(item.hold_id)  # on failure, progress so far is kept; retry is safe
                item.status = ItemStatus.RELEASED
                self.session.commit()
        if booking.payment_ref:
            self.payments.refund(booking.payment_ref)
        booking.status = BookingStatus.CANCELLED
        self.session.commit()
        logger.info("Booking cancelled", extra={"fields": {"reference": booking.reference}})
        _bookings.add(1, {"status": "cancelled", "items": _booked(booking), "owner_type": booking.owner_type})
        return booking

    # --- Queries --------------------------------------------------------------------------

    def get(self, identity: Identity, reference: str) -> Booking:
        owner_type, owner_id = identity.owner
        booking = self.bookings.get_owned(reference, owner_type, owner_id)
        if booking is None:  # also for other owners' bookings: don't reveal that they exist
            raise NotFoundError(f"Booking {reference.upper()} not found")
        return booking

    def list(self, identity: Identity, status: BookingStatus | None, limit: int, offset: int) -> tuple[list[Booking], int]:
        owner_type, owner_id = identity.owner
        return self.bookings.list_owned(owner_type, owner_id, status, limit, offset)

    def to_out(self, booking: Booking) -> BookingOut:
        return BookingOut(
            reference=booking.reference,
            status=booking.status,
            contact_email=booking.contact_email,
            total_amount=booking.total_amount,
            currency=booking.currency,
            failure_reason=booking.failure_reason,
            created_at=booking.created_at,
            updated_at=booking.updated_at,
            items=[BookingItemOut.model_validate(item) for item in booking.items],
            passengers=[
                PassengerOut(
                    first_name=p.first_name,
                    last_name=p.last_name,
                    date_of_birth=p.date_of_birth,
                    nationality=p.nationality,
                    passport_number=self.cipher.mask(p.passport_last4),
                )
                for p in booking.passengers
            ],
        )

    # --- Steps ----------------------------------------------------------------------------

    def _hold_flight(self, booking: Booking, selection: FlightSelection, seats: int) -> None:
        hold = self.flights.hold(
            flight_id=selection.flight_id, fare_class=selection.fare_class, seats=seats, reference=booking.reference
        )
        flight = hold.flight
        booking.items.append(
            BookingItem(
                kind=ItemKind.FLIGHT,
                hold_id=hold.id,
                resource_id=str(selection.flight_id),
                title=f"{flight.flight_number} {flight.origin_iata} → {flight.destination_iata}",
                details={
                    "flight_id": selection.flight_id,
                    "fare_class": hold.fare_class,
                    "seats": hold.seats,
                    **flight.model_dump(mode="json"),
                },
                amount=hold.total_price,
                currency=hold.currency,
                status=ItemStatus.HELD,
            )
        )
        self.session.commit()  # record the hold right away so it can always be released

    def _hold_hotel(self, booking: Booking, selection: HotelSelection) -> None:
        hold = self.hotels.hold(
            room_type_id=selection.room_type_id,
            checkin=selection.checkin,
            checkout=selection.checkout,
            rooms=selection.rooms,
            reference=booking.reference,
        )
        booking.items.append(
            BookingItem(
                kind=ItemKind.HOTEL,
                hold_id=hold.id,
                resource_id=str(hold.hotel.hotel_id),
                title=f"{hold.hotel.hotel_name}, {hold.nights} night(s)",
                details={
                    "room_type_id": selection.room_type_id,
                    "checkin": hold.checkin.isoformat(),
                    "checkout": hold.checkout.isoformat(),
                    "nights": hold.nights,
                    "rooms": hold.rooms,
                    **hold.hotel.model_dump(mode="json"),
                },
                amount=hold.total_price,
                currency=hold.currency,
                status=ItemStatus.HELD,
            )
        )
        self.session.commit()

    def _fail(self, booking: Booking, error: Exception) -> None:
        """Compensate: give back everything we took, then record why the booking failed."""
        self.session.rollback()  # discard any half-applied change; committed state is reloaded
        for item in booking.items:
            if item.status == ItemStatus.RELEASED:
                continue
            try:
                self._client_for(item).release(item.hold_id)
                item.status = ItemStatus.RELEASED
            except Exception:  # noqa: BLE001 - keep compensating the other items
                logger.exception("Could not release hold", extra={"fields": {"reference": booking.reference, "hold_id": str(item.hold_id)}})
        if booking.payment_ref:
            self.payments.refund(booking.payment_ref)

        booking.status = BookingStatus.FAILED
        booking.failure_reason = (error.message if isinstance(error, DomainError) else "Unexpected error")[:255]
        self.session.commit()
        logger.warning("Booking failed", extra={"fields": {"reference": booking.reference, "reason": booking.failure_reason}})

    def _client_for(self, item: BookingItem) -> FlightsClient | HotelsClient:
        return self.flights if item.kind == ItemKind.FLIGHT else self.hotels

    def _new_reference(self) -> str:
        for _ in range(10):
            reference = "".join(secrets.choice(_REFERENCE_ALPHABET) for _ in range(6))
            if not self.bookings.reference_exists(reference):
                return reference
        raise RuntimeError("Could not generate a unique booking reference")

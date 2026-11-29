"""Booking saga tests: happy path, compensation on every failure, cancellation.

Runs against in-memory SQLite with fake flights/hotels services, so it needs
no running infrastructure:  pytest apps/backend/bookings/tests
"""

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from tripnest_common.errors import ConflictError, NotFoundError, PaymentDeclinedError, UpstreamError
from tripnest_common.identity import Identity

from app.clients import FlightHold, FlightInfo, HotelInfo, RoomHold
from app.clients.payments import PaymentGateway
from app.core.security import PassportCipher
from app.models import Base, BookingStatus, ItemStatus
from app.schemas import BookingCreate
from app.services import BookingService

ALICE = Identity(user_id="alice", email="alice@example.com")
BOB = Identity(user_id="bob", email="bob@example.com")


class FakeInventory:
    """Records hold lifecycle calls; can be told to fail a step."""

    def __init__(self, fail_on: str | None = None) -> None:
        self.fail_on = fail_on
        self.holds: dict[uuid.UUID, str] = {}

    def _maybe_fail(self, step: str) -> None:
        if self.fail_on == step:
            if step == "hold":
                raise ConflictError("Sold out", code="sold_out")
            raise UpstreamError("service unavailable")

    def confirm(self, hold_id: uuid.UUID) -> None:
        self._maybe_fail("confirm")
        self.holds[hold_id] = "CONFIRMED"

    def release(self, hold_id: uuid.UUID) -> None:
        self.holds[hold_id] = "RELEASED"

    @property
    def active(self) -> int:
        return sum(1 for s in self.holds.values() if s != "RELEASED")


class FakeFlights(FakeInventory):
    def hold(self, *, flight_id: int, fare_class: str, seats: int, reference: str) -> FlightHold:
        self._maybe_fail("hold")
        hold_id = uuid.uuid4()
        self.holds[hold_id] = "HELD"
        departure = datetime.now(UTC) + timedelta(days=7)
        return FlightHold(
            id=hold_id,
            fare_class=fare_class,
            seats=seats,
            total_price=Decimal("500.00") * seats,
            currency="USD",
            flight=FlightInfo(
                flight_number="EK001",
                airline_name="Emirates",
                origin_iata="DXB",
                destination_iata="LHR",
                departure_at=departure,
                arrival_at=departure + timedelta(hours=7),
            ),
        )


class FakeHotels(FakeInventory):
    def hold(self, *, room_type_id: int, checkin: date, checkout: date, rooms: int, reference: str) -> RoomHold:
        self._maybe_fail("hold")
        hold_id = uuid.uuid4()
        self.holds[hold_id] = "HELD"
        nights = (checkout - checkin).days
        return RoomHold(
            id=hold_id,
            checkin=checkin,
            checkout=checkout,
            nights=nights,
            rooms=rooms,
            total_price=Decimal("200.00") * nights * rooms,
            currency="USD",
            hotel=HotelInfo(hotel_id=1, hotel_name="Harbor View London", city="London", room_name="Deluxe King"),
        )


@pytest.fixture
def session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as s:
        yield s


def make_service(session, flights=None, hotels=None) -> BookingService:
    return BookingService(
        session=session,
        flights=flights or FakeFlights(),
        hotels=hotels or FakeHotels(),
        payments=PaymentGateway(),
        cipher=PassportCipher(Fernet.generate_key().decode()),
    )


def trip_request(payment_token: str = "tok_visa", passengers: int = 2) -> BookingCreate:
    checkin = date.today() + timedelta(days=7)
    return BookingCreate.model_validate(
        {
            "flight": {"flight_id": 1, "fare_class": "ECONOMY"},
            "hotel": {"room_type_id": 10, "checkin": checkin, "checkout": checkin + timedelta(days=3)},
            "passengers": [
                {"first_name": "Alice", "last_name": "Rahman", "date_of_birth": "1990-04-12", "nationality": "BD", "passport_number": f"A0123456{i}"}
                for i in range(passengers)
            ],
            "payment_token": payment_token,
        }
    )


def test_books_flight_and_hotel_in_one_payment(session):
    flights, hotels = FakeFlights(), FakeHotels()
    service = make_service(session, flights, hotels)

    booking = service.create(ALICE, trip_request())

    assert booking.status == BookingStatus.CONFIRMED
    assert booking.total_amount == Decimal("1600.00")  # 2 seats x 500 + 3 nights x 200
    assert [i.status for i in booking.items] == [ItemStatus.CONFIRMED, ItemStatus.CONFIRMED]
    assert set(flights.holds.values()) == {"CONFIRMED"} and set(hotels.holds.values()) == {"CONFIRMED"}
    assert booking.contact_email == "alice@example.com"


def test_passport_is_encrypted_and_masked(session):
    service = make_service(session)
    booking = service.create(ALICE, trip_request(passengers=1))

    stored = booking.passengers[0].passport_encrypted
    assert "A01234560" not in stored
    assert service.cipher.decrypt(stored) == "A01234560"
    assert service.to_out(booking).passengers[0].passport_number == "•••••4560"


def test_sold_out_hotel_releases_the_flight_hold(session):
    flights, hotels = FakeFlights(), FakeHotels(fail_on="hold")
    service = make_service(session, flights, hotels)

    with pytest.raises(ConflictError) as error:
        service.create(ALICE, trip_request())

    assert flights.active == 0 and len(flights.holds) == 1
    booking = service.get(ALICE, error.value.details["booking_reference"])
    assert booking.status == BookingStatus.FAILED
    assert booking.failure_reason == "Sold out"


def test_declined_payment_releases_everything(session):
    flights, hotels = FakeFlights(), FakeHotels()
    service = make_service(session, flights, hotels)

    with pytest.raises(PaymentDeclinedError):
        service.create(ALICE, trip_request(payment_token="tok_declined"))

    assert flights.active == 0 and hotels.active == 0


def test_failed_confirmation_releases_already_confirmed_items(session):
    flights, hotels = FakeFlights(), FakeHotels(fail_on="confirm")
    service = make_service(session, flights, hotels)

    with pytest.raises(UpstreamError):
        service.create(ALICE, trip_request())

    assert flights.active == 0 and hotels.active == 0


def test_cancel_releases_inventory_and_is_idempotent(session):
    flights, hotels = FakeFlights(), FakeHotels()
    service = make_service(session, flights, hotels)
    booking = service.create(ALICE, trip_request())

    cancelled = service.cancel(ALICE, booking.reference)
    again = service.cancel(ALICE, booking.reference)

    assert cancelled.status == again.status == BookingStatus.CANCELLED
    assert flights.active == 0 and hotels.active == 0


def test_bookings_are_private_to_their_owner(session):
    service = make_service(session)
    booking = service.create(ALICE, trip_request())

    with pytest.raises(NotFoundError):
        service.get(BOB, booking.reference)
    assert service.list(BOB, None, 10, 0) == ([], 0)
    assert service.list(ALICE, None, 10, 0)[1] == 1

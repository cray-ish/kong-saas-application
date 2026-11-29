from typing import Annotated

from fastapi import APIRouter, Path, Query, status
from tripnest_common.identity import CurrentIdentity
from tripnest_common.pagination import Page

from app.api.deps import BookingServiceDep
from app.models import BookingStatus
from app.schemas import BookingCreate, BookingOut

router = APIRouter(prefix="/api/bookings", tags=["bookings"])

Reference = Annotated[str, Path(min_length=6, max_length=6, pattern="^[A-Za-z0-9]{6}$", examples=["K7QX2M"])]


@router.post("", response_model=BookingOut, status_code=status.HTTP_201_CREATED, summary="Book a trip")
def create_booking(service: BookingServiceDep, identity: CurrentIdentity, body: BookingCreate) -> BookingOut:
    """Books a flight, a hotel stay, or both, in one payment.

    Seats and rooms are reserved, the card is charged, and the booking is
    confirmed. If any step fails, nothing stays reserved and nothing is charged.
    """
    return service.to_out(service.create(identity, body))


@router.get("", response_model=Page[BookingOut], summary="List my bookings")
def list_bookings(
    service: BookingServiceDep,
    identity: CurrentIdentity,
    status_filter: Annotated[BookingStatus | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[BookingOut]:
    bookings, total = service.list(identity, status_filter, limit, offset)
    return Page[BookingOut](items=[service.to_out(b) for b in bookings], total=total, limit=limit, offset=offset)


@router.get("/{reference}", response_model=BookingOut, summary="Get a booking")
def get_booking(service: BookingServiceDep, identity: CurrentIdentity, reference: Reference) -> BookingOut:
    return service.to_out(service.get(identity, reference))


@router.post("/{reference}/cancel", response_model=BookingOut, summary="Cancel a booking")
def cancel_booking(service: BookingServiceDep, identity: CurrentIdentity, reference: Reference) -> BookingOut:
    """Releases the seats and rooms and refunds the payment."""
    return service.to_out(service.cancel(identity, reference))

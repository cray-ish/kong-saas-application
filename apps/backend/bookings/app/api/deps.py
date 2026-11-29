from typing import Annotated

from fastapi import Depends, Request

from app.db import SessionDep
from app.services import BookingService


def get_booking_service(request: Request, session: SessionDep) -> BookingService:
    state = request.app.state  # long-lived clients are created once, in the app lifespan
    return BookingService(
        session=session,
        flights=state.flights_client,
        hotels=state.hotels_client,
        payments=state.payment_gateway,
        cipher=state.passport_cipher,
    )


BookingServiceDep = Annotated[BookingService, Depends(get_booking_service)]

from typing import Annotated

from fastapi import Depends

from app.core.config import get_settings
from app.db import SessionDep
from app.services import FlightSearchService, SeatHoldService


def get_search_service(session: SessionDep) -> FlightSearchService:
    return FlightSearchService(session, get_settings())


def get_hold_service(session: SessionDep) -> SeatHoldService:
    return SeatHoldService(session)


SearchServiceDep = Annotated[FlightSearchService, Depends(get_search_service)]
HoldServiceDep = Annotated[SeatHoldService, Depends(get_hold_service)]

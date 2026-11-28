from typing import Annotated

from fastapi import Depends

from app.core.config import get_settings
from app.db import SessionDep
from app.services import HotelSearchService, RoomHoldService


def get_search_service(session: SessionDep) -> HotelSearchService:
    return HotelSearchService(session, get_settings())


def get_hold_service(session: SessionDep) -> RoomHoldService:
    return RoomHoldService(session)


SearchServiceDep = Annotated[HotelSearchService, Depends(get_search_service)]
HoldServiceDep = Annotated[RoomHoldService, Depends(get_hold_service)]

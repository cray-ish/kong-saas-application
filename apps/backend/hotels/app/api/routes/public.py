from datetime import date
from typing import Annotated

from fastapi import APIRouter, Path, Query
from tripnest_common.errors import BadRequestError
from tripnest_common.pagination import Page

from app.api.deps import SearchServiceDep
from app.schemas import CityOut, HotelOffer, HotelOut, HotelSort, StayQuery

router = APIRouter(prefix="/api/hotels", tags=["hotels"])


@router.get("", response_model=Page[HotelOffer], summary="Search hotels")
def search_hotels(
    service: SearchServiceDep,
    city: Annotated[str, Query(min_length=2, max_length=64, examples=["Tokyo"])],
    checkin: date,
    checkout: date,
    guests: Annotated[int, Query(ge=1, le=20)] = 2,
    rooms: Annotated[int, Query(ge=1, le=5)] = 1,
    min_stars: Annotated[int | None, Query(ge=1, le=5)] = None,
    sort: HotelSort = HotelSort.PRICE,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[HotelOffer]:
    """Hotels in a city with rooms free for every night of the stay."""
    offers, total = service.search(
        city=city,
        stay=StayQuery(checkin=checkin, checkout=checkout, guests=guests, rooms=rooms),
        min_stars=min_stars,
        sort=sort,
        limit=limit,
        offset=offset,
    )
    return Page[HotelOffer](items=offers, total=total, limit=limit, offset=offset)


@router.get("/cities", response_model=list[CityOut], summary="Cities with hotels")
def list_cities(service: SearchServiceDep) -> list[CityOut]:
    return service.cities()


@router.get("/{hotel_id}", response_model=HotelOffer | HotelOut, summary="Get a hotel")
def get_hotel(
    service: SearchServiceDep,
    hotel_id: Annotated[int, Path(ge=1)],
    checkin: Annotated[date | None, Query(description="With checkout: include room prices for this stay")] = None,
    checkout: date | None = None,
    guests: Annotated[int, Query(ge=1, le=20)] = 2,
    rooms: Annotated[int, Query(ge=1, le=5)] = 1,
) -> HotelOffer | HotelOut:
    if (checkin is None) != (checkout is None):
        raise BadRequestError("Provide both checkin and checkout, or neither")
    stay = StayQuery(checkin=checkin, checkout=checkout, guests=guests, rooms=rooms) if checkin and checkout else None
    return service.get(hotel_id, stay)

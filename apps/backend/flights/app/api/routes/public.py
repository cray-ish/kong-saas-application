from datetime import date
from typing import Annotated

from fastapi import APIRouter, Path, Query
from tripnest_common.pagination import Page

from app.api.deps import SearchServiceDep
from app.models import FareClass
from app.schemas import AirportOut, FlightOut, FlightSort

router = APIRouter(prefix="/api")


@router.get("/flights", response_model=Page[FlightOut], tags=["flights"], summary="Search flights")
def search_flights(
    service: SearchServiceDep,
    origin: Annotated[str, Query(min_length=3, max_length=3, pattern="^[A-Za-z]{3}$", description="Origin IATA code", examples=["DXB"])],
    destination: Annotated[str, Query(min_length=3, max_length=3, pattern="^[A-Za-z]{3}$", description="Destination IATA code", examples=["LHR"])],
    departure_date: Annotated[date, Query(alias="date", description="Departure date in the origin's local time")],
    passengers: Annotated[int, Query(ge=1, le=9)] = 1,
    fare_class: Annotated[FareClass | None, Query(description="Only flights with seats in this fare class")] = None,
    sort: FlightSort = FlightSort.PRICE,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[FlightOut]:
    """One-way flights on a route and date that have seats for every passenger."""
    flights, total = service.search(
        origin=origin.upper(),
        destination=destination.upper(),
        departure_date=departure_date,
        passengers=passengers,
        fare_class=fare_class,
        sort=sort,
        limit=limit,
        offset=offset,
    )
    return Page[FlightOut](
        items=[FlightOut.model_validate(f) for f in flights], total=total, limit=limit, offset=offset
    )


@router.get("/flights/{flight_id}", response_model=FlightOut, tags=["flights"], summary="Get a flight")
def get_flight(service: SearchServiceDep, flight_id: Annotated[int, Path(ge=1)]) -> FlightOut:
    return FlightOut.model_validate(service.get(flight_id))


@router.get("/airports", response_model=list[AirportOut], tags=["airports"], summary="Find airports")
def search_airports(
    service: SearchServiceDep,
    q: Annotated[str, Query(min_length=1, max_length=64, description="IATA code, city or airport name", examples=["dub"])],
    limit: Annotated[int, Query(ge=1, le=20)] = 10,
) -> list[AirportOut]:
    return [AirportOut.model_validate(a) for a in service.search_airports(q, limit)]

"""Clients for the services bookings-svc depends on.

The booking flow only depends on the small protocols below, so tests can swap
in fakes and the HTTP details stay in one place.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Protocol

import httpx
from pydantic import BaseModel, ConfigDict
from tripnest_common.errors import BadRequestError, ConflictError, DomainError, NotFoundError, UpstreamError
from tripnest_common.logging import request_id_ctx

# --- What bookings-svc needs to know about holds ----------------------------------------


class _Upstream(BaseModel):
    model_config = ConfigDict(extra="ignore")


class FlightInfo(_Upstream):
    flight_number: str
    airline_name: str
    origin_iata: str
    destination_iata: str
    departure_at: datetime
    arrival_at: datetime


class FlightHold(_Upstream):
    id: uuid.UUID
    fare_class: str
    seats: int
    total_price: Decimal
    currency: str
    flight: FlightInfo


class HotelInfo(_Upstream):
    hotel_id: int
    hotel_name: str
    city: str
    room_name: str


class RoomHold(_Upstream):
    id: uuid.UUID
    checkin: date
    checkout: date
    nights: int
    rooms: int
    total_price: Decimal
    currency: str
    hotel: HotelInfo


class FlightsClient(Protocol):
    def hold(self, *, flight_id: int, fare_class: str, seats: int, reference: str) -> FlightHold: ...
    def confirm(self, hold_id: uuid.UUID) -> None: ...
    def release(self, hold_id: uuid.UUID) -> None: ...


class HotelsClient(Protocol):
    def hold(self, *, room_type_id: int, checkin: date, checkout: date, rooms: int, reference: str) -> RoomHold: ...
    def confirm(self, hold_id: uuid.UUID) -> None: ...
    def release(self, hold_id: uuid.UUID) -> None: ...


# --- HTTP implementations ---------------------------------------------------------------


class _ServiceClient:
    def __init__(self, name: str, base_url: str, timeout: float) -> None:
        self.name = name
        self._http = httpx.Client(base_url=base_url, timeout=httpx.Timeout(timeout, connect=2.0))

    def close(self) -> None:
        self._http.close()

    def _post(self, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        headers = {"X-Request-ID": rid} if (rid := request_id_ctx.get()) else {}
        try:
            response = self._http.post(path, json=body, headers=headers)
        except httpx.HTTPError as exc:
            raise UpstreamError(f"{self.name} is unavailable", code="upstream_unavailable") from exc
        if response.is_success:
            return response.json()
        raise self._to_domain_error(response)

    def _to_domain_error(self, response: httpx.Response) -> DomainError:
        try:
            error = response.json()["error"]
            code, message = error["code"], error["message"]
        except (ValueError, KeyError, TypeError):
            code, message = "upstream_error", response.text[:200]
        if response.status_code == 404:
            return NotFoundError(message, code=code)
        if response.status_code == 409:
            return ConflictError(message, code=code)
        if response.status_code in (400, 422):
            return BadRequestError(message, code=code)
        return UpstreamError(f"{self.name} failed: {message}")


class HttpFlightsClient(_ServiceClient):
    def __init__(self, base_url: str, timeout: float) -> None:
        super().__init__("flights-svc", base_url, timeout)

    def hold(self, *, flight_id: int, fare_class: str, seats: int, reference: str) -> FlightHold:
        body = {"flight_id": flight_id, "fare_class": fare_class, "seats": seats, "reference": reference}
        return FlightHold.model_validate(self._post("/internal/holds", body))

    def confirm(self, hold_id: uuid.UUID) -> None:
        self._post(f"/internal/holds/{hold_id}/confirm")

    def release(self, hold_id: uuid.UUID) -> None:
        self._post(f"/internal/holds/{hold_id}/release")


class HttpHotelsClient(_ServiceClient):
    def __init__(self, base_url: str, timeout: float) -> None:
        super().__init__("hotels-svc", base_url, timeout)

    def hold(self, *, room_type_id: int, checkin: date, checkout: date, rooms: int, reference: str) -> RoomHold:
        body = {
            "room_type_id": room_type_id,
            "checkin": checkin.isoformat(),
            "checkout": checkout.isoformat(),
            "rooms": rooms,
            "reference": reference,
        }
        return RoomHold.model_validate(self._post("/internal/holds", body))

    def confirm(self, hold_id: uuid.UUID) -> None:
        self._post(f"/internal/holds/{hold_id}/confirm")

    def release(self, hold_id: uuid.UUID) -> None:
        self._post(f"/internal/holds/{hold_id}/release")

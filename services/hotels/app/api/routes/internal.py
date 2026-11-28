"""Service-to-service endpoints used by bookings-svc.

Hidden from the public OpenAPI spec and never routed by the gateway; only
reachable on the internal network.
"""

import uuid

from fastapi import APIRouter, status

from app.api.deps import HoldServiceDep
from app.schemas import HoldCreate, HoldOut

router = APIRouter(prefix="/internal/holds", include_in_schema=False)


@router.post("", response_model=HoldOut, status_code=status.HTTP_201_CREATED)
def create_hold(service: HoldServiceDep, body: HoldCreate) -> HoldOut:
    return service.create(body)


@router.get("/{hold_id}", response_model=HoldOut)
def get_hold(service: HoldServiceDep, hold_id: uuid.UUID) -> HoldOut:
    return service.get(hold_id)


@router.post("/{hold_id}/confirm", response_model=HoldOut)
def confirm_hold(service: HoldServiceDep, hold_id: uuid.UUID) -> HoldOut:
    return service.confirm(hold_id)


@router.post("/{hold_id}/release", response_model=HoldOut)
def release_hold(service: HoldServiceDep, hold_id: uuid.UUID) -> HoldOut:
    return service.release(hold_id)

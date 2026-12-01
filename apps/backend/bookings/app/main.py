from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from tripnest_common.app_factory import create_service_app

from app.api.routes import bookings
from app.clients import HttpFlightsClient, HttpHotelsClient
from app.clients.payments import PaymentGateway
from app.core.config import get_settings
from app.core.security import PassportCipher
from app.db import database

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    app.state.flights_client = HttpFlightsClient(settings.flights_service_url, settings.upstream_timeout_seconds)
    app.state.hotels_client = HttpHotelsClient(settings.hotels_service_url, settings.upstream_timeout_seconds)
    app.state.payment_gateway = PaymentGateway()
    app.state.passport_cipher = PassportCipher(settings.passport_encryption_key.get_secret_value())
    yield
    app.state.flights_client.close()
    app.state.hotels_client.close()


app = create_service_app(
    settings=settings,
    title="TripNest Bookings API",
    description=(
        "Book flights and hotel stays, list your trips and cancel them. "
        "Every booking is owned by the authenticated caller (traveler or partner)."
    ),
    routers=[bookings.router],
    health_checks={"database": database.ping},
    database=database,
    openapi_tags=[{"name": "bookings", "description": "Create, view and cancel bookings"}],
    lifespan=lifespan,
)

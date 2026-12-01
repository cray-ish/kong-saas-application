"""Builds a FastAPI app with the plumbing every TripNest service shares."""

import logging
from collections.abc import Callable, Sequence
from contextlib import AbstractAsyncContextManager

from fastapi import APIRouter, FastAPI
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute

from tripnest_common.config import ServiceSettings
from tripnest_common.database import Database
from tripnest_common.errors import ErrorResponse, register_exception_handlers
from tripnest_common.logging import configure_logging
from tripnest_common.middleware import RequestContextMiddleware
from tripnest_common.telemetry import configure_telemetry

logger = logging.getLogger("tripnest.health")

HealthCheck = Callable[[], None]


def _operation_id(route: APIRoute) -> str:
    """Use the handler's name (e.g. ``search_flights``) as the OpenAPI operationId.

    FastAPI's default (``search_flights_api_flights_get``) leaks the path and method. Clean ids give readable names
    to everything generated from the spec: Swagger, the gateway routes and the MCP tools.
    """
    return route.name

# Documented on every operation so the published OpenAPI spec shows the error shape.
COMMON_RESPONSES: dict[int | str, dict[str, object]] = {
    "4XX": {"model": ErrorResponse, "description": "Client error"},
    "5XX": {"model": ErrorResponse, "description": "Server error"},
}


def _health_router(settings: ServiceSettings, checks: dict[str, HealthCheck]) -> APIRouter:
    router = APIRouter(include_in_schema=False)

    @router.get("/health")
    def health() -> JSONResponse:
        results: dict[str, str] = {}
        healthy = True
        for name, check in checks.items():
            try:
                check()
                results[name] = "ok"
            except Exception as exc:  # noqa: BLE001 - report any failure as unhealthy
                logger.warning("Health check failed", extra={"fields": {"check": name, "error": str(exc)}})
                results[name] = "failing"
                healthy = False
        body = {
            "status": "ok" if healthy else "degraded",
            "service": settings.service_name,
            "version": settings.service_version,
            "checks": results,
        }
        return JSONResponse(status_code=200 if healthy else 503, content=body)

    return router


def create_service_app(
    *,
    settings: ServiceSettings,
    title: str,
    description: str,
    routers: Sequence[APIRouter],
    health_checks: dict[str, HealthCheck],
    openapi_tags: list[dict[str, str]] | None = None,
    lifespan: Callable[[FastAPI], AbstractAsyncContextManager[None]] | None = None,
    database: Database | None = None,
) -> FastAPI:
    """``database``: the service's database, so its SQL statements show up as spans in the request's trace."""
    configure_logging(settings.service_name, settings.log_level)

    app = FastAPI(
        title=title,
        description=description,
        version=settings.service_version,
        openapi_tags=openapi_tags,
        lifespan=lifespan,
        generate_unique_id_function=_operation_id,
    )
    app.add_middleware(RequestContextMiddleware, service_version=settings.service_version)
    register_exception_handlers(app)

    app.include_router(_health_router(settings, health_checks))
    for router in routers:
        app.include_router(router, responses=COMMON_RESPONSES)

    configure_telemetry(settings, app, engines=[database.engine] if database else [])
    return app

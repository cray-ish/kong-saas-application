"""ASGI middleware: request ID propagation and access logging."""

import logging
import time
import uuid

from opentelemetry import trace
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from tripnest_common.logging import request_id_ctx

REQUEST_ID_HEADER = "x-request-id"
SERVICE_VERSION_HEADER = "x-service-version"
_QUIET_PATHS = {"/health"}

logger = logging.getLogger("tripnest.access")


class RequestContextMiddleware:
    """Reuses the caller's X-Request-ID (bookings-svc forwards its own), else the trace ID, else a new one.

    With tracing on, a request that came through Kong gets Kong's trace ID, so X-Request-ID on the response matches
    Kong's X-Trace-Id and the trace in Jaeger.

    The ID is stored in a context variable so logs and outgoing service-to-service
    calls carry it, and it is echoed back on the response. Every response also says
    which version of the service answered (X-Service-Version), so a canary split is
    visible from the outside.
    """

    def __init__(self, app: ASGIApp, service_version: str = "") -> None:
        self.app = app
        self.version_header = [(SERVICE_VERSION_HEADER.encode(), service_version.encode())] if service_version else []

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers", []))
        request_id = headers.get(REQUEST_ID_HEADER.encode(), b"").decode() or _trace_id() or uuid.uuid4().hex
        token = request_id_ctx.set(request_id)
        started = time.perf_counter()
        status_code = 500

        async def send_with_request_id(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                message["headers"] = [
                    *message.get("headers", []),
                    *self.version_header,
                    (REQUEST_ID_HEADER.encode(), request_id.encode()),
                ]
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            if scope["path"] not in _QUIET_PATHS:
                logger.info(
                    "request",
                    extra={
                        "fields": {
                            "method": scope["method"],
                            "path": scope["path"],
                            "status": status_code,
                            "duration_ms": round((time.perf_counter() - started) * 1000, 1),
                        }
                    },
                )
            request_id_ctx.reset(token)


def _trace_id() -> str | None:
    span = trace.get_current_span().get_span_context()
    return trace.format_trace_id(span.trace_id) if span.is_valid else None

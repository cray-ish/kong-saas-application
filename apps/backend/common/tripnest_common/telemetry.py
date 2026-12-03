"""OpenTelemetry for every service: traces, logs and metrics over OTLP, tied together by the trace ID.

Traces: a server span per request (continuing the trace Kong started, from its W3C ``traceparent`` header), a span
per SQL statement and per call to another service, so one booking shows up in Jaeger as Kong → bookings-svc →
flights-svc / hotels-svc → Postgres.

Logs: every record also goes out over OTLP with the trace and span IDs of the request that wrote it, so Grafana can
open a trace's logs in Loki and a log line's trace in Jaeger. The JSON lines on stdout stay as they are.

Metrics (to Prometheus through the collector, every 5 s): request duration per route (``http.server.request.duration``)
and per call to another service (``http.client.request.duration``), SQL statement duration per operation
(``db.client.operation.duration``), and what a service counts itself through ``metrics.get_meter(...)`` (bookings).

It is on only when ``OTEL_EXPORTER_OTLP_ENDPOINT`` is set (docker compose sets it); tests, the CLI and ``make specs``
run without it, and their meters do nothing. The exporters read that variable themselves and add ``/v1/traces``,
``/v1/logs`` and ``/v1/metrics``.
"""

import importlib.util
import logging
import os
import socket
import time
from collections.abc import Sequence

from fastapi import FastAPI
from opentelemetry import metrics, trace
from opentelemetry._logs import set_logger_provider
from opentelemetry.context import Context
from opentelemetry.exporter.otlp.proto.http._log_exporter import OTLPLogExporter
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.logging.handler import LoggingHandler
from opentelemetry.sdk._logs import LoggerProvider
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.trace.sampling import Decision, ParentBased, Sampler, SamplingResult
from opentelemetry.trace import Link, SpanKind, StatusCode
from opentelemetry.util.types import Attributes, AnyValue
from sqlalchemy import Engine, event

from tripnest_common.config import ServiceSettings
from tripnest_common.logging import request_id_ctx

# Docker polls /health every few seconds: tracing it would bury the demo's traces.
_EXCLUDED_URLS = "/health"

# Every 5 s, like Prometheus' scrape interval, so the dashboards move while you demo.
_METRICS_EXPORT_INTERVAL_MS = 5000
# SQL statements here take milliseconds; the SDK's default buckets are made for whole seconds and up.
_SQL_DURATION_BUCKETS = [0.0005, 0.001, 0.0025, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5]


class _RequestRootSampler(Sampler):
    """Starts traces only at incoming requests; everything else follows its parent.

    Without it, work outside a request (the health check's ``SELECT 1``, startup queries) would each become a
    one-span trace in Jaeger.
    """

    def should_sample(
        self,
        parent_context: Context | None,
        trace_id: int,
        name: str,
        kind: SpanKind | None = None,
        attributes: Attributes = None,
        links: Sequence[Link] | None = None,
        trace_state: trace.TraceState | None = None,
    ) -> SamplingResult:
        if kind == SpanKind.SERVER:
            return SamplingResult(Decision.RECORD_AND_SAMPLE, attributes, trace_state)
        return SamplingResult(Decision.DROP, None, trace_state)

    def get_description(self) -> str:
        return "RequestRootSampler"


class _OtlpLogHandler(LoggingHandler):
    """Exports log records with the same fields as the JSON lines.

    ``extra={"fields": {...}}`` becomes top-level attributes (so Loki can filter on ``reference`` or ``status``),
    and the request ID is added. Overrides the handler's attribute hook, which is why the OpenTelemetry packages
    are pinned in pyproject.toml.
    """

    def _get_attributes(self, record: logging.LogRecord) -> tuple[dict[str, AnyValue], str | None]:
        attributes, event_name = super()._get_attributes(record)
        attributes.pop("color_message", None)  # uvicorn's ANSI-coloured copy of the message
        fields = attributes.pop("fields", None)
        if isinstance(fields, dict):
            for key, value in fields.items():
                attributes.setdefault(str(key), value if isinstance(value, str | bool | int | float) else str(value))
        if request_id := request_id_ctx.get():
            attributes["request_id"] = request_id
        return attributes, event_name


def _trace_sql(engine: Engine) -> None:
    """A client span per SQL statement, under the span of the request that ran it, and its duration as a metric.

    Done with SQLAlchemy's cursor events rather than opentelemetry-instrumentation-sqlalchemy, whose current release
    rejects SQLAlchemy 2.1 and also needs greenlet for its asyncio hook. The span carries the statement with its
    placeholders, never the bound values (passport numbers, emails). The metric is by operation (SELECT, INSERT, …),
    not by statement, so it stays a handful of series per service.
    """
    tracer = trace.get_tracer("tripnest.sql")
    duration = metrics.get_meter("tripnest.sql").create_histogram(
        "db.client.operation.duration",
        unit="s",
        description="Duration of SQL statements, by operation",
        explicit_bucket_boundaries_advisory=_SQL_DURATION_BUCKETS,
    )
    system, database = engine.dialect.name, engine.url.database or ""

    def _attributes(operation: str) -> dict[str, str]:
        return {"db.system.name": system, "db.namespace": database, "db.operation.name": operation}

    @event.listens_for(engine, "before_cursor_execute")
    def _start(conn, cursor, statement, parameters, context, executemany):  # noqa: ANN001, ARG001
        operation = statement.split(maxsplit=1)[0].upper() if statement.strip() else "SQL"
        context._tripnest_sql = (operation, time.perf_counter())
        context._tripnest_span = tracer.start_span(
            f"{operation} {database}".strip(),
            kind=SpanKind.CLIENT,
            attributes={**_attributes(operation), "db.query.text": statement},
        )

    @event.listens_for(engine, "after_cursor_execute")
    def _end(conn, cursor, statement, parameters, context, executemany):  # noqa: ANN001, ARG001
        if sql := getattr(context, "_tripnest_sql", None):
            duration.record(time.perf_counter() - sql[1], _attributes(sql[0]))
        if span := getattr(context, "_tripnest_span", None):
            span.end()

    @event.listens_for(engine, "handle_error")
    def _error(exc_context):  # noqa: ANN001
        error = type(exc_context.original_exception).__name__
        if sql := getattr(exc_context.execution_context, "_tripnest_sql", None):
            duration.record(time.perf_counter() - sql[1], {**_attributes(sql[0]), "error.type": error})
        if span := getattr(exc_context.execution_context, "_tripnest_span", None):
            span.record_exception(exc_context.original_exception)
            span.set_status(StatusCode.ERROR, error)
            span.end()


def telemetry_enabled(settings: ServiceSettings) -> bool:
    return bool(settings.otel_exporter_otlp_endpoint)


def configure_telemetry(settings: ServiceSettings, app: FastAPI, engines: Sequence[Engine] = ()) -> None:
    """Sends this service's traces, logs and metrics to the OTLP endpoint; traces and measures FastAPI, SQL and httpx."""
    if not telemetry_enabled(settings):
        return

    resource = Resource.create(
        {
            "service.name": settings.service_name,
            "service.version": settings.service_version,  # tells the flights canary (2.0.0) apart from v1
            "service.instance.id": socket.gethostname(),  # the container: which flights replica answered
            "deployment.environment": settings.environment,
        }
    )

    # The stable HTTP conventions (http.server.request.duration in seconds, http.response.status_code, …), the names
    # the collector's span metrics and Kong's spans use. The instrumentations read this once, when they start below.
    os.environ.setdefault("OTEL_SEMCONV_STABILITY_OPT_IN", "http")

    tracer_provider = TracerProvider(resource=resource, sampler=ParentBased(root=_RequestRootSampler()))
    tracer_provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(tracer_provider)

    logger_provider = LoggerProvider(resource=resource)
    logger_provider.add_log_record_processor(BatchLogRecordProcessor(OTLPLogExporter()))
    set_logger_provider(logger_provider)
    logging.getLogger().addHandler(_OtlpLogHandler(logger_provider=logger_provider))

    # Set before the instrumentors below, which create their instruments from it.
    reader = PeriodicExportingMetricReader(OTLPMetricExporter(), export_interval_millis=_METRICS_EXPORT_INTERVAL_MS)
    metrics.set_meter_provider(MeterProvider(resource=resource, metric_readers=[reader]))

    FastAPIInstrumentor.instrument_app(app, excluded_urls=_EXCLUDED_URLS, exclude_spans=["receive", "send"])
    for engine in engines:
        _trace_sql(engine)
    if importlib.util.find_spec("httpx"):  # only bookings-svc calls other services
        from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor

        HTTPXClientInstrumentor().instrument()

"""Shared building blocks for TripNest services.

Each service owns its business logic and data. This package only holds the
cross-cutting plumbing every service needs in exactly the same shape:
configuration, structured logging, request IDs, error format, identity
headers (injected by the gateway), health checks and DB session handling.
"""

# TripNest

A small but real travel-booking SaaS, built as the backdrop for a Kong API Gateway + AI Gateway demo.
See [PLAN.md](PLAN.md) for the demo storyline. This is **phase 1: the services and the web app**, with no gateway yet.

## Run it

Requires Docker with Compose v2.

```bash
make up        # build + start → http://localhost:8080
make smoke     # end-to-end check through the web origin
make reset     # wipe bookings, re-seed flights & hotels (before each rehearsal)
make down      # stop (make clean also deletes data)
```

First start takes ~1 minute: the flights database is seeded with ~190k flights.

| What | URL (localhost only) |
|---|---|
| TripNest web app | http://localhost:8080 |
| Flights API docs (replica 1 / 2) | http://localhost:8101/docs · http://localhost:8102/docs |
| Hotels API docs | http://localhost:8201/docs |
| Bookings API docs | http://localhost:8301/docs |
| Postgres | `localhost:5433` (user `postgres`) |

## Architecture

```
Browser ──► web (nginx :8080) ──► /api/flights, /api/airports ─► flights-svc ×2 ─► flights_db  ┐
                                ├► /api/hotels ─────────────────► hotels-svc ────► hotels_db   ├ one Postgres,
                                └► /api/bookings ───────────────► bookings-svc ──► bookings_db ┘ 3 databases
                                                                     │  holds/confirm/release
                                                                     └► flights-svc, hotels-svc (internal API)
```

- **flights-svc**: real airports and airlines (IATA), a generated 90-day schedule with great-circle durations,
  fare classes, live seat inventory. Each search simulates a 200 ms call to an external fare provider (`GDS_LATENCY_MS`).
- **hotels-svc**: 306 hotels in 51 cities, room types, nightly inventory and prices.
- **bookings-svc**: books a flight and/or hotel in one payment. A saga holds the seats/rooms, charges a test payment token,
  then confirms. Any failure releases every hold and refunds. Passport numbers are encrypted at rest and masked in responses.

### Identity (temporary)

The services never authenticate anyone: they trust `X-User-Id`, `X-User-Email`, `X-Client-Id` and `X-Groups`
headers from the edge. Right now the web app's dev sign-in ("Sign in as…") sends these itself. **In the next phase,
Keycloak + Kong take over:** Kong validates the token, strips any client-sent identity headers and injects them from the token.
No service code changes.

### Repo layout

```
apps/backend/    FastAPI services: common (shared package), flights, hotels, bookings
apps/frontend/   web (TripNest UI)
infra/           docker-compose.yml, db init scripts, smoke test, .env.example (copy to infra/.env)
infra/kong/      Kong gateway config as Terraform: routes generated from the OpenAPI specs, one file per demo act
Makefile         run everything from the repo root
```

### Code layout (each service)

```
app/
  api/routes/   HTTP layer: public.py (published API), internal.py (service-to-service, hidden from docs)
  api/deps.py   dependency wiring
  schemas/      Pydantic request/response contracts (→ OpenAPI)
  services/     business logic and transactions
  repositories/ data access (no commits)
  models/       SQLAlchemy models
  seed/         reference data + generators (flights, hotels)
  cli.py        migrate | init | reset
alembic/        migrations
```

Shared plumbing (JSON logs, request IDs, error format, identity, health checks) lives in `apps/backend/common`.
Every error has the same shape: `{"error": {"code", "message", "request_id", "details"}}`.

The web app (`apps/frontend/web/`, React + TypeScript + Vite + TanStack Query) is organised by feature (`features/flights`, `hotels`,
`checkout`, `bookings`); all HTTP goes through `lib/apiClient.ts` and all auth through `auth/AuthContext.tsx`.

## Payment test tokens

`tok_visa`, `tok_mastercard` succeed; `tok_declined`, `tok_insufficient_funds` fail.

## Development without Docker

```bash
make test                      # bookings saga unit tests (Docker-only Python)
cd apps/frontend/web && npm install && npm run dev   # http://localhost:5173, proxies /api to localhost:8101/8201/8301
```

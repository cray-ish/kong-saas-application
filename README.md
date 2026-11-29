# TripNest

A small but real travel-booking SaaS, built as the backdrop for a Kong API Gateway + AI Gateway demo.
See [PLAN.md](PLAN.md) for the demo storyline. The services, web app and runtime stack run on the laptop; Kong runs as a
data plane on the laptop, managed from **Konnect** (control plane, region `sg`) with Terraform ([infra/kong](infra/kong/README.md)).

## Run it

Requires Docker with Compose v2, and `infra/.env` with your `KONNECT_TOKEN` (see `infra/.env.example`).

```bash
make up              # services, web, Keycloak, Redis, PII service, Jaeger, Prometheus, Grafana (generates demo secrets)
make act N=1         # configure Kong in Konnect for act 1 (first run also creates the control plane)
make kong-up         # start the local Kong data plane → http://localhost:8000
make passwords       # demo logins (alice, mallory, partner developers, Keycloak + Grafana admin)
make act N=2         # move the story on; each act waits until Kong has the new configuration
make reset           # wipe bookings, re-seed flights & hotels (before each rehearsal)
make down            # stop (make clean also deletes data)
```

First start takes a few minutes: images download and the flights database is seeded with ~190k flights.

| What | URL (localhost only) |
|---|---|
| **TripNest through Kong** (the demo entrance) | http://localhost:8000 |
| TripNest web app directly (no gateway) | http://localhost:8080 |
| Konnect: configuration, data plane, analytics | cloud.konghq.com › Gateway Manager › `tripnest` |
| Grafana dashboard "TripNest × Kong" | http://localhost:3000 |
| Jaeger traces | http://localhost:16686 |
| Keycloak admin console (realm `tripnest`) | http://localhost:8180/auth/admin |
| Prometheus | http://localhost:9090 |
| Service API docs (direct, for development) | flights :8101/:8102 (v2 :8103) · hotels :8201 · bookings :8301 → `/docs` |
| Postgres | `localhost:5433` (user `postgres`) |

Demo secrets (passwords, client secrets) are generated per laptop into `infra/secrets/` (git-ignored); the repo holds
only the Keycloak realm template (`infra/keycloak/`).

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

### Identity

Travelers sign in with **Keycloak** (realm `tripnest`, served through Kong at `/auth`; authorization code + PKCE via
`keycloak-js`). Demo logins: `make passwords`.

The services never authenticate anyone: they trust `X-User-Id`, `X-User-Email`, `X-Client-Id` and `X-Groups` headers.
The web app sends its access token **and** those headers, copied from the token:

- **Acts 1–2:** nothing checks the token, so the services trust whatever headers arrive. That's the hole Mallory uses.
- **Act 3+:** Kong validates the token, strips identity headers sent by clients and sets them from the verified token.

So the app works unchanged in every act, and no service code changes when Kong takes over.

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

**Smart search** (flights page): travelers describe a trip in plain English; the app sends it to Kong's AI Gateway
(`/ai/chat`, act 4 onward), checks the answer (`features/smartsearch/intent.ts`, tested with `make web-test`) and
fills in the search. Without Kong it says the AI Gateway isn't on yet.

The web app (`apps/frontend/web/`, React + TypeScript + Vite + TanStack Query) is organised by feature (`features/flights`, `hotels`,
`checkout`, `bookings`); all HTTP goes through `lib/apiClient.ts` and all auth through `auth/AuthContext.tsx`.

## Payment test tokens

`tok_visa`, `tok_mastercard` succeed; `tok_declined`, `tok_insufficient_funds` fail.

## Development without Docker

```bash
make test                      # bookings saga unit tests (Docker-only Python)
cd apps/frontend/web && npm install && npm run dev   # http://localhost:5173, proxies /api to localhost:8101/8201/8301
```

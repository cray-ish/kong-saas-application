# TripNest

A small but real travel-booking SaaS, built as the backdrop for a Kong API Gateway + AI Gateway demo.
See [PLAN.md](PLAN.md) for the demo storyline. The services, web app and runtime stack run on the laptop, and so do two
Kong data planes, each managed from its own control plane in **Konnect** (region `sg`) with Terraform:

- **API gateway** (Kong Gateway, `:8000`): the web app, the REST APIs and Keycloak's pages
  ([infra/api-gateway/kong](infra/api-gateway/kong/README.md)).
- **AI Gateway** (Kong AI Gateway, `:8010`): everything AI. Nest's models, guardrails and token budgets, the agent's LLM
  endpoint and the MCP server ([infra/ai-gateway/kong](infra/ai-gateway/kong/README.md)). No LLM or MCP traffic goes
  through the API gateway; MCP tools call the REST APIs *through* it, so the API rules still apply.

## Run it

Requires Docker with Compose v2, and `infra/.env` with your `KONNECT_TOKEN` (see `infra/.env.example`).

```bash
make up              # data, apps, identity and observability stacks (or one at a time, below)
make act N=1         # configure both gateways in Konnect for act 1 (first run also creates the control planes)
make kong-up         # start the API gateway's data plane → http://localhost:8000
make ai-up           # start the AI Gateway's data plane → http://localhost:8010
make passwords       # demo logins (alice, mallory, partner developers, Keycloak + Grafana + pgAdmin + Langfuse admin)
make act N=2         # move the story on; each act waits until the gateways have the new configuration
make reset           # wipe bookings, re-seed flights & hotels (before each rehearsal)
make down            # stop every stack (make clean also deletes data)
```

**Demo traffic** ([demo/README.md](demo/README.md)): `make load` opens Locust (http://localhost:8089) with a persona
for each actor, from travelers to a price-scraping bot, Mallory, prompt attackers and agents. `make attack
SCENARIO=act2` runs one act's cast without the UI, and `make redteam` sends an AI attack suite (promptfoo) to Nest.
Run them before and after `make act N=…` to show each act's problem and its fix.

**What the gateways do** is one file, [`infra/tripnest.yaml`](infra/tripnest.yaml): Nest's models and their prices,
each plan's API and AI limits, who may call what, the AI guardrails, failover, the agents and billing. Edit it and run
`make act N=…` (`make kong-validate` checks it first). Secrets stay in `infra/.env`. Its `billing` section is the
Konnect Metering & Billing catalog (meters, features, plans with prices, customers): `make billing` creates it,
`make billing-status` shows it with the invoices, `make billing-destroy` tears it down ([infra/billing](infra/billing/README.md)).

The runtime is split into **stacks**, one compose project each, all on the shared `tripnest` Docker network so they
reach each other by service name. Start, stop and watch them one at a time:

| Stack | Compose file | Containers | Commands |
|---|---|---|---|
| data | `infra/data/compose.yml` | Postgres (`app-db`), Redis Stack (both gateways), pgAdmin, Redis Insight | `make up-data` · `make down-data` |
| apps | `infra/apps/compose.yml` | flights ×2 (+ v2), hotels, bookings, their init jobs, web | `make up-apps` (starts data first) · `make down-apps` |
| identity | `infra/identity/compose.yml` | Keycloak | `make up-identity` · `make down-identity` |
| observability | `infra/observability/compose.yml` | OTel Collector, Jaeger, Loki, Prometheus, Grafana | `make up-observability` · `make down-observability` |
| llm-observability | `infra/llm-observability/compose.yml` | Langfuse (web, worker) and its Postgres, ClickHouse, Redis, MinIO | `make up-llm-observability` · `make down-llm-observability` |
| api-gateway | `infra/api-gateway/compose.yml` | Kong Gateway data plane (`kong`) | `make kong-up` · `make kong-down` |
| ai-gateway | `infra/ai-gateway/compose.yml` | Kong AI Gateway data plane (`ai-gateway`), PII service | `make ai-up` · `make ai-down` |

`make ps` shows every stack; `make logs-<stack>` follows one (`make logs` follows all).

First start takes a few minutes: images download and the flights database is seeded with ~190k flights.

| What | URL (localhost only) |
|---|---|
| **TripNest through Kong** (the demo entrance) | http://localhost:8000 |
| Nest, the AI assistant (act 4+, sign in first; it calls the AI Gateway) | http://localhost:8000/assistant |
| AI Gateway: Nest's models, the agent's LLM endpoint, MCP | http://localhost:8010 (`/ai/models`, `/ai/chat/completions`, `/ai/v1`, `/mcp`) |
| TripNest web app directly (no gateway) | http://localhost:8080 |
| Konnect: API gateway configuration, data plane, analytics | cloud.konghq.com › Gateway Manager › `tripnest` |
| Konnect: AI Gateway models, policies, MCP server | cloud.konghq.com › AI Gateway › `tripnest-ai` |
| Grafana dashboards "TripNest × Kong", "TripNest services", "TripNest platform" | http://localhost:3000 |
| Jaeger traces (Monitor tab: rate, errors, latency per operation) | http://localhost:16686 |
| Langfuse: every Nest question through the AI Gateway, by traveler and conversation (act 4+) | http://localhost:3300 (login: `make passwords`) |
| Logs (Loki) | Grafana › Explore › Loki, e.g. `{service_name="bookings-svc"}` |
| Keycloak admin console (realm `tripnest`) | http://localhost:8180/auth/admin |
| Prometheus, and its alerts | http://localhost:9090 · http://localhost:9090/alerts |
| Service API docs (direct, for development) | flights :8101/:8102 (v2 :8103) · hotels :8201 · bookings :8301 → `/docs` |
| Postgres | `localhost:5433` (user `postgres`) |
| pgAdmin: browse the databases | http://localhost:5050 (login: `make passwords`) |
| Redis Insight: browse Redis | http://localhost:5540 |

Demo secrets (passwords, client secrets) are generated per laptop into `infra/secrets/` (git-ignored); the repo holds
only the Keycloak realm template (`infra/identity/keycloak/`).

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
`keycloak-js`). New travelers can sign up themselves and join the `travelers` group. Demo logins: `make passwords`.
Keycloak imports the realm template only once: on an existing volume, make later realm changes in the admin console too.

The services never authenticate anyone: they trust `X-User-Id`, `X-User-Email`, `X-Client-Id` and `X-Groups` headers.
The web app sends its access token **and** those headers, copied from the token:

- **Acts 1–2:** nothing checks the token, so the services trust whatever headers arrive. That's the hole Mallory uses.
- **Act 3+:** Kong validates the token, strips identity headers sent by clients and sets them from the verified token.

So the app works unchanged in every act, and no service code changes when Kong takes over.

### Repo layout

```
apps/backend/    FastAPI services: common (shared package), flights, hotels, bookings
apps/frontend/   web (TripNest UI)
infra/tripnest.yaml   the platform settings: models, plans and limits, access, guardrails, agents, billing
infra/billing/        Konnect Metering & Billing catalog, one curl script per object type (meters … subscriptions)
infra/                .env.example (copy to infra/.env), secrets/ (generated), scripts/ (smoke test, helpers)
infra/data/           stack: Postgres (postgres/init creates the service databases)
infra/apps/           stack: the services and the web front end
infra/identity/       stack: Keycloak (keycloak/ holds the realm template)
infra/observability/  stack: otel-collector/, jaeger, loki/, prometheus/, grafana/ (one folder per tool's config)
infra/llm-observability/  stack: Langfuse; model_prices.py gives it the model prices from tripnest.yaml
infra/api-gateway/        stack: Kong Gateway data plane (web app, REST APIs)
infra/api-gateway/kong/   its config as Terraform: routes generated from the OpenAPI specs, one file per demo act
infra/ai-gateway/         stack: Kong AI Gateway data plane, PII service
infra/ai-gateway/kong/    its config as Terraform: models, providers, policies, consumers, MCP server, per act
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

Shared plumbing (JSON logs, request IDs, error format, identity, health checks, telemetry) lives in `apps/backend/common`.
Every error has the same shape: `{"error": {"code", "message", "request_id", "details"}}`.

### Traces, logs and metrics

Kong and the services send traces, logs and metrics over OTLP to the **OpenTelemetry Collector**
(`otel-collector:4318`), which forwards traces to **Jaeger**, logs to **Loki** and metrics to **Prometheus**:

- **Kong** (`opentelemetry` plugin, act 1+): a span per request with its plugins' timings, an access-log record per
  request, and its own errors. It starts the trace and passes it on (W3C `traceparent`), and returns `X-Trace-Id`.
  Before Loki, the collector removes credentials (cookies, API keys), LLM conversations, the route's and service's
  fixed configuration (their names stay) and a few transport headers, so each line stays under Loki's metadata limit.
- **Services** (`tripnest_common/telemetry.py`): a span per request, per SQL statement and per call to another service,
  so a booking shows Kong → bookings-svc → flights-svc / hotels-svc → Postgres in one trace. Every log line carries the
  trace and span IDs. `X-Request-ID` is the trace ID too, unless the caller sent one.
- **Grafana** links the two: in a Jaeger trace, *Logs for this span* opens that trace's logs from every service; in
  Loki, each line's *Open trace in Jaeger* link opens its trace.
- **Other containers' logs:** Keycloak (failed logins), Postgres, Redis, the PII service, the web app's nginx, Kong's
  own errors and the observability stack itself don't speak OTLP; the collector reads their Docker log files and sends
  them to Loki under the compose service's name (`{service_name="keycloak"}`).
- **Metrics:** Kong's `prometheus` plugin (requests, latency, upstream health, AI tokens and cost), the services'
  own (`http_server_request_duration_seconds` per route and version, `db_client_operation_duration_seconds` per SQL
  operation, `tripnest_bookings_total` by outcome and reason, `tripnest_bookings_value_total`), and span metrics the
  collector derives from every trace (`traces_span_metrics_*`: rate, errors and latency per operation, which Jaeger's
  Monitor tab reads). Dashboards: *TripNest × Kong* (gateways), *TripNest services* (services, SQL, bookings) and
  *TripNest platform* (alerts and the telemetry pipeline).
- **Alerts** (`infra/observability/prometheus/rules/tripnest.yml`, at http://localhost:9090/alerts and on the platform
  dashboard): Kong errors and latency, unhealthy upstream targets, a lost Konnect connection, LLM spend, service
  errors, slow SQL, failing bookings, and the pipeline itself (a scrape target down, the collector failing to deliver
  or refusing data, Loki discarding lines), because the other alerts can't be trusted when it drops data. Nothing is
  sent anywhere; there is no Alertmanager on a demo laptop.
- **Kept across restarts:** Jaeger (on disk, 72 h), Loki (72 h) and Prometheus (7 days) keep their data in volumes,
  and the collector remembers how far it read each container log. `make clean` deletes them.

Telemetry is on when `OTEL_EXPORTER_OTLP_ENDPOINT` is set (compose sets it), so tests and the CLI run without it.

### LLM calls (Langfuse)

`make up-llm-observability` starts **Langfuse** at http://localhost:3300 (admin@tripnest.dev, password from
`make passwords`). It shows each question Nest sends through the AI Gateway as one trace: what Kong did with it (login,
guardrails, routing) and the LLM call, with the model that answered, tokens, cost and latency.

- **Where it comes from:** Kong's AI Gateway traces every request; for each LLM call it adds a `chat <model>` span
  carrying the OpenTelemetry GenAI attributes (`gen_ai.request.model`, `gen_ai.usage.input_tokens`, …), which Langfuse
  turns into a *generation*. The collector sends Langfuse the AI requests only: Kong's request span, its AI policies
  and the calls they made, and the LLM call (router, CORS, DNS and requests without a valid token stay in Jaeger). The
  trace ID is the same as in Jaeger, where the full request is.
- **Travelers and conversations:** the AI Gateway's `trace-caller` policy puts the caller's Keycloak ID (`user.id`)
  and Nest's conversation ID (`session.id`, from the page's `X-Conversation-Id` header) on each trace, so Langfuse's
  *Users* and *Sessions* pages group the questions by traveler and by chat.
- **Guardrails (act 5):** the prompt guards, the PII sanitizer and the token budget show as *guardrail* steps. A prompt
  Kong refused is a trace with no generation, marked WARNING (400 for a guard, 429 for a spent budget); a failure is
  ERROR, with the failing call under its policy (e.g. the embeddings request of the semantic guard).
- **Feedback:** 👍 / 👎 under a Nest reply becomes a `user-feedback` score (1 / 0) on that reply's trace. The page
  sends it straight to Langfuse with the project's public key, which can only add scores; it is built into the web
  app by `make up` / `make up-apps` (no key, no buttons).
- **Cost:** Langfuse prices each call from `infra/tripnest.yaml` (`ai_gateway.models`). The `make` target loads the
  prices, so after a price change run `python3 infra/llm-observability/model_prices.py`.
- **Conversations:** Kong also puts the prompt and the answer on the span (the models' `logging.payloads`, on by
  default), so Langfuse shows them. The collector strips them from what goes to Jaeger and Loki, which have no login.
  To keep them out of Langfuse too:
  `make act N=… AI_ARGS="-var log_llm_payloads=false"`.

**Nest** (`/assistant`, "Ask Nest" in the menu): the travel assistant, a chat with a model menu like ChatGPT's. The
page sends the conversation and a model name to Kong's AI Gateway (`:8010/ai/chat/completions`, act 4 onward; its own
origin, allowed by CORS) and lists the models the AI Gateway serves (`/ai/models`). **Auto** lets Kong pick the cheapest model; any other choice goes to exactly that model. Under
each reply, the page shows which model answered (Kong's `X-Kong-LLM-Model` header), the tokens used and, from act 5,
cache hits and the traveler's remaining AI budget, plus 👍 / 👎 for Langfuse. The app holds no provider key or SDK. The chat logic is in
`features/assistant/conversation.ts` (tested with `make web-test`). Without the AI Gateway the page says it isn't
on yet.

The web app (`apps/frontend/web/`, React + TypeScript + Vite + TanStack Query) is organised by feature (`features/flights`, `hotels`,
`checkout`, `bookings`); all HTTP goes through `lib/apiClient.ts` and all auth through `auth/AuthContext.tsx`.

## Payment test tokens

`tok_visa`, `tok_mastercard` succeed; `tok_declined`, `tok_insufficient_funds` fail.

## Development without Docker

```bash
make test                      # bookings saga unit tests (Docker-only Python)
cd apps/frontend/web && npm install && npm run dev   # http://localhost:5173, proxies /api to localhost:8101/8201/8301
```

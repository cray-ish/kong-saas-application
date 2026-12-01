# TripNest × Kong: Demo Plan

> **Status:** draft for review. Nothing is implemented yet.
> **Format:** 35-minute live demo with a storyline, for a technical audience.
> **Scope:** Kong API Gateway + Kong AI Gateway + MCP. Gateway, services and identity run on the laptop; Kong's control
> plane, analytics and billing run in **Konnect** (trial, region `sg`), with Kong as a hybrid data plane.

---

## 1. The story in one paragraph

**TripNest** is a fictional travel booking SaaS. Travelers search and book flights and hotels, partner agencies use its API, and an AI assistant helps plan trips. Over the course of the demo TripNest grows: it launches, goes viral, signs partners, adds AI, has AI problems, and finally opens up to AI agents. Each stage causes a new problem, and Kong solves each one **without any change to application code**.

> **Key message:** the services contain only business logic. Identity, traffic control, caching, LLM access, PII protection, cost control and agent access all live in Kong.

---

## 2. The business (TripNest)

### Customers
| Customer | Channel | Identity (Keycloak) |
|---|---|---|
| 🧳 Travelers (B2C) | TripNest web app | Real login: Authorization Code + PKCE |
| 🏢 Partner agencies (B2B) | Public REST API | Client Credentials (machine-to-machine) |
| 👩‍💻 Partner developers | `/developers` Swagger portal | Real login: Authorization Code (browser session) |
| 🤖 AI agents | MCP endpoint `/mcp` | OAuth token issued by Keycloak |
| 🕷️ Bad actors | Anything left open | none (that's the point) |

### Partner plans
| | **Free** | **Premium** |
|---|---|---|
| Flight and hotel search | ✅ 10 req/min | ✅ 100 req/min |
| Bookings API | ❌ (cannot even see its docs) | ✅ |
| AI assistant | 1,000 tokens/min | 20,000 tokens/min |
| MCP / agent access | ❌ | ✅ |

The plans are **Keycloak groups** (`partner-free`, `partner-premium`). Kong reads them from the token and enforces them. No service checks plans.

### Seeded identities
| User / client | Type | Group |
|---|---|---|
| `alice@traveler` | Traveler | `travelers` |
| `globetrotter-agency` | Partner client (client-credentials) | `partner-free` |
| `skyhigh-travel` | Partner client (client-credentials) | `partner-premium` |
| `dev@globetrotter`, `dev@skyhigh` | Partner developers (portal login) | matching partner group |
| `tripnest-agent` | MCP / agent client | `partner-premium` |
| `admin` | Platform admin | `admins` |

---

## 3. Services (real FastAPI services + Postgres)

**Stack:** Python 3.12 · FastAPI · SQLAlchemy 2 · Alembic migrations · Pydantic v2 · Uvicorn.
Each service has `/api/...`, `/health` (checks the real DB connection), `/openapi.json`, `/docs`.
The services **never handle authentication**: they trust identity headers that Kong injects (`X-User-Id`, `X-User-Email`, `X-Client-Id`, `X-Groups`) and are only reachable on the internal Docker network.

### `flights-svc` → `flights_db` (2 replicas)
- **Tables:** `airports` (real data, OpenFlights), `airlines` (real IATA codes), `flights`, `flight_inventory` (seats per fare class)
- **Public API:** `GET /api/flights` (search, filters, sort, paginate), `GET /api/flights/{id}`, `GET /api/airports?q=`
- **Internal API:** `POST /internal/flights/{id}/hold`, `POST /internal/holds/{id}/release` (not routed by Kong)
- **Seed:** ~50 real airports, ~15 airlines, ~200k flights over 90 days, so uncached search is realistically slow and caching makes a visible difference

### `hotels-svc` → `hotels_db`
- **Tables:** `hotels`, `room_types`, `room_availability` (per date)
- **Public API:** `GET /api/hotels?city=&checkin=&checkout=`, `GET /api/hotels/{id}`
- **Internal API:** hold / release rooms

### `bookings-svc` → `bookings_db`
- **Tables:** `bookings` (PENDING → CONFIRMED / CANCELLED), `booking_items`, `passengers` (passport **encrypted at rest**)
- **Public API:** `POST /api/bookings`, `GET /api/bookings` (the caller's own bookings), `GET /api/bookings/{id}`, `POST /api/bookings/{id}/cancel`
- **Business logic:** holds inventory in flights-svc + hotels-svc → simulated payment → confirm; if any step fails, it compensates (releases the holds). Bookings are owned by `X-User-Id` (travelers) or `X-Client-Id` (partners)
- Service-to-service calls go directly over the internal network (east-west); Kong handles the north-south traffic

### Database
- One `app-db` Postgres instance with **3 databases** (`flights_db`, `hotels_db`, `bookings_db`), each with its **own DB user** (one service can't read another's data)
- Kong has its own separate Postgres (`kong-db`)
- A one-shot `db-migrate` container runs Alembic and seeds the data; `make reset` truncates and re-seeds the data (~10s)

### Front ends
- **`web`**: TripNest UI (log in with Keycloak, search, book, "My trips", AI chat widget)
- **`developers`**: Swagger UI with one dropdown across all three specs. "Authorize" uses OAuth2 through Keycloak and "Try it out" calls go through Kong
  - Internal endpoints are removed from the published specs
  - The specs use the relative server URL `/api`, so they work behind any host

---

## 4. What Kong exposes (final state)

| Public path | Upstream | Protection (final) |
|---|---|---|
| `/` | `web` | public |
| `/auth/*` | Keycloak | public (login pages) |
| `/api/flights/*`, `/api/airports` | `flights-svc` ×2 | OIDC (bearer) · tier rate limit · cache · LB + health checks |
| `/api/hotels/*` | `hotels-svc` | OIDC · tier rate limit · cache |
| `/api/bookings/*` | `bookings-svc` | OIDC · ACL (`travelers`, `partner-premium`) · `oas-validation` |
| `/developers` | Swagger UI | OIDC browser login (session) |
| `/developers/specs/{flights,hotels}.json` | spec files | OIDC · ACL (any partner) |
| `/developers/specs/bookings.json` | spec file | OIDC · ACL (`partner-premium` only) |
| `/ai/chat` | OpenAI / DeepSeek / Qwen | OIDC · prompt guard · PII sanitizer · token limits · semantic cache · fallback |
| `/ai/v1/*` | same LLM pool (OpenAI-compatible) | OIDC; used by the MCP client's LLM ("the agent's brain goes through Kong too") |
| `/mcp` | flights + bookings exposed as MCP tools | OAuth (Keycloak) · ACL `partner-premium` · rate limit |
| each service's `/docs`, `/openapi.json`, `/internal/*` | — | **never routed** |

Kong is configured in **Konnect** (Gateway Manager replaces Kong Manager; there's no local Admin API). Grafana and Prometheus are **localhost only**.

---

## 5. Infrastructure (Docker Compose)

| Container | Purpose | Exposed |
|---|---|---|
| `kong` | Kong Gateway data plane (proxy, AI Gateway, MCP), managed from Konnect | :8000 → tunnel |
| `keycloak` (+ its DB in `app-db` or embedded) | Identity: realm `tripnest`, imported from JSON | via Kong `/auth` |
| `app-db` | Postgres: `flights_db`, `hotels_db`, `bookings_db` | internal |
| `db-migrate` | Alembic migrations + seed (one-shot) | — |
| `flights-svc` ×2, `hotels-svc`, `bookings-svc` | FastAPI services | internal |
| `web`, `developers` | Static front ends | via Kong |
| `redis` (Redis Stack) | Rate-limit counters + vector store (semantic cache/guard) | internal |
| `pii-service` | Kong AI PII anonymizer (backs `ai-sanitizer`) | internal |
| `prometheus`, `grafana` | Metrics + live dashboard (incl. AI tokens/cost) | localhost |
| `otel-collector`, `jaeger`, `loki` | OTLP in from Kong and the services; traces → Jaeger, logs → Loki, linked by trace ID in Grafana | localhost |
| `tunnel` | Public HTTPS URL for Kong :8000 | outbound only |
| Konnect Metering & Billing (SaaS) | Receives usage events, prices them against plans, builds invoices (act 6). The one SaaS piece | outbound from Kong |
| MCP client (see §9) | Real MCP client for the finale | localhost |

**Laptop requirements:** ~16 containers, so plan for **8–10 GB of free RAM** and Docker Compose v2.

### Request flows
1. **Traveler books a trip:** Browser → `/auth` login (Keycloak) → token → `POST /api/bookings` → Kong [OIDC validate → ACL `travelers` → OAS validation → inject `X-User-Id`] → bookings-svc → holds in flights-svc + hotels-svc → confirmed
2. **Partner searches:** `client_credentials` token from Keycloak → `GET /api/flights` → Kong [OIDC → group `partner-free` → 10 req/min → cache] → flights-svc replica
3. **AI chat with PII:** "My passport is X1234567…" → Kong [OIDC → prompt guard → sanitizer redacts → semantic cache → token budget → system prompt → OpenAI ⇢ fallback DeepSeek/Qwen] → answer → tokens + cost in Grafana
4. **Agent books:** MCP client → `/mcp` with a Keycloak token → Kong [OIDC → ACL premium → rate limit] → tool `search_flights` → tool `create_booking` → real booking in `bookings_db`

---

## 6. Demo running order (35 min)

Each beat follows the same pattern: **stakeholder message → break it → apply the Kong config → run it again.** Kong is configured with **Terraform** (`infra/gateway/kong/`); each act is one variable: `make act N=3` puts the gateway exactly into that act's state.

| Time | Act | Trigger | Kong features | Aha moment |
|---|---|---|---|---|
| 0–2 | **Intro** (slides) | — | — | Meet TripNest, its customers, the architecture |
| 2–5 | **1. Launch day** | Dev lead: "every team rebuilds the plumbing" | Services/Routes **generated from each team's OpenAPI spec** (`deck file openapi2kong` → `deck file kong2tf` → Terraform), gateway as code reviewed in PRs, Konnect Gateway Manager shows the result, secrets via the env Vault, Prometheus + OpenTelemetry on from day one | Three teams' specs become one front door: one route per operation, from one command |
| 5–9 | **2. We went viral** | SRE: "a bot is scraping prices and flights-svc is melting" | `bot-detection`, `rate-limiting-advanced` (Redis), `proxy-cache-advanced`, upstream LB + active health checks, `canary` (10% to flights v2) | Scraper blocked by User-Agent · search latency from ~250ms to ~5ms · **kill a flights replica live** and there are zero errors · v2 gets 10% and falls back to v1 if it dies |
| 9–14 | **3. Identity & partners** | CISO: "bookings is wide open!" + BizDev: "partners want tiers" | Keycloak + `openid-connect` (traveler login + client-credentials), ACL from Keycloak groups, consumer groups with per-tier limits, `oas-validation`, protected `/developers` portal, one booking traced end to end in Jaeger (OpenTelemetry) | The same API call behaves differently for the Free and Premium tokens; the Free developer **can't see the Bookings docs**; moving a partner to Premium in Keycloak changes their limits with no gateway change |
| 14–17 | **4. We added AI** | Dev lead: "Nest, smart search and the support copilot each call their own LLM, keys in three repos" | `ai-proxy` behind one endpoint (`/ai/chat`), provider switch OpenAI → DeepSeek → Qwen, `ai-prompt-decorator` | Live: type *"somewhere warm in December, 2 of us, under $800"* into **smart search** and the form fills itself; switch provider with one variable and both smart search and Nest keep working |
| 17–24 | **5. AI goes wrong** | CISO: "PII is going to LLMs" + CFO: "our AI bill!" | `ai-prompt-guard` / `ai-semantic-prompt-guard`, `ai-sanitizer`, `ai-rate-limiting-advanced` (token budgets per tier), `ai-semantic-cache`, `ai-proxy-advanced` (priority fallback OpenAI → DeepSeek → Qwen), AI metrics | Jailbreak blocked · passport redacted · a reworded question is answered from the cache at $0 · break OpenAI and Qwen answers |
| 24–28 | **6. Getting paid** | CFO: "Premium partners use us all day; API revenue is $0" | `metering-and-billing` (every partner API call and LLM token → usage events), partners mapped to Kong consumers, **Konnect Metering & Billing** (meters, plans, prices, invoices); optional `entitlement-enforcement` (3.16+) | Run the partner loop and a few AI questions, then **SkyHigh's meter and draft invoice move in Konnect**; travelers and anonymous search are never billed |
| 28–33 | **7. Finale: agents** | CEO: "can AI agents book trips through us?" | AI MCP Proxy (REST APIs → MCP tools), OAuth on MCP, the client's LLM calls through the AI Gateway, both metered to the agent's customer | A real MCP client books a real trip, and **both its tool calls and its LLM calls are governed and billed by Kong** |
| 33–35 | **Close** (slides) | — | — | "What's in the services vs. what's in Kong" |

**Grafana stays on screen throughout the demo**: requests, 429s, p95 latency, upstream health, LLM tokens, LLM cost, cache hit rate.

---

## 7. Slides (Excalidraw)

**Approach** (built: see `slides/README.md`)
- The source is one `slides.excalidraw` file with **one frame per slide**, generated by `slides/build.py` and editable on excalidraw.com
- `slides/presenter.html` plays it offline (`make slides`): build-up steps that draw themselves, fades, speaker-notes window with timer, overview; rough.js and the Excalidraw fonts are vendored
- The demo terminal and Grafana are separate windows; the slides only frame the story

**Visual direction: "classy hand-drawn"**
- Dark canvas (near-black) with off-white strokes; **one accent color per concern**: traffic = lime, identity = violet, AI = amber, cost = coral, agents = cyan, used consistently across all slides and the Grafana dashboard
- Excalifont for titles, Nunito for body text, Cascadia for code; few words per slide, lots of whitespace
- Diagrams that **build up across slides** (the same architecture drawing gains Kong, then Keycloak, then LLMs, then agents), so the audience watches the system grow
- Stakeholder triggers drawn as Slack-style hand-drawn message cards

**Slide list (20 as built: each act card is followed by an animated "In motion" scene)**
1. Title: *"TripNest: one gateway, from APIs to agents"*
2. Meet TripNest (what it sells, 4 customer types)
3. The architecture before Kong (every service doing everything: a messy diagram)
4. The architecture with Kong (the clean front door)
5–10. Act cards (one per act: stakeholder message + "what we'll fix")
11. Anatomy of an AI request (the plugin pipeline as a hand-drawn conveyor belt)
12. Agents and MCP (client → Kong → tools → services)
13. Recap: **"In the services" vs. "In Kong"** (two columns)
14. Thank you / Q&A

---

## 8. Repo layout

```
kong-saas-application/
├── PLAN.md
├── README.md
├── Makefile                         # entry point: up, down, reset, act N=…, specs, kong-generate, kong-validate, tunnel, slides
├── apps/
│   ├── backend/
│   │   ├── common/                  # shared FastAPI package (health, identity headers, logging, errors)
│   │   ├── flights/                 # FastAPI app, models, alembic/, seed/
│   │   ├── hotels/
│   │   └── bookings/
│   └── frontend/
│       ├── web/                     # TripNest UI (React + Vite)
│       └── developers/              # Swagger UI multi-spec + published specs
├── infra/
│   ├── .env.example                 # Konnect token, LLM keys, secrets (copy to infra/.env)
│   ├── secrets/                     # data plane key + cert, Konnect endpoints (git-ignored)
│   ├── data/                        # stack: compose.yml (Postgres)
│   │   └── postgres/init/           # creates 3 DBs + per-service users
│   ├── apps/                        # stack: compose.yml (services + init jobs, web)
│   ├── identity/                    # stack: compose.yml (Keycloak)
│   │   └── keycloak/                # realm template: clients, groups, users
│   ├── observability/               # stack: compose.yml (OTel Collector, Jaeger, Loki, Prometheus, Grafana)
│   │   ├── otel-collector/          # collector pipeline config
│   │   ├── loki/                    # Loki config
│   │   ├── prometheus/              # scrape config
│   │   └── grafana/                 # provisioning + dashboard JSON
│   ├── gateway/                     # stack: compose.yml (Kong data plane, Redis Stack, PII service)
│   │   └── kong/                    # Terraform (Kong/konnect provider): control plane + one file per act, `var.act` = 1…7
│   │       ├── specs/               # OpenAPI specs exported from the services (make specs)
│   │       ├── apiops/              # openapi2kong pipeline + per-API patches (make kong-generate)
│   │       ├── openapi.generated.tf # services + routes generated from the specs
│   │       └── act1-launch.tf … act7-agents.tf
│   ├── tunnel/                      # tunnel start script
│   └── scripts/                     # smoke.sh and other stack checks
├── demo/
│   ├── scripts/                     # act2-attack.sh, act2-fix.sh, …
│   └── triggers/                    # stakeholder message cards
├── slides/
│   ├── slides.excalidraw            # the deck (one frame per slide)
│   ├── build.py                     # generates it (make slides-build)
│   ├── presenter.html               # offline presenter (make slides)
│   └── vendor/                      # rough.js + Excalidraw fonts
└── docs/
    ├── RUN-SHEET.md                 # minute-by-minute script + talking points
    └── TROUBLESHOOTING.md
```

---

## 9. Build phases

| # | Phase | Output | Done when |
|---|---|---|---|
| 0 | Verify versions | ✅ Kong 3.16.0.3 data plane on Konnect; every plugin available in the Terraform provider schema | Plugin list matches this plan |
| 1 | Infra skeleton | ✅ Compose: Kong data plane (Konnect), Postgres, Keycloak, Redis Stack, PII service, OTel Collector, Jaeger, Loki, Prometheus, Grafana, flights v2 | `make up` → all healthy |
| 2 | Services | ✅ 3 FastAPI services, migrations, real seed data, holds/compensation logic, tests, `X-Service-Version` | Booking flow passes end to end directly against the services |
| 3 | Identity | ✅ Realm template + per-laptop secrets; `groups`, `traveler_id`, `azp`; public issuer via Kong, internal backchannel; web app signs in with Keycloak (works in every act) | Tokens contain `groups`, `sub`, `client_id` |
| 4 | Kong acts 1–3 | ✅ Applied and verified live (see infra/gateway/kong/README.md). Terraform acts 1–3: openapi2kong → kong2tf pipeline, routing, traffic, canary, bot detection, OTel, OIDC/ACL/tiers, OAS validation, `/developers` | Each act's break/fix script behaves as expected |
| 5 | Kong acts 4–5 | AI routes, guards, sanitizer + PII service, token limits, semantic cache, fallback | Each AI beat behaves as expected with all 3 providers |
| 6 | Finale | MCP proxy config, OAuth on `/mcp`, MCP client wired to Kong for both tools and LLM | The client books a real trip |
| 7 | Front ends | ✅ TripNest web UI (Keycloak login, smart search) · ⏳ developers portal | Login → search → book → chat works in the browser |
| 8 | Observability | Grafana dashboard (traffic + AI tokens/cost) | All panels move during the scripts |
| 9 | Tunnel | Stable public URL; Keycloak/redirects configured for it | Full flow works from a phone over the tunnel |
| 10 | Slides | ✅ `slides.excalidraw` + presenter, 22 slides with animated scenes | Clicks through all slides |
| 11 | Run sheet + dry run | RUN-SHEET.md, TROUBLESHOOTING.md, full rehearsal from `make reset` | 35 min end to end, twice, without problems |

---

## 10. Risks & mitigations

| Risk | Mitigation |
|---|---|
| An LLM provider fails mid-demo | 3-provider fallback chain (that's also a demo beat) |
| LLM output varies | Low temperature + pre-tested prompts |
| **The tunnel URL changes → Keycloak issuer/redirects break** | Use a stable tunnel hostname (see decision A) and one `PUBLIC_URL` variable that drives Keycloak + Kong + the front ends |
| Act state gets messed up live | `make act N=…` restores the exact state (Terraform converges); `make reset` re-seeds the DBs |
| Laptop resources | Stated RAM requirement; images pulled and warmed up beforehand |
| Konnect trial expiry | Check the trial's end date against the demo date |
| Venue internet (Konnect) | Switching acts needs Konnect: phone hotspot as backup; the data plane keeps serving its last config if Konnect is unreachable; recorded backup video |
| Metering & Billing not in the trial | Kong lists it as a separate purchase: confirm the Konnect trial includes it before rehearsing act 6 |
| Venue network | Recorded backup video of the full run |

---

## 11. Open decisions

**A. Tunnel provider.** Keycloak needs a **stable** public hostname (token issuer and redirect URIs).
- **Recommended: ngrok free account with its free static domain** (stable URL, no domain purchase). Downside: free-tier browsers see a one-time warning page.
- Cloudflare quick tunnel: no account, but the URL changes on every start, so everything has to be reconfigured each run (scriptable, but fragile live).
- Cloudflare named tunnel: the cleanest option, but needs a domain you own.

**B. Real MCP client.**
- **Recommended: Open WebUI** (self-hosted, one container). Its LLM points at Kong's `/ai/v1` (OpenAI / DeepSeek / Qwen) and its MCP tools point at Kong's `/mcp`, so **the agent's brain and hands both go through Kong**. *(I'll verify its MCP OAuth support during Phase 0.)*
- Claude Desktop: the most polished agent UX, but it uses Claude models (needs a Claude account), so its LLM calls bypass your AI Gateway.
- VS Code (Copilot agent mode): familiar to developers, but less "product-like" on stage.

**C. Slide presenter.** Custom `presenter.html` (recommended: full-screen, transitions, speaker notes), or present straight from excalidraw.com (zooming between frames; simpler but less polished).

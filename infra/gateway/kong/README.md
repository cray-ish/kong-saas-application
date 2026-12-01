# Kong configuration (Terraform)

Kong runs in **hybrid mode with Konnect**: the **control plane** lives in Konnect (region `sg`), and a **data plane**
(the `kong` container in `infra/gateway/compose.yml`) runs on the laptop, next to the services. The data plane pulls its
configuration and Enterprise entitlements from Konnect and reports analytics back, so there is no license file and no
Kong database.

Every Kong entity for the demo (the control plane itself, services, routes, upstreams, consumers, consumer groups, vault
and **all plugins**) is managed here with the official [`Kong/konnect`](https://registry.terraform.io/providers/Kong/konnect)
provider. Nothing is configured by hand in the Konnect UI or with decK; the UI is where you *look* (Gateway Manager,
Analytics) on stage.

```
Terraform ──Konnect API──► control plane "tripnest" (Konnect, sg) ◄──mTLS── kong data plane (laptop :8000) ──► services
```

The story is one variable, `act` (1–7). Acts are cumulative: `make act N=4` gives you everything from acts 1–4.

## The APIs are generated from their OpenAPI specs

The flights, hotels and bookings services and their routes aren't written by hand. They come from each team's spec:

```
FastAPI app ─► specs/<api>.json ─► deck file patch ─► deck file openapi2kong ─► deck file merge ─► deck file kong2tf ─► openapi.generated.tf
 (make specs)   (plain OpenAPI)     (+ apiops/<api>.patch.yaml:              (1 service per API,                       (konnect_gateway_* resources)
                                     name + upstream address)                 1 route per operation)
```

- **One route per operation**, named after its `operationId` (`konnect_gateway_route.flights_search_flights` and so on).
  A team adds an endpoint, re-runs `make specs kong-generate`, and the gateway gets a route for it.
- **The specs stay plain.** Gateway facts (service name, upstream address) live in `apiops/<api>.patch.yaml` and
  are patched into a pipeline copy, so services keep only business logic. `kong2tf --provider konnect` writes the
  resources; the pipeline points them at the control plane Terraform creates (`local.cp_id`).
- **decK never talks to Kong.** It's only a code generator; Terraform applies everything, so one tool owns the gateway.
- **Plugins attach to the generated services**, so every operation, including future ones, is covered. MCP tools
  attach to the generated route of their operation and take method + path from the spec.
- `openapi.generated.tf` is committed so the change is reviewable in a PR. `make kong-validate` regenerates it first.

## Commands

```bash
make specs kong-generate          # services' OpenAPI → specs/*.json → openapi.generated.tf
make kong-validate                # regenerate, then fmt + validate + plan all 7 acts (offline)
make act N=1                      # first time: creates the control plane + data plane trust, then act 1
make kong-up                      # start the local data plane; it connects to Konnect and gets the config
make kong-plan N=2                # preview the next act's changes on stage
make act N=4 TF_ARGS="-var ai_provider=deepseek"            # live provider switch
make act N=5 TF_ARGS="-var simulate_openai_outage=true"     # outage drill → DeepSeek answers
make act N=6                      # metering on: usage flows to Konnect Metering & Billing
```

Terraform (`hashicorp/terraform:1.17.1`) and decK (`kong/deck:v1.69.0`) run in Docker. Terraform reads the Konnect
token from `KONNECT_TOKEN` in `infra/.env` (git-ignored) and talks to `https://sg.api.konghq.com`, so **switching acts
needs internet**; if Konnect is unreachable the data plane keeps serving its last configuration.

The data plane's identity is a certificate pinned on the control plane: `make konnect-cert` creates the key pair in
`infra/secrets/` (git-ignored). Only the certificate is uploaded; the key never leaves the laptop or enters Terraform
state. `make kong-up` writes the control plane endpoints to `infra/secrets/konnect-dp.env` and starts the container.

## What each act turns on

| Act | File | Kong entities and plugins |
|---|---|---|
| 1 Launch day | `openapi.generated.tf`, `act1-launch.tf` | 3 API services + 10 routes generated from the specs, web service + route, Keycloak at `/auth`, vault (env), flights upstream + 2 targets, `prometheus`, `opentelemetry` (traces, access logs, Kong logs) |
| 2 We went viral | `act2-traffic.tf` | active/passive health checks, `bot-detection`, `rate-limiting-advanced` (per IP, Redis), `proxy-cache-advanced`, `canary` → flights v2 upstream |
| 3 Identity & partners | `act3-identity.tf` | consumer groups (travelers, partner-free, partner-premium), `request-transformer` (strips forged identity headers), `openid-connect` (bearer on APIs, auth code + session on `/developers`), `acl`, per-plan `rate-limiting-advanced`, `oas-validation`, developer portal routes |
| 4 We added AI | `act4-ai.tf` | `/ai/chat` route, `ai-proxy` (one provider, switchable), `ai-prompt-decorator` |
| 5 AI goes wrong | `act5-ai-governance.tf` | `ai-proxy-advanced` (priority fallback OpenAI → DeepSeek → Qwen), `ai-prompt-guard`, `ai-semantic-prompt-guard`, `ai-sanitizer`, `ai-rate-limiting-advanced` (token budget per plan), `ai-semantic-cache` |
| 6 Getting paid | `act6-billing.tf` | `metering-and-billing` (global: every API call and LLM token of a billed customer → Konnect), one consumer per billed client (`custom_id` = Konnect subject key), `openid-connect` / `ai-mcp-oauth2` map the token's client to it; optional `entitlement-enforcement` (`var.entitlements`, 3.16+) |
| 7 Agents | `act7-agents.tf` | `ai-mcp-proxy` (9 tools, each a conversion-only plugin on its operation's generated route, + listener on `/mcp`), `ai-mcp-oauth2`, `/ai/v1` OpenAI-compatible route with `key-auth`, `request-termination` (`/models`) and the same AI governance |

`terraform output plugins_enabled` lists the plugins active in the current act.

## What Kong needs at runtime

These belong to the compose stack and Keycloak realm, not to Terraform:

- **Kong Gateway data plane `kong/kong-gateway:3.16.0.3`** (`make kong-up`), entitled through Konnect. Native DeepSeek
  and Metering & Billing need 3.14+, the MCP plugins 3.12+, and the optional Entitlement Enforcement 3.16+, so every
  plugin in this config is available. Tracing is switched on in the container (`KONG_TRACING_INSTRUMENTATIONS=all`).
- **Secrets as Kong environment variables**, read through the vault (`{vault://tripnest/...}`), so they never enter
  Terraform state. Each holds the full header value:
  `TRIPNEST_OPENAI_AUTH_HEADER="Bearer sk-..."`, `TRIPNEST_DEEPSEEK_AUTH_HEADER`, `TRIPNEST_DASHSCOPE_AUTH_HEADER`,
  plus `TRIPNEST_DEVELOPERS_CLIENT_SECRET`, `TRIPNEST_SESSION_SECRET` (32+ random chars) and, from act 6,
  `TRIPNEST_KONNECT_METERING_TOKEN` (a Konnect token allowed to ingest usage events).
- **Redis Stack** (RediSearch) at `redis:6379` for counters and vectors; **Kong AI PII service** at `pii-service:8080`;
  the **OpenTelemetry Collector** at `otel-collector:4318` (traces → Jaeger, logs → Loki); **flights-svc-v2** for the canary (optional: without it, canary traffic falls back to v1).
- **Keycloak** served under `/auth` (`KC_HTTP_RELATIVE_PATH=/auth`), `KC_HOSTNAME=<public_url>/auth`, and
  `KC_HOSTNAME_BACKCHANNEL_DYNAMIC=true`, so Kong can discover it internally while tokens carry the public issuer.
  The realm must:
  - put a flat `groups` claim (group names, no leading `/`) in access tokens;
  - emit `traveler_id` only for traveler logins. Partner service-account tokens also have a `sub`, so `sub` can't
    mean "traveler" (see `identity_claims` in `variables.tf`);
  - have the confidential client `developer-portal` with redirect URI `<public_url>/developers`;
  - use the client IDs `globetrotter-agency`, `skyhigh-travel` (partners) and `tripnest-agent` (act 7): Kong maps
    them to the billed consumers of the same name (`var.billed_partners`, `var.agent_client_id`).
- **The web app** must log travelers in with Keycloak from act 3 on. Its current "Sign in as…" dev login sends identity
  headers itself, which Kong strips from act 3: that's the "bookings is wide open" problem being fixed.

## Verified on the live gateway

Acts 1–3 have run against the real stack (Konnect `sg`, Kong 3.16.0.3, Keycloak 26.8):

- **Act 1**: generated routes serve the web app and all three APIs; both flights replicas share traffic; a booking is one trace in Jaeger from Kong through bookings-svc, flights-svc, hotels-svc and their SQL; Kong's access log reaches Loki with the same trace ID (Authorization is redacted by Kong, cookies are dropped by the collector).
- **Act 2**: `PriceGrabber` gets 403; the 21st anonymous request in a minute gets 429 (`RateLimit-Remaining`, `Retry-After`);
  a repeated flight search drops from ~290 ms to ~4 ms (`X-Cache-Status: Hit`); about 1 in 10 requests answers
  `X-Service-Version: 2.0.0` (canary).
- **Act 3**: no token or a forged `X-User-Id` → 401; an edited token → 401; Alice books and sees her booking, while
  Mallory's token plus `X-User-Id: alice` sees nothing (Kong strips and re-sets the header); the Free partner gets 403 on
  bookings and 429 after 30 searches while Premium keeps going (claim-based consumer groups take precedence over the
  anonymous limit); a booking without passengers is rejected by Kong (`oas-validation`, 400); `/developers` redirects
  to the Keycloak login through Kong.
- **Act switches under load**: 215 requests during act 1 → 2 → 1, no errors; targets are never replaced and
  `make act` waits for the data plane's new config hash.

## Still to verify on a live gateway

1. How `openid-connect` writes the `groups` array into `X-Groups` (no service reads it yet).
2. MCP tool calls run through their route's plugins (OIDC, ACL, OAS validation) with the forwarded token, a tool
   path like `/api/flights/{flight_id}` matches its generated regex route, and the listener's `default_acl`
   matches claim-based consumer groups.
3. The `ai-sanitizer` PII types and `ai-semantic-*` thresholds behave sensibly with the demo prompts (needs LLM keys).
4. Model names and per-token costs in `var.llms` are current.
5. Act 6: when a token maps to a billed consumer, claim-based consumer groups still apply, and usage events reach
   Konnect under the consumer's `custom_id`.
6. The Konnect trial includes Metering & Billing and the AI Gateway plugins (Kong lists Metering & Billing as a
   separate purchase).
7. MCP tool parameters: the Konnect provider only carries each parameter's `type`, so enums and patterns live in the
   descriptions. Check the MCP client still picks valid values (fare class, sort, status).

## Konnect Metering & Billing (act 6)

Kong only **meters**: it sends `kong.api_request` and `kong.llm_request` events (CloudEvents) to Konnect, with the
consumer's `custom_id` as the subject. Pricing and invoicing are configured once in Konnect (no Terraform resources
exist for this side yet):

1. **Meters**: API requests (count of `kong.api_request`) and AI tokens (sum of `tokens` on `kong.llm_request`).
2. **Features** on those meters, e.g. `partner-api` and `ai-tokens`.
3. **Plans** matching the Keycloak tiers: *Free* (included searches, no AI tokens) and *Premium* (monthly fee plus
   per-search and per-1M-token prices). The slide's invoice uses $49/month, $0.002 per search and $4 per 1M tokens.
4. **Customers** `globetrotter-agency` (Free), `skyhigh-travel` (Premium) and `tripnest-agent` (Premium), each with
   its **subject key equal to the client ID**, and a subscription to its plan.
5. A **token** that may ingest events, exported to Kong as `TRIPNEST_KONNECT_METERING_TOKEN`, and the ingest URL of
   your region in `var.metering.ingest_endpoint` (default: US).

On stage: run the partner loop and a few AI questions after `make act N=6`, then open the customer in Konnect to show
the meter and the draft invoice moving.

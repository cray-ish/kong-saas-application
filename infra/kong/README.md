# Kong configuration (Terraform)

Every Kong entity for the demo (services, routes, upstreams, consumers, consumer groups, vault and **all plugins**)
is managed here with the official [`Kong/kong-gateway`](https://registry.terraform.io/providers/Kong/kong-gateway)
provider against the Admin API. Nothing is configured by hand or with decK.

The story is one variable, `act` (1–6). Acts are cumulative: `make act N=4` gives you everything from acts 1–4.

## The APIs are generated from their OpenAPI specs

The flights, hotels and bookings services and their routes aren't written by hand. They come from each team's spec:

```
FastAPI app ─► specs/<api>.json ─► deck file patch ─► deck file openapi2kong ─► deck file merge ─► deck file kong2tf ─► openapi.generated.tf
 (make specs)   (plain OpenAPI)     (+ apiops/<api>.patch.yaml:              (1 service per API,                       (kong-gateway_* resources)
                                     name + upstream address)                 1 route per operation)
```

- **One route per operation**, named after its `operationId` (`kong-gateway_route.flights_search_flights` and so on).
  A team adds an endpoint, re-runs `make specs kong-generate`, and the gateway gets a route for it.
- **The specs stay plain.** Gateway facts (service name, upstream address) live in `apiops/<api>.patch.yaml` and
  are patched into a pipeline copy, so services keep only business logic.
- **decK never talks to Kong.** It's only a code generator; Terraform applies everything, so one tool owns the gateway.
- **Plugins attach to the generated services**, so every operation, including future ones, is covered. MCP tools
  attach to the generated route of their operation and take method + path from the spec.
- `openapi.generated.tf` is committed so the change is reviewable in a PR. `make kong-validate` regenerates it first.

## Commands

```bash
make specs kong-generate          # services' OpenAPI → specs/*.json → openapi.generated.tf
make kong-validate                # regenerate, then fmt + validate + plan all 6 acts (no Kong needed)
make act N=1                      # configure the running gateway for act 1
make kong-plan N=2                # preview the next act's changes on stage
make act N=4 TF_ARGS="-var ai_provider=deepseek"            # live provider switch
make act N=5 TF_ARGS="-var simulate_openai_outage=true"     # outage drill → DeepSeek answers
```

Terraform (`hashicorp/terraform:1.17.1`) and decK (`kong/deck:v1.69.0`) run in Docker. `act`, `kong-plan` and
`kong-destroy` join the compose network and reach Kong at `http://kong:8001`.

## What each act turns on

| Act | File | Kong entities and plugins |
|---|---|---|
| 1 Launch day | `openapi.generated.tf`, `act1-launch.tf` | 3 API services + 10 routes generated from the specs, web service + route, vault (env), flights upstream + 2 targets, `prometheus`, `opentelemetry` |
| 2 We went viral | `act2-traffic.tf` | active/passive health checks, `bot-detection`, `rate-limiting-advanced` (per IP, Redis), `proxy-cache-advanced`, `canary` → flights v2 upstream |
| 3 Identity & partners | `act3-identity.tf` | consumer groups (travelers, partner-free, partner-premium), `request-transformer` (strips forged identity headers), `openid-connect` (bearer on APIs, auth code + session on `/developers`), `acl`, per-plan `rate-limiting-advanced`, `oas-validation`, Keycloak and developer portal routes |
| 4 We added AI | `act4-ai.tf` | `/ai/chat` route, `ai-proxy` (one provider, switchable), `ai-prompt-decorator` |
| 5 AI goes wrong | `act5-ai-governance.tf` | `ai-proxy-advanced` (priority fallback OpenAI → DeepSeek → Qwen), `ai-prompt-guard`, `ai-semantic-prompt-guard`, `ai-sanitizer`, `ai-rate-limiting-advanced` (token budget per plan), `ai-semantic-cache` |
| 6 Agents | `act6-agents.tf` | `ai-mcp-proxy` (9 tools, each a conversion-only plugin on its operation's generated route, + listener on `/mcp`), `ai-mcp-oauth2`, `/ai/v1` OpenAI-compatible route with `key-auth`, `request-termination` (`/models`) and the same AI governance |

`terraform output plugins_enabled` lists the plugins active in the current act.

## What Kong needs at runtime

These belong to the compose stack (not built yet) and Keycloak realm, not to Terraform:

- **Kong Gateway Enterprise 3.14+** with a license. That's the first release with native DeepSeek, and the MCP plugins need 3.12+.
  Also set `KONG_TRACING_INSTRUMENTATIONS=all` and `KONG_TRACING_SAMPLING_RATE=1.0`.
- **Secrets as Kong environment variables**, read through the vault (`{vault://tripnest/...}`), so they never enter
  Terraform state. Each holds the full header value:
  `TRIPNEST_OPENAI_AUTH_HEADER="Bearer sk-..."`, `TRIPNEST_DEEPSEEK_AUTH_HEADER`, `TRIPNEST_DASHSCOPE_AUTH_HEADER`,
  plus `TRIPNEST_DEVELOPERS_CLIENT_SECRET` and `TRIPNEST_SESSION_SECRET` (32+ random chars).
- **Redis Stack** (RediSearch) at `redis:6379` for counters and vectors; **Kong AI PII service** at `pii-service:8080`;
  **Jaeger** at `jaeger:4318`; **flights-svc-v2** for the canary (optional: without it, canary traffic falls back to v1).
- **Keycloak** served under `/auth` (`KC_HTTP_RELATIVE_PATH=/auth`), `KC_HOSTNAME=<public_url>/auth`, and
  `KC_HOSTNAME_BACKCHANNEL_DYNAMIC=true`, so Kong can discover it internally while tokens carry the public issuer.
  The realm must:
  - put a flat `groups` claim (group names, no leading `/`) in access tokens;
  - emit `traveler_id` only for traveler logins. Partner service-account tokens also have a `sub`, so `sub` can't
    mean "traveler" (see `identity_claims` in `variables.tf`);
  - have the confidential client `developer-portal` with redirect URI `<public_url>/developers`.
- **The web app** must log travelers in with Keycloak from act 3 on. Its current "Sign in as…" dev login sends identity
  headers itself, which Kong strips from act 3: that's the "bookings is wide open" problem being fixed.

## Validated vs. still to verify on a live gateway

`make kong-validate` proves every act is accepted by the provider schema and that all values and conditionals
evaluate. It can't prove runtime behaviour. Check these once Kong runs:

1. Plugins scoped to consumer groups that come from the token claim (`consumer_groups_claim`, no Kong consumer) take
   precedence over the route-level anonymous limit.
2. How `openid-connect` writes the `groups` array into `X-Groups` (the services expect comma-separated values).
3. MCP tool calls run through their route's plugins (OIDC, ACL, OAS validation) with the forwarded token, a tool
   path like `/api/flights/{flight_id}` matches its generated regex route, and the listener's `default_acl`
   matches claim-based consumer groups.
4. The `ai-sanitizer` PII types and `ai-semantic-*` thresholds behave sensibly with the demo prompts (tune in rehearsal).
5. Model names and per-token costs in `var.llms` are current.

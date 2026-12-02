# AI Gateway configuration (Terraform)

Everything AI in TripNest runs on **Kong AI Gateway**, a separate product and control plane in Konnect (Konnect › AI
Gateway › `tripnest-ai`), next to the API gateway (`infra/api-gateway/kong`) that serves the web app and the REST APIs.
No LLM or MCP traffic goes through the API gateway.

```
                                 ┌─ Konnect: AI Gateway "tripnest-ai" ◄── Terraform (this folder)
                                 │      models · providers · policies · consumers · MCP server
                               mTLS
                                 │
Nest (browser) ──CORS──► ai-gateway data plane (laptop :8010) ──► DeepSeek
agent app ─────────────►   /ai/models  /ai/chat/completions        (keys from its env vault)
MCP client ────────────►   /ai/v1/…    /mcp ──tools──► API gateway (:8000) ──► flights, hotels, bookings
```

**What** it does (models, prices, plans and budgets, guardrails, agents, billing) is set in
[`infra/tripnest.yaml`](../../tripnest.yaml); `config.tf` reads and checks it, the act files turn it into Konnect
entities. This folder is the **how**.

The data plane is `kong/kong-ai-gateway:2.3.3` (`make ai-up`). It trusts Konnect with the laptop's data plane
certificate, the same key pair as the API gateway (`make konnect-cert`). The story uses the same `act` variable as the
API gateway, and `make act N=…` applies both. The AI Gateway exists from act 1, so its data plane can connect, and
gets its configuration from act 4.

## What each act turns on

| Act | File | AI Gateway entities and policies |
|---|---|---|
| 1–3 | `konnect.tf` | the AI Gateway (hybrid), the data plane certificate, the env vault, global `prometheus` (AI metrics), `opentelemetry`, `cors` (the web app's origins) |
| 4 We added AI | `act4-nest.tf` | a model provider per model in `infra/tripnest.yaml` (key from the vault); the Keycloak `openid-connect` auth strategy (`groups` claim → plan consumer groups, client ID → `X-Client-Id`, `sub` → `X-Caller-Id`); one model per choice in Nest's menu on `POST /ai/chat/completions`, picked by the body's `model`: `auto` (every model, cheapest first: priority balancer, weight from price) and `deepseek`; `GET /ai/models` (HTTP agent + `request-termination`); `ai-prompt-decorator` |
| 5 AI goes wrong | `act5-governance.tf` | `ai-prompt-guard`, `ai-semantic-prompt-guard`, `ai-sanitizer` (+ a passport pattern), `ai-rate-limiting-advanced` (a budget per caller, sized by plan and attached to each plan's consumer group, and a fallback on the models), `ai-semantic-cache`, failover on the models' balancer (retries, circuit breaker) |
| 6 Getting paid | `act6-billing.tf` | `metering-and-billing` on Nest's models, run only for partner plans (CEL `condition`), customer = `X-Client-Id` |
| 7 Agents | `act7-agents.tf` | `tripnest-assistant` model on `/ai/v1` (key-auth strategy, the agent's API-key consumer in `partner-premium`, its own metering policy), `GET /ai/v1/models`; MCP server (conversion listener) on `/mcp`: 9 tools from the OpenAPI operations, called through the API gateway with the caller's token, Keycloak OAuth with protected resource metadata, tools for `partner-premium` only, a rate limit on `tools/call` |

The act 5 and 6 policies are created with the models in act 4, switched off (`enabled = false`), and switched on by
their act. Konnect won't delete a policy that a model or consumer group still references, so moving between acts only
ever flips `enabled`.

## Commands

```bash
make act N=4                                      # Nest's model menu (needs the LLM keys in infra/.env)
make ai-up                                        # start the data plane and the PII service
make act N=5 AI_ARGS="-var simulate_outage=deepseek"   # outage drill: Auto's first choice is down → the next cheapest answers
make act N=7                                      # needs TF_VAR_mcp_client_api_key: the agent app's API key
make ai-down ai-up                                # after changing an LLM key in infra/.env
```

`terraform output models` lists each model's targets in priority order; `terraform output policies_enabled` lists the
policies active in the current act.

## What it needs at runtime

- **LLM keys** in `infra/.env`, passed to the data plane and read through the vault: `TRIPNEST_DEEPSEEK_AUTH_HEADER`
  and `TRIPNEST_OPENAI_AUTH_HEADER`, each the full `Bearer …` value. The OpenAI key is only for the embeddings behind
  the semantic guard and cache (act 5). Without it they fail closed (every request
  gets a 500), so rehearse with `semantic.enabled: false` in `infra/tripnest.yaml`. From act 6: `TRIPNEST_KONNECT_METERING_TOKEN`.
- **Redis Stack** (data stack) for token budgets and the vector store; the **PII service** (this stack) for
  `ai-sanitizer`; **Keycloak** at `keycloak:8080/auth` for token validation; the **API gateway** at `kong:8000` for
  MCP tool calls.
- **Kong's default DNS caching** on the data plane. A failover retry can only use cached addresses, so the short DNS
  TTLs the API gateway uses would stop Auto from reaching the next model.

## Verified on the live AI Gateway (DeepSeek key only)

DeepSeek is now the only model in `infra/tripnest.yaml`, so failover has nowhere to go: the act 5 outage drill needs a
second model there. The checks below that mention Qwen or OpenAI ran when they were still listed.

- **Act 4**:
  - `/ai/models` lists Auto and the three models, cheapest first.
  - `auto` and `deepseek` answer through DeepSeek (`X-Kong-LLM-Model: deepseek/deepseek-chat`); `qwen` and `openai` reach their providers (they reject the placeholder keys).
  - No token gets a 401.
  - The CORS preflight passes for `http://localhost:8000`.
  - Nest works in the browser across origins.
- **Act 5**:
  - A jailbreak pattern gets a 400.
  - A passport number (`X1234567`) and an email reach the LLM as placeholders.
  - A traveler gets only the travelers budget (one `X-AI-RateLimit-*-policy-1` set).
  - With DeepSeek down (`simulate_outage=deepseek`, a refused connection), Auto moves on to Qwen, also right after a restart.
- **Act 6** (against a local stand-in for the ingest endpoint):
  - A traveler's chat is not metered.
  - A partner's is metered as `kong.llm_request` with subject `globetrotter-agency`.
  - The agent's LLM calls are metered with subject `tripnest-agent`.
- **Act 7**:
  - `/ai/v1/models` and a chat with the agent key work; a wrong key gets a 401.
  - `/mcp` without a token gets a 401 pointing to its protected resource metadata.
  - The Premium agent sees 9 tools, and `search_airports` returns real airports through the API gateway.
  - The Free partner sees 0 tools.

Found and fixed along the way:
- **Token budgets:** a fallback budget with no conditions matched everyone, capping travelers at 500 tokens.
- **Shared budgets:** an `ip` match counts the direct connection, so every caller behind Docker shared one budget.
- **Passport numbers:** the PII service's own detectors miss numbers like `X1234567`.
- **Outage drill:** an unresolvable host can't trigger failover, because DNS fails before the balancer retries.
- **Billing setup:** `consumer_claims` and `consumer_groups_claim` can't be combined.
- **Billing scopes:** `metering-and-billing` isn't allowed on consumer groups.
- **Agent billing:** the "consumer" subject lookup gives the consumer's UUID, not its `custom_id`.

## Still to verify

1. The semantic guard and cache, with a real OpenAI key. Also whether the semantic cache answers
   across model choices (its key ignores the model).
2. A real MCP client (Open WebUI) through `/mcp` OAuth and `/ai/v1`, booking a trip.
3. Usage events against the real Konnect Metering & Billing.
4. Each apply re-sends a few unchanged policies, because Konnect fills in defaults that Terraform doesn't set. It's
   harmless, but the plan is never empty.

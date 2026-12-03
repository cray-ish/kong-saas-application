# =======================================================================================
# Konnect: the TripNest AI Gateway, its trust with the local data plane, and the policies on from day one.
# A separate control plane from the API gateway (infra/api-gateway/kong): every LLM call and every MCP tool call
# goes through this one. Its data plane (infra/ai-gateway/compose.yml) connects as a hybrid node.
# =======================================================================================

resource "konnect_ai_gateway" "tripnest" {
  name            = var.gateway_name
  display_name    = "TripNest AI Gateway"
  description     = "TripNest demo: Nest's models, AI guardrails, the agent's LLM endpoint and the MCP server, configured with Terraform (infra/ai-gateway/kong)"
  deployment_type = "hybrid"
  labels          = { project = "tripnest", managed_by = "terraform" }
}

# The data plane proves who it is with the laptop's certificate (the same key pair as the API gateway's data plane).
# Only the public part is uploaded; the private key stays in infra/secrets.
resource "konnect_ai_gateway_data_plane_certificate" "laptop" {
  gateway_id = local.gw
  title      = "tripnest-laptop"
  cert       = try(file("${path.module}/${var.data_plane_cert_path}"), "")

  lifecycle {
    precondition {
      condition     = can(file("${path.module}/${var.data_plane_cert_path}"))
      error_message = "No data plane certificate at infra/secrets/konnect-dp.crt. Run: make konnect-cert"
    }
  }
}

# Secrets ({vault://tripnest/<name>}) come from the data plane's environment: TRIPNEST_<NAME>, from infra/.env.
resource "konnect_ai_gateway_vault" "env" {
  gateway_id = local.gw
  env = {
    name   = local.vault
    config = { prefix = "TRIPNEST_" }
  }
}

locals {
  gw    = konnect_ai_gateway.tripnest.id
  vault = "tripnest"

  # Feature switches, one per act. Acts are cumulative.
  on = {
    ai         = var.act >= 4
    governance = var.act >= 5
    semantic   = var.act >= 5 && local.ai.semantic.enabled # embeddings-based guard and cache (need the OpenAI key)
    billing    = var.act >= 6
    agents     = var.act >= 7
  }

  labels = { project = "tripnest", managed_by = "terraform" }

  secret = {
    embeddings_auth_header = "{vault://${local.vault}/openai-auth-header}"
    konnect_metering_token = "{vault://${local.vault}/konnect-metering-token}"
  }

  # ---- Identity: Keycloak, the same realm and token issuer as the API gateway ----
  keycloak_realm_path = "/realms/${var.keycloak_realm}"
  issuer_internal     = "${var.keycloak_internal_url}${local.keycloak_realm_path}"
  issuer_public       = "${var.public_url}/auth${local.keycloak_realm_path}"
  oidc_discovery      = "${local.issuer_internal}/.well-known/openid-configuration"

  redis = { host = var.redis.host, port = var.redis.port }
}

# ---- Observability, from the first request: metrics (AI tokens, cost, latency per model) and traces/logs ----------
resource "konnect_ai_gateway_policy" "prometheus" {
  gateway_id   = local.gw
  name         = "prometheus"
  display_name = "Prometheus metrics, including AI tokens and cost"
  type         = "prometheus"
  global       = true
  config = jsonencode({
    status_code_metrics = true
    latency_metrics     = true
    bandwidth_metrics   = true
    per_consumer        = true
    ai_metrics          = true
  })
  labels = local.labels
}

resource "konnect_ai_gateway_policy" "opentelemetry" {
  gateway_id   = local.gw
  name         = "opentelemetry"
  display_name = "Traces and logs to the OpenTelemetry Collector"
  type         = "opentelemetry"
  global       = true
  config = jsonencode({
    traces_endpoint = "${var.otel_endpoint}/v1/traces"
    logs_endpoint   = "${var.otel_endpoint}/v1/logs"
    access_logs     = { endpoint = "${var.otel_endpoint}/v1/logs" }
    sampling_rate   = 1
    resource_attributes = {
      "service.name"           = "kong-ai-gateway"
      "deployment.environment" = "demo"
    }
    propagation                      = { extract = ["w3c", "b3"], inject = ["w3c"], default_format = "w3c" }
    http_response_header_for_traceid = "X-Trace-Id"
  })
  labels = local.labels
}

# Who asked, and in which conversation, on each request's trace: user.id is the caller's Keycloak ID (X-Caller-Id, set
# by the login, so only on requests it let through), session.id is the Nest conversation (X-Conversation-Id, sent by
# the web app). Langfuse groups LLM calls by them (Users and Sessions); Jaeger shows them on Kong's request span.
# In the log phase on purpose: it runs for every request, including prompts a guardrail blocked before any LLM, and
# pre-function's log runs before the opentelemetry policy's, which sends the spans.
resource "konnect_ai_gateway_policy" "trace_caller" {
  gateway_id   = local.gw
  name         = "trace-caller"
  display_name = "Caller and conversation on the trace"
  type         = "pre-function"
  global       = true
  config = jsonencode({
    log = [<<-LUA
      local root = kong.tracing.get_root_span()
      if not root then return end
      local caller = kong.request.get_header("X-Caller-Id")
      if caller and kong.client.get_credential() then root:set_attribute("user.id", caller) end
      local conversation = kong.request.get_header("X-Conversation-Id")
      if conversation and #conversation <= 64 and conversation:match("^[%w%-]+$") then
        root:set_attribute("session.id", conversation)
      end
    LUA
    ]
  })
  labels = local.labels
}

# The web app is served by the API gateway, so Nest calls the AI Gateway from another origin: allow it, and let the
# page read what Kong says about each reply (model, cache, token budget).
resource "konnect_ai_gateway_policy" "cors" {
  gateway_id   = local.gw
  name         = "cors"
  display_name = "Browser access from the TripNest web app"
  type         = "cors"
  global       = true
  config = jsonencode({
    origins = var.web_origins
    methods = ["GET", "POST", "OPTIONS"]
    headers = ["Authorization", "Content-Type", "X-Conversation-Id"] # X-Conversation-Id: see trace_caller above
    # The token budget headers are numbered by the budget rule that matched: one per plan, plus the fallback (act 5).
    exposed_headers = concat(
      ["X-Kong-LLM-Model", "X-Cache-Status", "X-Trace-Id", "X-AI-RateLimit-Reset"],
      flatten([for i in range(1, length(local.plans) + 2) : [
        "X-AI-RateLimit-Limit-minute-policy-${i}", "X-AI-RateLimit-Remaining-minute-policy-${i}",
      ]]),
    )
    max_age = 600
  })
  labels = local.labels
}

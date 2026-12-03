# ---------------------------------------------------------------------------------------
# Demo progression (shared with the API gateway: make act N=… applies both)
# ---------------------------------------------------------------------------------------

variable "act" {
  description = <<-EOT
    How far the TripNest story has progressed. The AI Gateway exists from act 1 (so its data plane can connect), and
    gets its configuration from act 4:
      4 = We added AI        (Nest's models, model choice + Auto by cost, system prompt, model list)
      5 = AI goes wrong      (prompt guards, PII sanitizer, token budgets per plan, semantic cache, failover)
      6 = Getting paid       (LLM token usage metered to Konnect Metering & Billing per partner)
      7 = Agents             (MCP server over the REST APIs with OAuth, OpenAI-compatible endpoint for the agent)
  EOT
  type        = number
  default     = 1

  validation {
    condition     = contains([1, 2, 3, 4, 5, 6, 7], var.act)
    error_message = "act must be between 1 and 7."
  }
}

# ---------------------------------------------------------------------------------------
# Konnect
# ---------------------------------------------------------------------------------------

variable "konnect_region" {
  description = "Konnect region of the organization (sg = Singapore)."
  type        = string
  default     = "sg"
}

variable "konnect_token" {
  description = "Konnect personal access token (kpat_...). The Makefile passes KONNECT_TOKEN from infra/.env."
  type        = string
  sensitive   = true
}

variable "gateway_name" {
  description = "Name of the TripNest AI Gateway in Konnect (immutable once created)."
  type        = string
  default     = "tripnest-ai"
}

variable "data_plane_cert_path" {
  description = "Public certificate of the local data plane (make konnect-cert creates it; the same key pair as the API gateway)."
  type        = string
  default     = "../../secrets/konnect-dp.crt"
}

# ---------------------------------------------------------------------------------------
# Where things live
# ---------------------------------------------------------------------------------------

variable "public_url" {
  description = "Public base URL of the API gateway (web app, APIs, Keycloak at /auth). Token issuer and OAuth redirects use it."
  type        = string
  default     = "http://localhost:8000"
}

variable "public_ai_url" {
  description = "Public base URL of the AI Gateway (Nest, /ai/v1, /mcp). A second tunnel hostname on stage."
  type        = string
  default     = "http://localhost:8010"
}

variable "web_origins" {
  description = "Browser origins allowed to call the AI Gateway (CORS): the web app through Kong, directly, and in npm run dev."
  type        = list(string)
  default     = ["http://localhost:8000", "http://localhost:8080", "http://localhost:5173"]
}

variable "api_gateway_internal_url" {
  description = "The API gateway as the AI Gateway reaches it: MCP tools call the REST APIs through it, so API policies still apply."
  type        = string
  default     = "http://kong:8000"
}

variable "keycloak_internal_url" {
  description = "Keycloak as the AI Gateway reaches it (token validation, discovery)."
  type        = string
  default     = "http://keycloak:8080/auth"
}

variable "keycloak_realm" {
  type    = string
  default = "tripnest"
}

variable "redis" {
  description = "Redis Stack (data stack): token budget counters and the vector store for the semantic cache and guard."
  type        = object({ host = string, port = number })
  default     = { host = "redis", port = 6379 }
}

variable "pii_service" {
  description = "Kong AI PII anonymizer service used by ai-sanitizer."
  type        = object({ host = string, port = number })
  default     = { host = "pii-service", port = 8080 }
}

variable "otel_endpoint" {
  description = "OTLP/HTTP base URL of the OpenTelemetry Collector, which forwards traces to Jaeger and logs to Loki."
  type        = string
  default     = "http://otel-collector:4318"
}

variable "log_llm_payloads" {
  description = "Put each Nest conversation (prompt and answer) on its LLM span, so Langfuse shows it. The collector keeps it out of Jaeger and Loki. Off: Langfuse shows model, tokens, cost and latency only."
  type        = bool
  default     = true
}

# ---------------------------------------------------------------------------------------
# Identity (Keycloak)
# ---------------------------------------------------------------------------------------

variable "identity_claims" {
  description = "Token claims: groups (plans → consumer groups), the client ID (billed partners → consumers) and the caller (own token budget)."
  type        = object({ groups = string, client_id = string, caller = string })
  default     = { groups = "groups", client_id = "azp", caller = "sub" }
}

# ---------------------------------------------------------------------------------------
# Models (act 4)
# ---------------------------------------------------------------------------------------

# ---------------------------------------------------------------------------------------
# AI goes wrong (act 5)
# ---------------------------------------------------------------------------------------

variable "simulate_outage" {
  description = "Act 5 outage drill: the key of a model in tripnest.yaml whose provider becomes unreachable (\"\" = none). Auto fails over to the next cheapest."
  type        = string
  default     = ""
}

# ---------------------------------------------------------------------------------------
# Getting paid (act 6)
# ---------------------------------------------------------------------------------------

# ---------------------------------------------------------------------------------------
# Agents (act 7)
# ---------------------------------------------------------------------------------------

variable "mcp_client_api_key" {
  description = "API key the MCP client app sends (Authorization: Bearer <key>) for its LLM calls on /ai/v1. Required from act 7."
  type        = string
  default     = null
  sensitive   = true
}


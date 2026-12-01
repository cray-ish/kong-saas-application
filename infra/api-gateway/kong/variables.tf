# ---------------------------------------------------------------------------------------
# Demo progression
# ---------------------------------------------------------------------------------------

variable "act" {
  description = <<-EOT
    How far the TripNest story has progressed. Each act adds Kong features on top of the previous ones:
      1 = Launch day         (routing, load balancing, vault, metrics, tracing)
      2 = We went viral      (rate limiting, caching, health checks, canary, bot detection)
      3 = Identity & partners (Keycloak OIDC, ACL, plan tiers, OAS validation, protected Swagger)
      4 = We added AI        (nothing here: Nest's LLM traffic is on the AI Gateway, infra/ai-gateway/kong)
      5 = AI goes wrong      (nothing here: AI Gateway)
      6 = Getting paid       (API usage metering to Konnect Metering & Billing, partners as billed consumers)
      7 = Agents             (nothing new here: the AI Gateway's MCP tools call these APIs, through this gateway)
  EOT
  type        = number
  default     = 1

  validation {
    condition     = contains([1, 2, 3, 4, 5, 6, 7], var.act)
    error_message = "act must be a whole number from 1 to 7."
  }
}

# ---------------------------------------------------------------------------------------
# Konnect (control plane)
# ---------------------------------------------------------------------------------------

variable "konnect_region" {
  description = "Konnect region of your organization (as in cloud.konghq.com/<region>/...): us, eu, au, me, in, sg."
  type        = string
  default     = "sg"
}

variable "konnect_token" {
  description = "Konnect personal access token (kpat_...). The Makefile passes KONNECT_TOKEN from infra/.env."
  type        = string
  default     = null
  sensitive   = true
}

variable "control_plane_name" {
  description = "Name of the TripNest control plane in Konnect."
  type        = string
  default     = "tripnest"
}

variable "data_plane_cert_path" {
  description = "Public certificate of the local data plane (make konnect-cert creates it; the key never leaves the laptop)."
  type        = string
  default     = "../../secrets/konnect-dp.crt"
}

# ---------------------------------------------------------------------------------------
# Where things live
# ---------------------------------------------------------------------------------------

variable "public_url" {
  description = "Public base URL of the gateway (the tunnel URL on stage). Used for OAuth redirects, token issuers and the MCP resource id."
  type        = string
  default     = "http://localhost:8000"

  validation {
    condition     = can(regex("^https?://[^/]+$", var.public_url))
    error_message = "public_url must be a scheme and host with no trailing slash, e.g. https://tripnest.ngrok.app"
  }
}

variable "flights_targets" {
  description = "host:port of every flights-svc replica (load balanced)."
  type        = list(string)
  default     = ["flights-svc-1:8000", "flights-svc-2:8000"]
}

variable "flights_v2_targets" {
  description = "host:port of the flights-svc v2 replicas that receive canary traffic (act 2). If none are healthy, canary traffic falls back to v1."
  type        = list(string)
  default     = ["flights-svc-v2:8000"]
}

# hotels-svc and bookings-svc addresses live in apiops/<api>.patch.yaml, next to the specs they're generated from.

variable "web_url" {
  type    = string
  default = "http://web:8080"
}

variable "developers_url" {
  description = "The Swagger UI developer portal (static site)."
  type        = string
  default     = "http://developers:8080"
}

variable "keycloak_internal_url" {
  description = "Keycloak as Kong reaches it on the internal network (served under /auth)."
  type        = string
  default     = "http://keycloak:8080/auth"
}

variable "keycloak_realm" {
  type    = string
  default = "tripnest"
}

variable "redis" {
  description = "Redis Stack (data stack): rate-limit counters shared by the data plane's workers."
  type        = object({ host = string, port = number })
  default     = { host = "redis", port = 6379 }
}

variable "otel_endpoint" {
  description = "OTLP/HTTP base URL of the OpenTelemetry Collector, which forwards traces to Jaeger and logs to Loki."
  type        = string
  default     = "http://otel-collector:4318"
}

# ---------------------------------------------------------------------------------------
# Identity (Keycloak → Kong → services)
# ---------------------------------------------------------------------------------------

variable "identity_claims" {
  description = <<-EOT
    Token claims Kong forwards to the services as identity headers.
    user_id must be a claim that only end-user (traveler) tokens carry: Keycloak service-account tokens also have a
    `sub`, and the services treat X-User-Id as "a traveler". The realm must emit `traveler_id` from a user attribute
    mapper on the web client, and `groups` as a flat list of group names (Group Membership mapper, full path off).
  EOT
  type = object({
    user_id   = string
    email     = string
    client_id = string
    groups    = string
  })
  default = {
    user_id   = "traveler_id"
    email     = "email"
    client_id = "azp"
    groups    = "groups"
  }
}

variable "developers_client_id" {
  description = "Confidential Keycloak client the developer portal logs in with. Its secret comes from the Kong vault (TRIPNEST_DEVELOPERS_CLIENT_SECRET)."
  type        = string
  default     = "developer-portal"
}

# ---------------------------------------------------------------------------------------
# Plans and limits
# ---------------------------------------------------------------------------------------

# ---------------------------------------------------------------------------------------
# AI Gateway
# ---------------------------------------------------------------------------------------

# ---------------------------------------------------------------------------------------
# Getting paid (act 6): Konnect Metering & Billing
# ---------------------------------------------------------------------------------------

# ---------------------------------------------------------------------------------------
# Agents (act 7)
# ---------------------------------------------------------------------------------------


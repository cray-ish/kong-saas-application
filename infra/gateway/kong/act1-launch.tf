# =======================================================================================
# Act 1: Launch day
# "Every team is rebuilding the same plumbing."
# One front door for every service, defined as code. Secrets come from a vault, and metrics + traces are on from day one.
# =======================================================================================

# ---- Secrets: env vault. {vault://tripnest/openai-auth-header} reads TRIPNEST_OPENAI_AUTH_HEADER from Kong's environment.
resource "konnect_gateway_vault" "env" {
  control_plane_id = local.cp_id
  name             = "env"
  prefix           = local.vault_prefix
  description      = "TripNest secrets from the Kong container environment"
  config           = jsonencode({ prefix = "TRIPNEST_", base64_decode = false }) # base64_decode: Konnect default, avoids drift
  tags             = local.tags
}

# ---- Flights: two replicas behind one upstream ----------------------------------------
resource "konnect_gateway_upstream" "flights" {
  control_plane_id = local.cp_id
  name             = "flights-upstream"
  algorithm        = "round-robin"
  tags             = local.tags

  # Health checks exist from day one but only probe from act 2 (interval 0 = off).
  healthchecks = {
    active = {
      type        = "http"
      http_path   = "/health"
      timeout     = 1
      concurrency = 10
      healthy = {
        interval      = local.on.traffic ? 2 : 0
        successes     = 1
        http_statuses = [200]
      }
      unhealthy = {
        interval      = local.on.traffic ? 2 : 0
        http_failures = 2
        tcp_failures  = 1
        timeouts      = 2
        http_statuses = [500, 502, 503, 504]
      }
    }
    passive = {
      type = "http"
      unhealthy = {
        http_failures = local.on.traffic ? 3 : 0
        tcp_failures  = local.on.traffic ? 2 : 0
        timeouts      = local.on.traffic ? 3 : 0
        http_statuses = [500, 502, 503, 504]
      }
    }
  }
}

resource "konnect_gateway_target" "flights" {
  for_each         = toset(var.flights_targets)
  control_plane_id = local.cp_id
  upstream_id      = konnect_gateway_upstream.flights.id
  target           = each.value
  weight           = 100
  tags             = local.tags

  lifecycle {
    # When the upstream changes (health checks switch on in act 2) the provider reports its id as "known after
    # apply", which would REPLACE these targets, leaving flights with no backends for a moment mid-demo. The
    # upstream itself is never replaced, so its id never really changes.
    ignore_changes = [upstream_id]
  }
}

# ---- The APIs: generated from each team's OpenAPI spec --------------------------------
# openapi.generated.tf holds the flights, hotels and bookings services and one route per operation
# (make kong-generate: deck file openapi2kong → deck file kong2tf). The flights service points at the upstream above.
# Plugins in later acts attach to those generated services, so every operation is covered automatically.

# ---- The web app (not an API, so written by hand) -------------------------------------
resource "konnect_gateway_service" "web" {
  control_plane_id = local.cp_id
  name             = "web"
  protocol         = local.svc.web.protocol
  host             = local.svc.web.host
  port             = local.svc.web.port
  path             = local.svc.web.path
  tags             = local.tags
}

# Catch-all prefix route. The generated API routes are regex routes with methods, which Kong evaluates first.
resource "konnect_gateway_route" "web" {
  control_plane_id = local.cp_id
  name             = "web"
  paths            = ["/"]
  methods          = ["GET", "HEAD"]
  strip_path       = false
  protocols        = ["http", "https"]
  service          = { id = konnect_gateway_service.web.id }
  tags             = local.tags
}

# ---- Keycloak, served through the gateway at /auth -------------------------------------
# On from act 1: travelers sign in from the start. Until act 3 nothing *checks* their tokens, which is the point.
resource "konnect_gateway_service" "keycloak" {
  control_plane_id = local.cp_id
  name             = "keycloak"
  protocol         = local.svc.keycloak.protocol
  host             = local.svc.keycloak.host
  port             = local.svc.keycloak.port
  path             = local.svc.keycloak.path
  tags             = local.tags
}

resource "konnect_gateway_route" "keycloak" {
  control_plane_id = local.cp_id
  name             = "keycloak"
  paths            = ["/auth"]
  strip_path       = true
  preserve_host    = true
  protocols        = ["http", "https"]
  service          = { id = konnect_gateway_service.keycloak.id }
  tags             = local.tags
}

# ---- Observability: on for every route from day one -----------------------------------
resource "konnect_gateway_plugin_prometheus" "global" {
  control_plane_id = local.cp_id
  config = {
    status_code_metrics     = true
    latency_metrics         = true
    bandwidth_metrics       = true
    upstream_health_metrics = true
    per_consumer            = true
    ai_metrics              = true
    wasm_metrics            = false # Konnect's default, stated to avoid drift
  }
  tags = local.tags
}

# Spans for every request, plus logs: one access-log record per request (route, service, status, latencies) and Kong's
# own error/warning logs, each with the request's trace ID. All go to the OpenTelemetry Collector → Jaeger and Loki,
# where they join the services' spans and logs. Kong also needs KONG_TRACING_INSTRUMENTATIONS=all and
# KONG_TRACING_SAMPLING_RATE=1.0.
resource "konnect_gateway_plugin_opentelemetry" "global" {
  control_plane_id = local.cp_id
  config = {
    traces_endpoint = "${var.otel_endpoint}/v1/traces"
    logs_endpoint   = "${var.otel_endpoint}/v1/logs"
    access_logs     = { endpoint = "${var.otel_endpoint}/v1/logs" }
    sampling_rate   = 1
    resource_attributes = {
      "service.name"           = "kong-gateway"
      "deployment.environment" = "demo"
    }
    propagation = {
      extract        = ["w3c", "b3"]
      inject         = ["w3c"]
      default_format = "w3c"
    }
    http_response_header_for_traceid = "X-Trace-Id"
  }
  tags = local.tags
}

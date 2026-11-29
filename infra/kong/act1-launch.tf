# =======================================================================================
# Act 1: Launch day
# "Every team is rebuilding the same plumbing."
# One front door for every service, defined as code. Secrets come from a vault, and metrics + traces are on from day one.
# =======================================================================================

# ---- Secrets: env vault. {vault://tripnest/openai-auth-header} reads TRIPNEST_OPENAI_AUTH_HEADER from Kong's environment.
resource "kong-gateway_vault" "env" {
  name        = "env"
  prefix      = local.vault_prefix
  description = "TripNest secrets from the Kong container environment"
  config      = jsonencode({ prefix = "TRIPNEST_" })
  tags        = local.tags
}

# ---- Flights: two replicas behind one upstream ----------------------------------------
resource "kong-gateway_upstream" "flights" {
  name      = "flights-upstream"
  algorithm = "round-robin"
  tags      = local.tags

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

resource "kong-gateway_target" "flights" {
  for_each    = toset(var.flights_targets)
  upstream_id = kong-gateway_upstream.flights.id
  target      = each.value
  weight      = 100
  tags        = local.tags
}

# ---- The APIs: generated from each team's OpenAPI spec --------------------------------
# openapi.generated.tf holds the flights, hotels and bookings services and one route per operation
# (make kong-generate: deck file openapi2kong → deck file kong2tf). The flights service points at the upstream above.
# Plugins in later acts attach to those generated services, so every operation is covered automatically.

# ---- The web app (not an API, so written by hand) -------------------------------------
resource "kong-gateway_service" "web" {
  name     = "web"
  protocol = local.svc.web.protocol
  host     = local.svc.web.host
  port     = local.svc.web.port
  path     = local.svc.web.path
  tags     = local.tags
}

# Catch-all prefix route. The generated API routes are regex routes with methods, which Kong evaluates first.
resource "kong-gateway_route" "web" {
  name       = "web"
  paths      = ["/"]
  methods    = ["GET", "HEAD"]
  strip_path = false
  protocols  = ["http", "https"]
  service    = { id = kong-gateway_service.web.id }
  tags       = local.tags
}

# ---- Observability: on for every route from day one -----------------------------------
resource "kong-gateway_plugin_prometheus" "global" {
  config = {
    status_code_metrics     = true
    latency_metrics         = true
    bandwidth_metrics       = true
    upstream_health_metrics = true
    per_consumer            = true
    ai_metrics              = true
  }
  tags = local.tags
}

# Spans for every request. Kong also needs KONG_TRACING_INSTRUMENTATIONS=all and KONG_TRACING_SAMPLING_RATE=1.0.
resource "kong-gateway_plugin_opentelemetry" "global" {
  config = {
    traces_endpoint = var.otel_traces_endpoint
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

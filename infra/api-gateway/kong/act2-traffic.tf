# =======================================================================================
# Act 2: We went viral
# "A bot is scraping our prices, flights-svc is melting, and we need to ship flights v2 safely."
# Health checks switch on in act1-launch.tf (upstream "flights").
# =======================================================================================

# Plugins attach to the services generated from the OpenAPI specs, so they cover every operation, including
# operations a team adds later.
locals {
  search_services = {
    flights = konnect_gateway_service.flights.id
    hotels  = konnect_gateway_service.hotels.id
  }
}

# ---- Block known scrapers before they cost us anything --------------------------------
resource "konnect_gateway_plugin_bot_detection" "search" {
  for_each = local.on.traffic ? local.search_services : {}

  control_plane_id = local.cp_id
  service          = { id = each.value }
  config           = { deny = local.api.blocked_user_agents }
  tags             = local.tags
}

# ---- Per-IP limit for everyone without a token (plans take over in act 3) -------------
resource "konnect_gateway_plugin_rate_limiting_advanced" "search_anonymous" {
  for_each = local.on.traffic ? local.search_services : {}

  control_plane_id = local.cp_id
  service          = { id = each.value }
  config = {
    limit               = [local.api.anonymous_requests_per_minute]
    window_size         = [60]
    window_type         = "sliding"
    identifier          = "ip"
    namespace           = "anonymous-${each.key}"
    strategy            = "redis"
    sync_rate           = 0
    redis               = local.redis
    hide_client_headers = false
    error_message       = "Slow down: anonymous search is limited to ${local.api.anonymous_requests_per_minute} requests per minute. Sign in or get a partner plan for more."
  }
  tags = local.tags
}

# ---- Cache flight search: same route + date + filters = same answer for 60 s ----------
resource "konnect_gateway_plugin_proxy_cache_advanced" "flights" {
  count = local.on.traffic ? 1 : 0

  control_plane_id = local.cp_id
  service          = { id = konnect_gateway_service.flights.id }
  config = {
    strategy       = "memory"
    cache_ttl      = local.api.search_cache_ttl_seconds
    request_method = ["GET", "HEAD"]
    response_code  = [200]
    content_type   = ["application/json"]
    response_headers = {
      age            = true
      x_cache_status = true
      x_cache_key    = false
    }
  }
  tags = local.tags

  lifecycle {
    # Konnect fills in defaults for the storage backends we don't configure; don't fight them on every apply.
    ignore_changes = [config.memory, config.redis]
  }
}

# ---- Canary: send a slice of flight traffic to v2 -------------------------------------
resource "konnect_gateway_upstream" "flights_v2" {
  count = local.on.traffic ? 1 : 0

  control_plane_id = local.cp_id
  name             = "flights-v2-upstream"
  algorithm        = "round-robin"
  tags             = local.tags

  # Canary fallback needs health information: if v2 is down, its share goes back to v1.
  healthchecks = {
    active = {
      type        = "http"
      http_path   = "/health"
      timeout     = 1
      concurrency = 10
      healthy     = { interval = 2, successes = 1, http_statuses = [200] }
      unhealthy   = { interval = 2, http_failures = 2, tcp_failures = 1, timeouts = 2, http_statuses = [500, 502, 503, 504] }
    }
  }
}

resource "konnect_gateway_target" "flights_v2" {
  for_each = local.on.traffic ? toset(var.flights_v2_targets) : toset([])

  control_plane_id = local.cp_id
  upstream_id      = konnect_gateway_upstream.flights_v2[0].id
  target           = each.value
  weight           = 100
  tags             = local.tags
}

resource "konnect_gateway_plugin_canary" "flights_v2" {
  count = local.on.traffic ? 1 : 0

  control_plane_id = local.cp_id
  service          = { id = konnect_gateway_service.flights.id }
  config = {
    upstream_host     = konnect_gateway_upstream.flights_v2[0].name
    percentage        = local.api.canary_percentage
    hash              = "none" # every request rolls the dice, so the split is visible in a quick loop
    upstream_fallback = true
  }
  tags = local.tags
}

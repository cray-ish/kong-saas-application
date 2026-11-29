# =======================================================================================
# Act 3: Identity & partners
# CISO: "Bookings is wide open: anyone can send X-User-Id and read someone else's trips!"
# BizDev: "Agencies want API access, on a Free and a Premium plan."
#
# Keycloak is the source of truth: plan = Keycloak group = Kong consumer group.
# Moving a partner between groups in Keycloak changes their limits with no gateway change.
# =======================================================================================

# ---- Plans -----------------------------------------------------------------------------
resource "konnect_gateway_consumer_group" "tier" {
  for_each = local.on.identity ? var.tiers : {}

  control_plane_id = local.cp_id
  name             = each.key
  tags             = local.tags
}

# Callers without a token still browse flights and hotels, as this consumer.
resource "konnect_gateway_consumer" "anonymous" {
  count = local.on.identity ? 1 : 0

  control_plane_id = local.cp_id
  username         = "anonymous"
  tags             = local.tags
}

# ---- Never trust identity headers from outside ----------------------------------------
# Runs before openid-connect, so clients cannot forge X-User-Id and friends; only Kong sets them, from the token.
resource "konnect_gateway_plugin_request_transformer" "strip_identity_headers" {
  count = local.on.identity ? 1 : 0

  control_plane_id = local.cp_id
  config = {
    remove = { headers = local.identity_header_names }
  }
  ordering = {
    before = { access = ["openid-connect"] }
  }
  tags = local.tags
}

# ---- Token validation on the APIs (bearer JWTs from Keycloak) -------------------------
locals {
  # Shared by the API services below and the AI chat route (act4-ai.tf).
  oidc_bearer = {
    issuer                  = local.oidc_discovery
    issuers_allowed         = [local.issuer_public, local.issuer_internal]
    auth_methods            = ["bearer"]
    bearer_token_param_type = ["header"]
    hide_credentials        = true

    # Plan → consumer group (rate limits, AI token budgets); groups → ACL.
    consumer_groups_claim      = [var.identity_claims.groups]
    consumer_groups_optional   = true
    authenticated_groups_claim = [var.identity_claims.groups]

    # Identity the services trust (see apps/backend/common/tripnest_common/identity.py).
    upstream_headers_claims = local.identity_header_claims
    upstream_headers_names  = local.identity_header_names

    # Act 6: billed clients (partners, the agent) map to their Kong consumer so usage is metered per customer.
    # Everyone else (travelers) carries on without a consumer.
    consumer_claims   = local.on.billing ? [[var.identity_claims.client_id]] : null
    consumer_by       = local.on.billing ? ["username"] : null
    consumer_optional = local.on.billing ? true : null
  }

  # The generated API services, so every operation is covered. Search stays open to anonymous callers.
  oidc_bearer_services = local.on.identity ? {
    flights  = { id = konnect_gateway_service.flights.id, anonymous = true }
    hotels   = { id = konnect_gateway_service.hotels.id, anonymous = true }
    bookings = { id = konnect_gateway_service.bookings.id, anonymous = false }
  } : {}
}

resource "konnect_gateway_plugin_openid_connect" "bearer" {
  for_each = local.oidc_bearer_services

  control_plane_id = local.cp_id
  service          = { id = each.value.id }
  config = merge(local.oidc_bearer, {
    anonymous = each.value.anonymous ? konnect_gateway_consumer.anonymous[0].id : null
  })
  tags = local.tags
}

# ---- Who may book: travelers and Premium partners -------------------------------------
resource "konnect_gateway_plugin_acl" "bookings" {
  count = local.on.identity ? 1 : 0

  control_plane_id = local.cp_id
  service          = { id = konnect_gateway_service.bookings.id }
  config = {
    allow                           = ["travelers", "partner-premium"]
    always_use_authenticated_groups = true
    hide_groups_header              = true
  }
  tags = local.tags
}

# ---- Plan limits on search (override the anonymous per-IP limit) ----------------------
resource "konnect_gateway_plugin_rate_limiting_advanced" "search_tier" {
  for_each = local.on.identity ? {
    for pair in setproduct(keys(local.search_services), keys(var.tiers)) : "${pair[0]}/${pair[1]}" => {
      service = local.search_services[pair[0]]
      tier    = pair[1]
    }
  } : {}

  control_plane_id = local.cp_id
  service          = { id = each.value.service }
  consumer_group   = { id = konnect_gateway_consumer_group.tier[each.value.tier].id }
  config = {
    limit               = [var.tiers[each.value.tier].requests_per_minute]
    window_size         = [60]
    window_type         = "sliding"
    identifier          = "ip"
    namespace           = replace(each.key, "/", "-")
    strategy            = "redis"
    sync_rate           = 0
    redis               = local.redis
    hide_client_headers = false
    error_message       = "Your ${each.value.tier} plan allows ${var.tiers[each.value.tier].requests_per_minute} searches per minute."
  }
  tags = local.tags
}

# ---- Reject bad bookings at the edge, against the service's own OpenAPI spec ----------
resource "konnect_gateway_plugin_oas_validation" "bookings" {
  count = local.on.identity ? 1 : 0

  control_plane_id = local.cp_id
  service          = { id = konnect_gateway_service.bookings.id }
  config = {
    api_spec                       = file("${path.module}/specs/bookings.json") # the same spec the routes are generated from
    validate_request_body          = true
    validate_request_query_params  = true
    validate_request_uri_params    = true
    validate_request_header_params = false # identity headers are set by Kong, not part of the public contract
    header_parameter_check         = false
    query_parameter_check          = false
    validate_response_body         = false
    verbose_response               = true
  }
  tags = local.tags
}

# ---- Developer portal: Swagger UI behind a Keycloak login ----------------------------
resource "konnect_gateway_service" "developers" {
  count = local.on.identity ? 1 : 0

  control_plane_id = local.cp_id
  name             = "developers"
  protocol         = local.svc.developers.protocol
  host             = local.svc.developers.host
  port             = local.svc.developers.port
  path             = local.svc.developers.path
  tags             = local.tags
}

locals {
  # Which groups may open each part of the portal. Free partners can't even see the Bookings API.
  developer_routes = local.on.identity ? {
    portal = {
      paths   = ["/developers"]
      allow   = concat(local.partner_groups, ["admins"])
      methods = ["GET", "POST"] # POST: logout + OIDC form_post callback
    }
    "specs-partner" = {
      paths   = ["/developers/specs/flights.json", "/developers/specs/hotels.json"]
      allow   = concat(local.partner_groups, ["admins"])
      methods = ["GET"]
    }
    "specs-premium" = {
      paths   = ["/developers/specs/bookings.json"]
      allow   = ["partner-premium", "admins"]
      methods = ["GET"]
    }
  } : {}
}

resource "konnect_gateway_route" "developers" {
  for_each = local.developer_routes

  control_plane_id = local.cp_id
  name             = "developers-${each.key}"
  paths            = each.value.paths
  methods          = each.value.methods
  strip_path       = false
  protocols        = ["http", "https"]
  service          = { id = konnect_gateway_service.developers[0].id }
  tags             = local.tags
}

resource "konnect_gateway_plugin_openid_connect" "developers" {
  for_each = local.developer_routes

  control_plane_id = local.cp_id
  route            = { id = konnect_gateway_route.developers[each.key].id }
  config = {
    issuer          = local.oidc_discovery
    issuers_allowed = [local.issuer_public, local.issuer_internal]
    client_id       = [var.developers_client_id]
    client_secret   = [local.secret.developers_client_secret]
    scopes          = ["openid", "profile", "email"]

    # The portal page logs the developer in; the spec files only accept the resulting session.
    auth_methods  = each.key == "portal" ? ["authorization_code", "session"] : ["session"]
    redirect_uri  = ["${var.public_url}/developers"]
    login_action  = "upstream"
    response_mode = "query"

    session_secret           = local.secret.session_secret
    session_cookie_name      = "tripnest_dev_session"
    session_cookie_path      = "/developers"
    session_cookie_secure    = local.https
    session_cookie_same_site = "Lax"

    logout_uri_suffix   = "/developers/logout"
    logout_methods      = ["GET", "POST"]
    logout_redirect_uri = [var.public_url]

    authenticated_groups_claim = [var.identity_claims.groups]
    hide_credentials           = true
  }
  tags = local.tags
}

resource "konnect_gateway_plugin_acl" "developers" {
  for_each = local.developer_routes

  control_plane_id = local.cp_id
  route            = { id = konnect_gateway_route.developers[each.key].id }
  config = {
    allow                           = each.value.allow
    always_use_authenticated_groups = true
    hide_groups_header              = true
  }
  tags = local.tags
}

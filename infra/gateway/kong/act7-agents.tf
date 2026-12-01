# =======================================================================================
# Act 7 (finale): Agents
# CEO: "Can AI agents book trips through us?"
# The REST APIs become MCP tools, with no new service code. The agent's tool calls ("hands") go through /mcp
# with Keycloak OAuth; its LLM calls ("brain") go through /ai/v1. Kong governs both, and meters both (act 6).
# =======================================================================================

locals {
  mcp_tag = "tripnest-mcp"

  # OpenAPI parameter objects. Mirrors apps/backend/*/app/api/routes/public.py.
  p = {
    origin         = { name = "origin", in = "query", required = true, description = "Origin airport IATA code, e.g. DXB", schema = { type = "string", pattern = "^[A-Za-z]{3}$" } }
    destination    = { name = "destination", in = "query", required = true, description = "Destination airport IATA code, e.g. LHR", schema = { type = "string", pattern = "^[A-Za-z]{3}$" } }
    date           = { name = "date", in = "query", required = true, description = "Departure date (YYYY-MM-DD), in the origin's local time", schema = { type = "string", format = "date" } }
    passengers     = { name = "passengers", in = "query", required = false, description = "Number of passengers (1-9)", schema = { type = "integer", minimum = 1, maximum = 9, default = 1 } }
    fare_class     = { name = "fare_class", in = "query", required = false, description = "Only flights with seats in this fare class: ECONOMY, PREMIUM_ECONOMY or BUSINESS", schema = { type = "string", enum = ["ECONOMY", "PREMIUM_ECONOMY", "BUSINESS"] } }
    flight_sort    = { name = "sort", in = "query", required = false, description = "Sort order: price, departure or duration", schema = { type = "string", enum = ["price", "departure", "duration"] } }
    limit          = { name = "limit", in = "query", required = false, description = "Max results (1-50)", schema = { type = "integer", minimum = 1, maximum = 50, default = 10 } }
    flight_id      = { name = "flight_id", in = "path", required = true, description = "`id` from search_flights", schema = { type = "integer", minimum = 1 } }
    q              = { name = "q", in = "query", required = true, description = "IATA code, city or airport name", schema = { type = "string", minLength = 1, maxLength = 64 } }
    city           = { name = "city", in = "query", required = true, description = "City name, e.g. Tokyo", schema = { type = "string", minLength = 2, maxLength = 64 } }
    checkin        = { name = "checkin", in = "query", required = true, description = "Check-in date (YYYY-MM-DD)", schema = { type = "string", format = "date" } }
    checkout       = { name = "checkout", in = "query", required = true, description = "Check-out date (YYYY-MM-DD)", schema = { type = "string", format = "date" } }
    checkin_opt    = { name = "checkin", in = "query", required = false, description = "With checkout: include room prices for this stay", schema = { type = "string", format = "date" } }
    checkout_opt   = { name = "checkout", in = "query", required = false, description = "With checkin: include room prices for this stay", schema = { type = "string", format = "date" } }
    guests         = { name = "guests", in = "query", required = false, description = "Number of guests (1-20)", schema = { type = "integer", minimum = 1, maximum = 20, default = 2 } }
    rooms          = { name = "rooms", in = "query", required = false, description = "Number of rooms (1-5)", schema = { type = "integer", minimum = 1, maximum = 5, default = 1 } }
    min_stars      = { name = "min_stars", in = "query", required = false, description = "Minimum hotel star rating (1-5)", schema = { type = "integer", minimum = 1, maximum = 5 } }
    hotel_id       = { name = "hotel_id", in = "path", required = true, description = "`id` from search_hotels", schema = { type = "integer", minimum = 1 } }
    reference      = { name = "reference", in = "path", required = true, description = "6-character booking reference, e.g. K7QX2M", schema = { type = "string", pattern = "^[A-Za-z0-9]{6}$" } }
    booking_status = { name = "status", in = "query", required = false, description = "Only bookings with this status: PENDING, CONFIRMED, FAILED or CANCELLED", schema = { type = "string", enum = ["PENDING", "CONFIRMED", "FAILED", "CANCELLED"] } }
  }

  # Inline JSON Schema for POST /api/bookings ($ref is not supported by the plugin).
  booking_request_body = jsonencode({
    required = true
    content = {
      "application/json" = {
        schema = {
          type     = "object"
          required = ["passengers", "payment_token"]
          properties = {
            flight = {
              type        = "object"
              description = "The flight to book (from search_flights). Book a flight, a hotel, or both."
              required    = ["flight_id", "fare_class"]
              properties = {
                flight_id  = { type = "integer", minimum = 1 }
                fare_class = { type = "string", enum = ["ECONOMY", "PREMIUM_ECONOMY", "BUSINESS"] }
              }
            }
            hotel = {
              type        = "object"
              description = "The hotel room to book (room_type_id from search_hotels rooms[])."
              required    = ["room_type_id", "checkin", "checkout"]
              properties = {
                room_type_id = { type = "integer", minimum = 1 }
                checkin      = { type = "string", format = "date" }
                checkout     = { type = "string", format = "date" }
                rooms        = { type = "integer", minimum = 1, maximum = 5, default = 1 }
              }
            }
            passengers = {
              type     = "array"
              minItems = 1
              maxItems = 9
              items = {
                type     = "object"
                required = ["first_name", "last_name", "date_of_birth", "nationality", "passport_number"]
                properties = {
                  first_name      = { type = "string", minLength = 1, maxLength = 64 }
                  last_name       = { type = "string", minLength = 1, maxLength = 64 }
                  date_of_birth   = { type = "string", format = "date" }
                  nationality     = { type = "string", pattern = "^[A-Z]{2}$", description = "ISO 3166-1 alpha-2 country code" }
                  passport_number = { type = "string", pattern = "^[A-Z0-9]{6,12}$" }
                }
              }
            }
            contact_email = { type = "string", description = "Defaults to the signed-in user's email" }
            payment_token = { type = "string", description = "Payment token. Test tokens: tok_visa, tok_mastercard (succeed); tok_declined (fails)." }
          }
        }
      }
    }
  })

  read_only   = { read_only_hint = true, destructive_hint = false, idempotent_hint = true, open_world_hint = false }
  write       = { read_only_hint = false, destructive_hint = false, idempotent_hint = false, open_world_hint = false }
  destructive = { read_only_hint = false, destructive_hint = true, idempotent_hint = true, open_world_hint = false }

  # Every operation in the specs: operationId => { method, path }. Tools take their method and path from here,
  # so a tool can't drift from the API it calls.
  spec_operations = merge(flatten([
    for api in ["flights", "hotels", "bookings"] : [
      for route_path, ops in jsondecode(file("${path.module}/specs/${api}.json")).paths : {
        for method, op in ops : op.operationId => { method = upper(method), path = route_path }
      }
    ]
  ])...)

  # One MCP tool per OpenAPI operation, named after its operationId and attached to the route generated for that
  # same operation (openapi.generated.tf). The tool runs through that route's plugins: auth, limits, validation.
  mcp_tools = {
    search_flights  = { route = konnect_gateway_route.flights_search_flights.id, hints = local.read_only, body = null, params = ["origin", "destination", "date", "passengers", "fare_class", "flight_sort", "limit"], description = "Search one-way flights on a route and date that have seats for every passenger. Returns prices per fare class." }
    get_flight      = { route = konnect_gateway_route.flights_get_flight.id, hints = local.read_only, body = null, params = ["flight_id"], description = "Get one flight with its fares and seat availability." }
    search_airports = { route = konnect_gateway_route.flights_search_airports.id, hints = local.read_only, body = null, params = ["q", "limit"], description = "Find airports by IATA code, city or name. Use it to turn a city into an IATA code." }
    search_hotels   = { route = konnect_gateway_route.hotels_search_hotels.id, hints = local.read_only, body = null, params = ["city", "checkin", "checkout", "guests", "rooms", "min_stars", "limit"], description = "Search hotels in a city with rooms free for every night of the stay. Returns room types with prices." }
    get_hotel       = { route = konnect_gateway_route.hotels_get_hotel.id, hints = local.read_only, body = null, params = ["hotel_id", "checkin_opt", "checkout_opt", "guests", "rooms"], description = "Get one hotel; with checkin and checkout, include room prices for that stay." }
    create_booking  = { route = konnect_gateway_route.bookings_create_booking.id, hints = local.write, body = local.booking_request_body, params = [], description = "Book a flight, a hotel stay, or both, in one payment. Seats and rooms are reserved, the card is charged and the booking confirmed; if any step fails nothing is reserved or charged. Always confirm the trip and price with the user first." }
    list_bookings   = { route = konnect_gateway_route.bookings_list_bookings.id, hints = local.read_only, body = null, params = ["booking_status", "limit"], description = "List the caller's bookings, newest first." }
    get_booking     = { route = konnect_gateway_route.bookings_get_booking.id, hints = local.read_only, body = null, params = ["reference"], description = "Get one of the caller's bookings by reference." }
    cancel_booking  = { route = konnect_gateway_route.bookings_cancel_booking.id, hints = local.destructive, body = null, params = ["reference"], description = "Cancel a booking: releases seats and rooms and refunds the payment. Ask the user to confirm first." }
  }
}

# ---- REST → MCP tools, each on its operation's own route ------------------------------
resource "konnect_gateway_plugin_ai_mcp_proxy" "tools" {
  for_each = local.on.agents ? local.mcp_tools : {}

  control_plane_id = local.cp_id
  route            = { id = each.value.route }
  config = {
    mode = "conversion-only"
    tools = [{
      name        = each.key
      description = each.value.description
      method      = local.spec_operations[each.key].method
      path        = local.spec_operations[each.key].path
      # Konnect models parameters as objects with a type only; constraints live in the descriptions above.
      parameters = [for k in each.value.params : {
        name        = local.p[k].name
        in          = local.p[k].in
        required    = local.p[k].required
        description = local.p[k].description
        schema      = { type = local.p[k].schema.type }
      }]
      request_body = each.value.body
      annotations  = merge(each.value.hints, { title = replace(each.key, "_", " ") })
    }]
  }
  tags = concat(local.tags, [local.mcp_tag])

  lifecycle {
    precondition {
      condition     = contains(keys(local.spec_operations), each.key)
      error_message = "MCP tool ${each.key} has no matching operationId in infra/gateway/kong/specs. Run make specs kong-generate."
    }
  }
}

# ---- One MCP server for agents at /mcp ------------------------------------------------
resource "konnect_gateway_service" "mcp" {
  count = local.on.agents ? 1 : 0

  control_plane_id = local.cp_id
  name             = "mcp"
  protocol         = local.svc.plugin.protocol
  host             = local.svc.plugin.host
  port             = local.svc.plugin.port
  path             = local.svc.plugin.path
  tags             = local.tags
}

resource "konnect_gateway_route" "mcp" {
  count = local.on.agents ? 1 : 0

  control_plane_id = local.cp_id
  name             = "mcp"
  paths            = ["/mcp"]
  strip_path       = false
  protocols        = ["http", "https"]
  service          = { id = konnect_gateway_service.mcp[0].id }
  tags             = local.tags
}

# OAuth for MCP clients (protected resource metadata at /mcp/.well-known/oauth-protected-resource → Keycloak).
resource "konnect_gateway_plugin_ai_mcp_oauth2" "mcp" {
  count = local.on.agents ? 1 : 0

  control_plane_id = local.cp_id
  route            = { id = konnect_gateway_route.mcp[0].id }
  config = {
    resource                             = "${var.public_url}/mcp"
    authorization_servers                = [local.issuer_public]
    metadata_discovery_endpoint          = local.oidc_discovery
    scopes_supported                     = ["openid", "profile", "email"]
    consumer_groups_claim                = [var.identity_claims.groups]
    consumer_groups_optional             = false
    passthrough_credentials              = true # the token travels on to the REST routes, which validate it again
    insecure_relaxed_audience_validation = var.mcp_relaxed_audience
    # Billing (act 6): the agent's client maps to its billed consumer.
    consumer_claim    = [var.identity_claims.client_id]
    consumer_by       = ["username"]
    consumer_optional = true
  }
  tags = local.tags
}

resource "konnect_gateway_plugin_ai_mcp_proxy" "listener" {
  count = local.on.agents ? 1 : 0

  control_plane_id = local.cp_id
  route            = { id = konnect_gateway_route.mcp[0].id }
  config = {
    mode = "listener"
    server = {
      tag                    = local.mcp_tag
      forward_client_headers = true
    }
    include_consumer_groups = true
    default_acl = [
      { scope = "tools", allow = ["partner-premium"] }
    ]
    logging = { log_audits = true, log_statistics = true, log_payloads = false }
  }
  tags = local.tags
}

resource "konnect_gateway_plugin_rate_limiting_advanced" "mcp" {
  count = local.on.agents ? 1 : 0

  control_plane_id = local.cp_id
  route            = { id = konnect_gateway_route.mcp[0].id }
  config = {
    limit       = [var.mcp_requests_per_minute]
    window_size = [60]
    window_type = "sliding"
    identifier  = "ip"
    namespace   = "mcp"
    strategy    = "redis"
    sync_rate   = 0
    redis       = local.redis
  }
  tags = local.tags
}

# ---- The agent's brain: OpenAI-compatible endpoint for the MCP client app -------------
resource "konnect_gateway_route" "ai_v1" {
  count = local.on.agents ? 1 : 0

  control_plane_id = local.cp_id
  name             = "ai-openai-compatible"
  paths            = ["/ai/v1/chat/completions"]
  methods          = ["POST"]
  strip_path       = true
  protocols        = ["http", "https"]
  service          = { id = konnect_gateway_service.ai[0].id }
  tags             = local.tags
}

resource "konnect_gateway_route" "ai_v1_models" {
  count = local.on.agents ? 1 : 0

  control_plane_id = local.cp_id
  name             = "ai-openai-compatible-models"
  paths            = ["/ai/v1/models"]
  methods          = ["GET"]
  strip_path       = true
  protocols        = ["http", "https"]
  service          = { id = konnect_gateway_service.ai[0].id }
  tags             = local.tags
}

# Clients list models before chatting; there is exactly one, and Kong decides what it really is.
resource "konnect_gateway_plugin_request_termination" "ai_v1_models" {
  count = local.on.agents ? 1 : 0

  control_plane_id = local.cp_id
  route            = { id = konnect_gateway_route.ai_v1_models[0].id }
  config = {
    status_code  = 200
    content_type = "application/json"
    body = jsonencode({
      object = "list"
      data   = [{ id = var.assistant_model_alias, object = "model", created = 1767225600, owned_by = "tripnest" }]
    })
  }
  tags = local.tags
}

# The agent's LLM calls authenticate with an API key on the same billed consumer its tool calls map to (act 6),
# so one customer in Konnect sees both its tool usage and its tokens.
resource "konnect_gateway_key_auth" "mcp_client" {
  count = local.on.agents ? 1 : 0

  control_plane_id = local.cp_id
  consumer_id      = konnect_gateway_consumer.billed[var.agent_client_id].id
  # OpenAI-style clients send "Authorization: Bearer <key>", and key-auth compares the whole header value.
  key  = "Bearer ${coalesce(var.mcp_client_api_key, "unset")}" # the precondition below rejects "unset"
  tags = local.tags

  lifecycle {
    precondition {
      condition     = var.mcp_client_api_key != null
      error_message = "Set mcp_client_api_key (e.g. TF_VAR_mcp_client_api_key) before act 7."
    }
  }
}

# The MCP client app is on the Premium plan, so its LLM usage gets the Premium token budget.
resource "konnect_gateway_consumer_group_member" "mcp_client" {
  count = local.on.agents ? 1 : 0

  control_plane_id  = local.cp_id
  consumer_group_id = konnect_gateway_consumer_group.tier["partner-premium"].id
  consumer_id       = konnect_gateway_consumer.billed[var.agent_client_id].id
}

resource "konnect_gateway_plugin_key_auth" "ai_v1" {
  count = local.on.agents ? 1 : 0

  control_plane_id = local.cp_id
  route            = { id = konnect_gateway_route.ai_v1[0].id }
  config = {
    key_names        = ["Authorization"]
    hide_credentials = true
  }
  tags = local.tags
}

resource "konnect_gateway_plugin_ai_proxy_advanced" "ai_v1" {
  count = local.on.agents ? 1 : 0

  control_plane_id = local.cp_id
  route            = { id = konnect_gateway_route.ai_v1[0].id }
  config = {
    balancer = local.ai_failover
    # Same providers as /ai/chat; the client asks for "tripnest-assistant", Kong maps it.
    targets = [for t in local.llm_targets : merge(t, { model = merge(t.model, { model_alias = var.assistant_model_alias }) })]
  }
  tags = local.tags
}

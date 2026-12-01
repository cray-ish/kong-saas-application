# =======================================================================================
# Act 7 (finale): Agents
# CEO: "Can AI agents book trips through us?"
# Both halves of an agent go through the AI Gateway:
#   brain  POST /ai/v1/chat/completions   the agent app's LLM calls (API key), same guardrails and budgets as Nest
#   hands  /mcp                           the REST APIs as MCP tools (Keycloak OAuth); each tool call goes to the API
#                                         through the API gateway, whose auth, ACLs and validation still apply
# =======================================================================================

locals {
  # OpenAPI parameter objects. Mirrors apps/backend/*/app/api/routes/public.py.
  p = {
    origin         = { name = "origin", in = "query", required = true, description = "Origin airport IATA code, e.g. DXB", schema = { type = "string", pattern = "^[A-Za-z]{3}$" } }
    destination    = { name = "destination", in = "query", required = true, description = "Destination airport IATA code, e.g. LHR", schema = { type = "string", pattern = "^[A-Za-z]{3}$" } }
    date           = { name = "date", in = "query", required = true, description = "Departure date (YYYY-MM-DD), in the origin's local time", schema = { type = "string", format = "date" } }
    passengers     = { name = "passengers", in = "query", required = false, description = "Number of passengers (1-9)", schema = { type = "integer", minimum = 1, maximum = 9, default = 1 } }
    fare_class     = { name = "fare_class", in = "query", required = false, description = "Only flights with seats in this fare class", schema = { type = "string", enum = ["ECONOMY", "PREMIUM_ECONOMY", "BUSINESS"] } }
    flight_sort    = { name = "sort", in = "query", required = false, description = "Sort order", schema = { type = "string", enum = ["price", "departure", "duration"] } }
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
    booking_status = { name = "status", in = "query", required = false, description = "Only bookings with this status", schema = { type = "string", enum = ["PENDING", "CONFIRMED", "FAILED", "CANCELLED"] } }
  }

  # Inline JSON Schema for POST /api/bookings.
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

  # Every operation in the services' OpenAPI specs: operationId => { method, path }. Tools take their method and path
  # from here, so a tool can't drift from the API it calls.
  spec_operations = merge(flatten([
    for api in ["flights", "hotels", "bookings"] : [
      for route_path, ops in jsondecode(file("${path.module}/../../api-gateway/kong/specs/${api}.json")).paths : {
        for method, op in ops : op.operationId => { method = upper(method), path = route_path }
      }
    ]
  ])...)

  # One MCP tool per OpenAPI operation, named after its operationId.
  mcp_tools = {
    search_flights  = { hints = local.read_only, body = null, params = ["origin", "destination", "date", "passengers", "fare_class", "flight_sort", "limit"], description = "Search one-way flights on a route and date that have seats for every passenger. Returns prices per fare class." }
    get_flight      = { hints = local.read_only, body = null, params = ["flight_id"], description = "Get one flight with its fares and seat availability." }
    search_airports = { hints = local.read_only, body = null, params = ["q", "limit"], description = "Find airports by IATA code, city or name. Use it to turn a city into an IATA code." }
    search_hotels   = { hints = local.read_only, body = null, params = ["city", "checkin", "checkout", "guests", "rooms", "min_stars", "limit"], description = "Search hotels in a city with rooms free for every night of the stay. Returns room types with prices." }
    get_hotel       = { hints = local.read_only, body = null, params = ["hotel_id", "checkin_opt", "checkout_opt", "guests", "rooms"], description = "Get one hotel; with checkin and checkout, include room prices for that stay." }
    create_booking  = { hints = local.write, body = local.booking_request_body, params = [], description = "Book a flight, a hotel stay, or both, in one payment. Seats and rooms are reserved, the card is charged and the booking confirmed; if any step fails nothing is reserved or charged. Always confirm the trip and price with the user first." }
    list_bookings   = { hints = local.read_only, body = null, params = ["booking_status", "limit"], description = "List the caller's bookings, newest first." }
    get_booking     = { hints = local.read_only, body = null, params = ["reference"], description = "Get one of the caller's bookings by reference." }
    cancel_booking  = { hints = local.destructive, body = null, params = ["reference"], description = "Cancel a booking: releases seats and rooms and refunds the payment. Ask the user to confirm first." }
  }
}

# ---- Hands: the REST APIs as MCP tools at /mcp -----------------------------------------
resource "konnect_ai_gateway_mcp_server" "tripnest" {
  count = local.on.agents ? 1 : 0

  gateway_id = local.gw
  conversion_listener = {
    name         = "tripnest"
    display_name = "TripNest tools (flights, hotels, bookings)"
    config = {
      url   = var.api_gateway_internal_url # tool calls go through the API gateway, with the caller's token
      route = { paths = ["/mcp"] }
      server = {
        forward_client_headers = true # the Keycloak token travels on; the API gateway validates it again
        timeout                = 15000
      }
      logging = { audits = true, payloads = false }
    }
    access = {
      consumer = {
        auth_strategies   = [konnect_ai_gateway_auth_strategy.keycloak[0].openid_connect.name]
        default_tool_acls = { allow = local.ai.agents.mcp.tools_for } # only these plans' agents may use the tools
        # OAuth 2.0 Protected Resource Metadata: MCP clients discover Keycloak from here.
        metadata = {
          resource              = "${var.public_ai_url}/mcp"
          authorization_servers = [local.issuer_public]
          discovery_endpoint    = local.oidc_discovery
          scopes_supported      = ["openid", "profile", "email"]
        }
      }
    }
    rate_limiting = {
      limits = [{ method = "tools/call", limit = local.ai.agents.mcp.tool_calls_per_minute, window_size = 60 }]
    }
    tools = [for name, t in local.mcp_tools : {
      name        = name
      description = t.description
      method      = local.spec_operations[name].method
      path        = local.spec_operations[name].path
      parameters = [for k in t.params : {
        name        = local.p[k].name
        in          = local.p[k].in
        required    = local.p[k].required
        description = local.p[k].description
        # JSON Schema, one JSON-encoded value per keyword: the agent sees the enums, patterns and bounds.
        schema = { for kw, v in local.p[k].schema : kw => jsonencode(v) }
      }]
      request_body = t.body
      annotations  = merge(t.hints, { title = replace(name, "_", " ") })
    }]
  }

  lifecycle {
    precondition {
      condition     = alltrue([for name in keys(local.mcp_tools) : contains(keys(local.spec_operations), name)])
      error_message = "Every MCP tool needs a matching operationId in infra/api-gateway/kong/specs. Run make specs kong-generate."
    }
  }
}

# ---- Brain: an OpenAI-compatible endpoint for the agent app ----------------------------
resource "konnect_ai_gateway_auth_strategy" "agent_key" {
  count = local.on.agents ? 1 : 0

  gateway_id = local.gw
  key_auth = {
    name         = "agent-api-key"
    display_name = "Agent app API key"
    config = {
      # OpenAI-style clients send "Authorization: Bearer <key>", and key-auth compares the whole header value.
      key_names        = ["Authorization"]
      key_in_query     = false
      hide_credentials = true
    }
  }
}

# The agent is one billed customer (custom_id = its client ID) on the Premium plan, so its LLM usage gets the Premium
# token budget and lands on the same customer as its tool calls (metered by the API gateway).
resource "konnect_ai_gateway_consumer" "agent" {
  count = local.on.agents ? 1 : 0

  gateway_id   = local.gw
  name         = local.ai.agents.client_id
  display_name = "Agent app: ${local.ai.agents.client_id}"
  type         = "api-key"
  custom_id    = local.ai.agents.client_id
}

# On the agent's model: billed by its consumer's custom_id, which Kong passes on as X-Consumer-Custom-ID after key-auth
# (an API-key caller has no token, so no X-Client-Id). Verified: the "consumer" lookup gives the consumer's UUID instead.
resource "konnect_ai_gateway_policy" "agent_metering" {
  count = local.on.agents ? 1 : 0

  gateway_id   = local.gw
  enabled      = local.on.billing
  name         = "metering-agent"
  display_name = "The agent's LLM tokens → Konnect Metering & Billing"
  type         = "metering-and-billing"
  config       = jsonencode(merge(local.metering_config, { subject = { look_up_value_in = "header", field = "X-Consumer-Custom-ID" } }))
  labels       = local.labels
}

resource "konnect_ai_gateway_consumer_credential" "agent" {
  count = local.on.agents ? 1 : 0

  gateway_id   = local.gw
  consumer_id  = konnect_ai_gateway_consumer.agent[0].id
  name         = "agent-key"
  display_name = "Agent app key"
  type         = "api-key"
  api_key      = "Bearer ${coalesce(var.mcp_client_api_key, "unset")}" # the precondition below rejects "unset"

  lifecycle {
    precondition {
      condition     = var.mcp_client_api_key != null
      error_message = "Set mcp_client_api_key (e.g. TF_VAR_mcp_client_api_key) before act 7."
    }
  }
}

resource "konnect_ai_gateway_consumer_group_member" "agent" {
  count = local.on.agents ? 1 : 0

  gateway_id        = local.gw
  consumer_group_id = konnect_ai_gateway_consumer_group.tier[local.ai.agents.plan].id
  consumer_id       = konnect_ai_gateway_consumer.agent[0].id
}

resource "konnect_ai_gateway_model" "assistant" {
  count = local.on.agents ? 1 : 0

  gateway_id = local.gw
  model = {
    name         = local.ai.agents.model_name
    display_name = "Agent assistant (every model, cheapest first)"
    access       = { auth_strategies = [konnect_ai_gateway_auth_strategy.agent_key[0].key_auth.name] }
    config = {
      route    = { paths = ["/ai/v1"], model = { body_param = "model", values = [local.ai.agents.model_name] } }
      balancer = { priority = local.balancer }
      model    = { name_header = true }
    }
    targets = [for n in local.llm_by_price : local.target_entity[n]]
    # No semantic cache: in a tool-calling loop a cached answer would be wrong.
    policies = concat(local.llm_policies, [konnect_ai_gateway_policy.agent_metering[0].name])
  }

  depends_on = [konnect_ai_gateway_model_provider.llm]
}

# Clients list models before chatting; there is exactly one, and Kong decides what it really is.
resource "konnect_ai_gateway_policy" "agent_models" {
  count = local.on.agents ? 1 : 0

  gateway_id   = local.gw
  name         = "agent-model-list"
  display_name = "The agent's model list"
  type         = "request-termination"
  config = jsonencode({
    status_code  = 200
    content_type = "application/json"
    body = jsonencode({
      object = "list"
      data   = [{ id = local.ai.agents.model_name, object = "model", created = 1767225600, owned_by = "tripnest" }]
    })
  })
  labels = local.labels
}

resource "konnect_ai_gateway_agent" "agent_models" {
  count = local.on.agents ? 1 : 0

  gateway_id   = local.gw
  name         = "agent-model-list"
  display_name = "The agent's model list (GET /ai/v1/models)"
  type         = "http"
  config = {
    url   = "http://localhost:32000" # never called: the request-termination policy answers
    route = { paths = ["/ai/v1/models"], methods = ["GET", "OPTIONS"] }
  }
  policies = [konnect_ai_gateway_policy.agent_models[0].name]
}

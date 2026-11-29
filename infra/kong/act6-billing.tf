# =======================================================================================
# Act 6: Getting paid
# CFO: "Premium partners use us all day. Where are the invoices? Our API revenue is $0."
# Kong meters every partner API call and every LLM token and sends the usage to Konnect Metering & Billing, which
# prices it against the partner's plan and builds the invoice. Services still don't know billing exists.
#
# Konnect side (meters, features, plans, customers) is set up once by hand: see README.md, "Konnect Metering & Billing".
# =======================================================================================

locals {
  # Everyone we bill: the partner agencies, plus the agent from act 7 (one customer for its tool and LLM calls).
  billed_clients = toset(concat(var.billed_partners, [var.agent_client_id]))
}

# One Kong consumer per billed client. The token's client claim maps to it (openid-connect, ai-mcp-oauth2), and its
# custom_id is the customer's subject key in Konnect. Anonymous and traveler calls have no custom_id, so they are
# never metered.
resource "konnect_gateway_consumer" "billed" {
  for_each = local.on.billing ? local.billed_clients : toset([])

  control_plane_id = local.cp_id
  username         = each.value
  custom_id        = each.value
  tags             = local.tags
}

# ---- Meter every API call and every LLM token, for every route ------------------------
resource "konnect_gateway_plugin_metering_and_billing" "usage" {
  count = local.on.billing ? 1 : 0

  control_plane_id = local.cp_id
  config = {
    ingest_endpoint      = var.metering.ingest_endpoint
    api_token            = local.secret.konnect_metering_token
    meter_api_requests   = true # event type kong.api_request
    meter_ai_token_usage = true # event type kong.llm_request (prompt and completion tokens, model, provider)
    subject = {
      look_up_value_in = "consumer"
      field            = "custom_id"
    }
  }
  tags = local.tags

  depends_on = [konnect_gateway_consumer.billed]
}

# ---- Optional (Kong 3.16+): let the billing plan enforce access -----------------------
resource "konnect_gateway_plugin_entitlement_enforcement" "plan" {
  count = local.on.billing && var.entitlements.enabled ? 1 : 0

  control_plane_id = local.cp_id
  config = {
    entitlement_access_endpoint = coalesce(var.entitlements.endpoint, "unset")
    api_token                   = local.secret.konnect_metering_token
    feature                     = { key = var.entitlements.feature }
    customer = {
      look_up_value_in = "consumer"
      field            = "custom_id"
    }
    deny_unknown_customers = false   # travelers and anonymous search are not billing customers
    fail_policy            = "allow" # if Konnect is unreachable, keep serving
    redis                  = local.redis
    response_codes = {
      usage_limit_reached = { http_status = 429, message = "Your plan's usage for this period is used up." }
      no_credit_available = { http_status = 402, message = "No credit left on your account." }
    }
  }
  tags = local.tags

  lifecycle {
    precondition {
      condition     = var.entitlements.endpoint != null
      error_message = "Set entitlements.endpoint (from Konnect Metering & Billing) when entitlements.enabled is true."
    }
  }
}

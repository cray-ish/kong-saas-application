# =======================================================================================
# Act 6: Getting paid
# CFO: "Premium partners use us all day. Where are the invoices? Our API revenue is $0."
# Kong meters every partner API call and sends the usage to Konnect Metering & Billing, which prices it against the
# partner's plan and builds the invoice. Services still don't know billing exists. (LLM tokens are metered by the AI
# Gateway, infra/ai-gateway/kong/act6-billing.tf, under the same customers.)
#
# Konnect side (meters, features, plans, customers) is set up once by hand: see README.md, "Konnect Metering & Billing".
# =======================================================================================

# Who gets billed: the customer is the token's client ID, which the openid-connect plugin (act 3) passes on as
# X-Client-Id after the request-transformer has removed any value the caller sent. Konnect only invoices client IDs
# set up as customers there (the partner agencies and the agent, whose MCP tool calls reach the APIs through here),
# so travelers (the web app's client) and anonymous search are never billed.

# ---- Meter every API call, for every route ---------------------------------------------
resource "konnect_gateway_plugin_metering_and_billing" "usage" {
  count = local.on.billing ? 1 : 0

  control_plane_id = local.cp_id
  config = {
    ingest_endpoint      = local.billing.ingest_endpoint
    api_token            = local.secret.konnect_metering_token
    meter_api_requests   = true  # event type kong.api_request
    meter_ai_token_usage = false # no LLM traffic here: the AI Gateway meters tokens
    subject = {
      look_up_value_in = "header"
      field            = "X-Client-Id"
    }
  }
  tags = local.tags
}

# ---- Optional (Kong 3.16+): let the billing plan enforce access -----------------------
resource "konnect_gateway_plugin_entitlement_enforcement" "plan" {
  count = local.on.billing && local.billing.entitlements.enabled ? 1 : 0

  control_plane_id = local.cp_id
  config = {
    entitlement_access_endpoint = coalesce(local.billing.entitlements.endpoint, "unset")
    api_token                   = local.secret.konnect_metering_token
    feature                     = { key = local.billing.entitlements.feature }
    customer = {
      look_up_value_in = "header"
      field            = "X-Client-Id"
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
      condition     = local.billing.entitlements.endpoint != null
      error_message = "Set entitlements.endpoint (from Konnect Metering & Billing) when entitlements.enabled is true."
    }
  }
}

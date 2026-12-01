# =======================================================================================
# Act 6: Getting paid
# The AI Gateway meters every LLM token of a billed customer and sends it to Konnect Metering & Billing. (The API
# gateway meters the API calls, including the ones MCP tools make: infra/api-gateway/kong/act6-billing.tf.)
#
# Who is billed: the metering policy is on Nest's models (act4-nest.tf) with a condition, so it only runs for callers
# in a partner plan; travelers are never metered. The customer is the token's client ID (X-Client-Id, set by the
# Keycloak auth strategy). The agent app, which uses an API key, has its own model and metering policy
# (act7-agents.tf). Created with the models in act 4, switched on here: Konnect won't delete a referenced policy.
# =======================================================================================

locals {
  partner_plans = [for plan in keys(var.tiers) : plan if startswith(plan, "partner-")]
  # CEL over the request context: true when the caller is in one of the partner plans.
  is_partner = "consumer_group.names != null && (${join(" || ", [for plan in local.partner_plans : "\"${plan}\" in consumer_group.names"])})"

  metering_config = {
    ingest_endpoint      = var.metering.ingest_endpoint
    api_token            = local.secret.konnect_metering_token
    meter_api_requests   = false # API calls are metered by the API gateway
    meter_ai_token_usage = true  # event type kong.llm_request (prompt and completion tokens, model, provider)
  }
}

resource "konnect_ai_gateway_policy" "metering" {
  count = local.on.ai ? 1 : 0

  gateway_id   = local.gw
  enabled      = local.on.billing
  name         = "metering-partners"
  display_name = "LLM tokens of partner plans → Konnect Metering & Billing"
  type         = "metering-and-billing"
  condition    = local.is_partner
  config       = jsonencode(merge(local.metering_config, { subject = { look_up_value_in = "header", field = "X-Client-Id" } }))
  labels       = local.labels
}

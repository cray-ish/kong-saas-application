output "act" {
  description = "The act this AI Gateway configuration represents."
  value       = var.act
}

output "endpoints" {
  description = "What the AI Gateway exposes in this act."
  value = merge(
    local.on.ai ? {
      nest_chat   = "${var.public_ai_url}/ai/chat/completions"
      nest_models = "${var.public_ai_url}/ai/models"
    } : {},
    local.on.agents ? {
      openai_base = "${var.public_ai_url}/ai/v1"
      mcp         = "${var.public_ai_url}/mcp"
    } : {},
  )
}

output "models" {
  description = "Model entities and the targets each one routes to, in priority order (Auto: cheapest first)."
  value       = { for k, m in local.nest_models : k => [for t in m.targets : t.name] }
}

output "policies_enabled" {
  description = "AI Gateway policies active in this act (for the run sheet)."
  value = sort(distinct(concat(
    ["prometheus", "opentelemetry", "cors", "pre-function (trace-caller)"],
    local.on.ai ? ["ai-prompt-decorator", "request-termination", "openid-connect (auth strategy)"] : [],
    local.on.governance ? ["ai-prompt-guard", "ai-sanitizer", "ai-rate-limiting-advanced"] : [],
    local.on.semantic ? ["ai-semantic-prompt-guard", "ai-semantic-cache"] : [],
    local.on.billing ? ["metering-and-billing (partner plans, the agent)"] : [],
    local.on.agents ? ["key-auth (auth strategy)", "mcp-server (conversion-listener)"] : [],
  )))
}

output "ai_gateway_id" {
  description = "The AI Gateway's ID in Konnect."
  value       = local.gw
}

output "data_plane_env" {
  description = "Settings the local AI Gateway data plane needs to connect (make ai-up writes them to infra/secrets)."
  value = {
    KONG_CLUSTER_CONTROL_PLANE         = "${trimprefix(konnect_ai_gateway.tripnest.endpoints.configuration, "https://")}:443"
    KONG_CLUSTER_SERVER_NAME           = trimprefix(konnect_ai_gateway.tripnest.endpoints.configuration, "https://")
    KONG_CLUSTER_TELEMETRY_ENDPOINT    = "${trimprefix(konnect_ai_gateway.tripnest.endpoints.telemetry, "https://")}:443"
    KONG_CLUSTER_TELEMETRY_SERVER_NAME = trimprefix(konnect_ai_gateway.tripnest.endpoints.telemetry, "https://")
  }
}

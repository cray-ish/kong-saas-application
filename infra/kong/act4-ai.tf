# =======================================================================================
# Act 4: We added AI
# "Three teams, three LLM SDKs, API keys everywhere."
# The app calls one endpoint; Kong holds the keys, picks the provider and adds the system prompt.
# Switch provider live:  make act N=4 TF_ARGS="-var ai_provider=deepseek"
# =======================================================================================

resource "kong-gateway_service" "ai" {
  count = local.on.ai ? 1 : 0

  name     = "ai-gateway"
  protocol = local.svc.plugin.protocol
  host     = local.svc.plugin.host
  port     = local.svc.plugin.port
  path     = local.svc.plugin.path
  tags     = local.tags
}

resource "kong-gateway_route" "ai_chat" {
  count = local.on.ai ? 1 : 0

  name       = "ai-chat"
  paths      = ["/ai/chat"]
  methods    = ["POST"]
  strip_path = true
  protocols  = ["http", "https"]
  service    = { id = kong-gateway_service.ai[0].id }
  tags       = local.tags
}
# Only signed-in callers reach the LLMs: same Keycloak bearer validation as the APIs (act3-identity.tf).
resource "kong-gateway_plugin_openid_connect" "ai_chat" {
  count = local.on.ai ? 1 : 0

  route  = { id = kong-gateway_route.ai_chat[0].id }
  config = local.oidc_bearer
  tags   = local.tags
}

# ---- Act 4 only: one provider at a time (act 5 replaces this with ai-proxy-advanced) ---
resource "kong-gateway_plugin_ai_proxy" "chat" {
  count = local.on.ai_single ? 1 : 0

  route = { id = kong-gateway_route.ai_chat[0].id }
  config = {
    route_type = "llm/v1/chat"
    auth = {
      header_name  = "Authorization"
      header_value = "{vault://${local.vault_prefix}/${var.llms[var.ai_provider].auth_secret}}"
    }
    logging = { log_statistics = true, log_payloads = false }
    model = {
      provider = var.llms[var.ai_provider].provider
      name     = var.llms[var.ai_provider].model
      options = {
        input_cost  = var.llms[var.ai_provider].input_cost
        output_cost = var.llms[var.ai_provider].output_cost
        max_tokens  = 1024
        temperature = 0.2
        dashscope   = var.llms[var.ai_provider].provider == "dashscope" ? { international = true } : null
      }
    }
  }
  tags = local.tags

  lifecycle {
    precondition {
      condition     = contains(keys(var.llms), var.ai_provider)
      error_message = "ai_provider must be one of: ${join(", ", keys(var.llms))}."
    }
  }
}

# ---- One system prompt for every AI route, owned by the platform, not by each app -----
resource "kong-gateway_plugin_ai_prompt_decorator" "assistant" {
  for_each = local.ai_routes

  route = { id = each.value }
  config = {
    prompts = {
      prepend = [{ role = "system", content = trimspace(var.assistant_system_prompt) }]
    }
  }
  tags = local.tags
}

locals {
  # Every route that talks to an LLM gets the same prompt and governance plugins.
  ai_routes = merge(
    local.on.ai ? { chat = kong-gateway_route.ai_chat[0].id } : {},
    local.on.agents ? { openai_compatible = kong-gateway_route.ai_v1[0].id } : {},
  )
}

locals {
  # Feature switches, one per act. Acts are cumulative.
  on = {
    traffic       = var.act >= 2
    identity      = var.act >= 3
    ai            = var.act >= 4
    ai_single     = var.act == 4 # act 4 uses ai-proxy; act 5 swaps it for ai-proxy-advanced
    ai_governance = var.act >= 5
    billing       = var.act >= 6
    agents        = var.act >= 7
  }

  tags = ["tripnest", "managed-by-terraform"]

  # Placeholder upstream for routes whose traffic is handled entirely by a plugin (AI Proxy, MCP listener).
  plugin_terminated_upstream = "http://localhost:32000"

  # Service URLs split into the parts the Kong service entity takes.
  svc = {
    for name, url in {
      web        = var.web_url
      developers = var.developers_url
      keycloak   = var.keycloak_internal_url
      plugin     = local.plugin_terminated_upstream
      } : name => {
      protocol = regex("^(https?)://", url)[0]
      host     = regex("^https?://([^:/]+)", url)[0]
      port     = can(regex("^https?://[^:/]+:(\\d+)", url)) ? tonumber(regex("^https?://[^:/]+:(\\d+)", url)[0]) : (startswith(url, "https://") ? 443 : 80)
      path     = can(regex("^https?://[^/]+(/.+)$", url)) ? regex("^https?://[^/]+(/.+)$", url)[0] : null
    }
  }

  # ---- Secrets: Kong resolves these from its own environment at runtime (env vault, prefix TRIPNEST_). ----
  # They never appear in Terraform state.
  vault_prefix = "tripnest"
  secret = {
    developers_client_secret = "{vault://${local.vault_prefix}/developers-client-secret}"
    session_secret           = "{vault://${local.vault_prefix}/session-secret}"
    embeddings_auth_header   = "{vault://${local.vault_prefix}/openai-auth-header}"
    konnect_metering_token   = "{vault://${local.vault_prefix}/konnect-metering-token}"
  }

  # ---- Identity ----
  keycloak_realm_path    = "/realms/${var.keycloak_realm}"
  issuer_internal        = "${var.keycloak_internal_url}${local.keycloak_realm_path}"
  issuer_public          = "${var.public_url}/auth${local.keycloak_realm_path}"
  oidc_discovery         = "${local.issuer_internal}/.well-known/openid-configuration"
  identity_header_names  = ["X-User-Id", "X-User-Email", "X-Client-Id", "X-Groups"]
  identity_header_claims = [var.identity_claims.user_id, var.identity_claims.email, var.identity_claims.client_id, var.identity_claims.groups]
  partner_groups         = ["partner-free", "partner-premium"]
  https                  = startswith(var.public_url, "https://")

  # ---- Redis connection, shared by every plugin that needs it ----
  redis = { host = var.redis.host, port = var.redis.port }

  # ---- AI ----
  # One ai-proxy-advanced target per provider, in fallback order (priority balancer: highest weight first).
  llm_targets = [
    for name, llm in var.llms : {
      route_type = "llm/v1/chat"
      auth = {
        header_name  = "Authorization"
        header_value = "{vault://${local.vault_prefix}/${llm.auth_secret}}"
      }
      logging = { log_statistics = true, log_payloads = false }
      model = {
        provider = llm.provider
        name     = llm.model
        options = {
          input_cost  = llm.input_cost
          output_cost = llm.output_cost
          max_tokens  = 1024
          temperature = 0.2
          # Act 5 outage drill: an unreachable host makes Kong fail over to the next provider.
          upstream_url = (name == "openai" && var.simulate_openai_outage) ? "https://api.openai.invalid/v1/chat/completions" : null
          dashscope    = llm.provider == "dashscope" ? { international = true } : null
        }
      }
      weight = llm.weight
    }
  ]

  ai_failover = {
    algorithm         = "priority"
    retries           = 2
    max_fails         = 2
    fail_timeout      = 30000
    failover_criteria = ["error", "timeout", "invalid_header", "http_429", "http_500", "http_502", "http_503", "http_504", "non_idempotent"]
  }

  embeddings = {
    auth  = { header_name = "Authorization", header_value = local.secret.embeddings_auth_header }
    model = { provider = "openai", name = var.embeddings_model.name }
  }

  vectordb = {
    strategy        = "redis"
    distance_metric = "cosine"
    dimensions      = var.embeddings_model.dimensions
    redis           = local.redis
  }
}

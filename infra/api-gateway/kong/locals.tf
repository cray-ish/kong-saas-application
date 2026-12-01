locals {
  # Feature switches, one per act. Acts are cumulative.
  # Acts 4, 5 and 7 are all AI, so they live on the AI Gateway (infra/ai-gateway/kong), not here.
  on = {
    traffic  = var.act >= 2
    identity = var.act >= 3
    billing  = var.act >= 6
  }

  tags = ["tripnest", "managed-by-terraform"]

  # Service URLs split into the parts the Kong service entity takes.
  svc = {
    for name, url in {
      web        = var.web_url
      developers = var.developers_url
      keycloak   = var.keycloak_internal_url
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

  # ---- Redis (data stack): shared rate-limit counters ----
  redis = { host = var.redis.host, port = var.redis.port }
}

# =======================================================================================
# The platform's settings come from infra/tripnest.yaml (plans, limits, access, billing). This file reads them and
# checks them before anything reaches Konnect; the act files only use local.plans, local.api and local.billing.
# =======================================================================================

locals {
  config  = yamldecode(file("${path.module}/../../tripnest.yaml"))
  plans   = tomap(local.config.plans)
  api     = local.config.api_gateway
  billing = local.config.billing

  # Names the access lists may use: the plans, plus Keycloak groups that aren't plans.
  access_groups = concat(keys(local.plans), ["admins"])
}

# Fails `make kong-validate` / `make act` with a clear message when tripnest.yaml is wrong.
resource "terraform_data" "config_check" {
  input = sha1(file("${path.module}/../../tripnest.yaml"))

  lifecycle {
    precondition {
      condition     = local.config.version == 1
      error_message = "tripnest.yaml: unsupported version (expected 1)."
    }
    precondition {
      condition     = alltrue([for name, plan in local.plans : plan.requests_per_minute > 0])
      error_message = "tripnest.yaml: every plan needs requests_per_minute > 0."
    }
    precondition {
      condition     = local.api.anonymous_requests_per_minute > 0 && local.api.search_cache_ttl_seconds > 0
      error_message = "tripnest.yaml: api_gateway.anonymous_requests_per_minute and search_cache_ttl_seconds must be > 0."
    }
    precondition {
      condition     = local.api.canary_percentage >= 0 && local.api.canary_percentage <= 100
      error_message = "tripnest.yaml: api_gateway.canary_percentage must be between 0 and 100."
    }
    precondition {
      condition     = alltrue([for list in values(local.api.access) : alltrue([for g in list : contains(local.access_groups, g)])])
      error_message = "tripnest.yaml: api_gateway.access may only name plans (${join(", ", keys(local.plans))}) or admins."
    }
    precondition {
      condition     = !local.billing.entitlements.enabled || local.billing.entitlements.endpoint != null
      error_message = "tripnest.yaml: billing.entitlements.endpoint is required when entitlements are enabled."
    }
  }
}

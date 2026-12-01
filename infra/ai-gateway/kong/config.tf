# =======================================================================================
# The platform's settings come from infra/tripnest.yaml (models, plans and budgets, guardrails, agents, billing).
# This file reads them and checks them before anything reaches Konnect; the act files only use these locals.
# =======================================================================================

locals {
  config  = yamldecode(file("${path.module}/../../tripnest.yaml"))
  plans   = tomap(local.config.plans)
  ai      = local.config.ai_gateway
  models  = tomap(local.ai.models)
  billing = local.config.billing

  providers = ["openai", "deepseek", "dashscope"] # the providers this configuration knows how to set up
}

# Fails `make kong-validate` / `make act` with a clear message when tripnest.yaml (or a drill flag) is wrong.
resource "terraform_data" "config_check" {
  input = sha1(file("${path.module}/../../tripnest.yaml"))

  lifecycle {
    precondition {
      condition     = local.config.version == 1
      error_message = "tripnest.yaml: unsupported version (expected 1)."
    }
    precondition {
      condition     = length(local.models) > 0 && !contains(keys(local.models), "auto")
      error_message = "tripnest.yaml: ai_gateway.models needs at least one model, and \"auto\" is reserved (Kong's cheapest-first choice)."
    }
    precondition {
      condition     = alltrue([for m in values(local.models) : contains(local.providers, m.provider) && m.input_cost > 0 && m.output_cost > 0])
      error_message = "tripnest.yaml: each model needs a provider (${join(", ", local.providers)}) and input_cost / output_cost > 0."
    }
    precondition {
      condition     = alltrue([for plan in values(local.plans) : plan.ai_tokens_per_minute > 0]) && local.ai.fallback_tokens_per_minute > 0
      error_message = "tripnest.yaml: every plan needs ai_tokens_per_minute > 0, and fallback_tokens_per_minute must be > 0."
    }
    precondition {
      condition = alltrue([for p in concat(local.billing.ai_metered_plans, local.ai.agents.mcp.tools_for, [local.ai.agents.plan]) :
      contains(keys(local.plans), p)])
      error_message = "tripnest.yaml: billing.ai_metered_plans, agents.plan and agents.mcp.tools_for may only name plans (${join(", ", keys(local.plans))})."
    }
    precondition {
      condition     = var.simulate_outage == "" || contains(keys(local.models), var.simulate_outage)
      error_message = "simulate_outage must be \"\" or one of the models in tripnest.yaml (${join(", ", keys(local.models))})."
    }
  }
}

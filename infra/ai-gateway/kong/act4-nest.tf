# =======================================================================================
# Act 4: We added AI
# Product: "Travelers want an assistant, and they want to choose the model, like in ChatGPT."
# Nest, the chat page, calls the AI Gateway (POST /ai/chat/completions, OpenAI format) and names a model: "auto" or
# one of the models in infra/tripnest.yaml. Each name is a model entity here; Kong holds the provider keys, sends Auto to the cheapest model
# and adds the system prompt. The app has no keys and no provider SDKs, and adding a model is a Terraform change.
# =======================================================================================

locals {
  auto_model = "auto"
  # The cheaper the model, the higher its weight: the priority balancer tries the highest weight first.
  llm_weight   = { for name, llm in local.models : name => max(1, floor(1000 / (llm.input_cost + llm.output_cost))) }
  llm_by_price = [for pair in sort([for name, w in local.llm_weight : format("%06d %s", 1000000 - w, name)]) : split(" ", pair)[1]]

  # One target per model, as a model entity lists it (the provider-specific block is built in the resource).
  llm_target = {
    for name, llm in local.models : name => {
      name     = llm.model
      provider = name # the model provider entity below, one per model in tripnest.yaml
      kind     = llm.provider
      weight   = local.llm_weight[name]
      settings = {
        input_cost  = llm.input_cost
        output_cost = llm.output_cost
        max_tokens  = local.ai.generation.max_tokens
        temperature = local.ai.generation.temperature
        # Act 5 outage drill: a closed port refuses the connection, like a provider that is down, and Auto fails over to
        # the next cheapest model. (An unresolvable host would not do: a DNS failure stops the request before failover.)
        upstream_url = var.simulate_outage == name ? "http://127.0.0.1:9/v1/chat/completions" : null
      }
    }
  }

  # Act 4: Auto goes to the cheapest model, and that's it. Act 5: retry on the next cheapest when a provider errors,
  # times out or is overloaded, and stop sending traffic to one that keeps failing (circuit breaker).
  balancer = local.on.governance ? {
    retries           = local.ai.failover.retries
    max_fails         = local.ai.failover.max_fails
    fail_timeout      = local.ai.failover.fail_timeout_ms
    failover_criteria = ["error", "timeout", "invalid_header", "http_429", "http_500", "http_502", "http_503", "http_504", "non_idempotent"]
    } : {
    retries           = 0
    max_fails         = 0
    fail_timeout      = 10000
    failover_criteria = ["error", "timeout"]
  }

  # Nest's models: "auto" (every model, cheapest first) and one per model in tripnest.yaml (exactly that model).
  nest_models = merge(
    { (local.auto_model) = { label = "Auto", targets = [for n in local.llm_by_price : local.llm_target[n]] } },
    { for n in local.llm_by_price : n => { label = local.models[n].label, targets = [local.llm_target[n]] } },
  )

  # What the model picker lists (GET /ai/models): Auto, then the models cheapest first.
  model_catalog = concat(
    [{ id = local.auto_model, label = "Auto", description = "The cheapest available model, chosen by Kong" }],
    [for n in local.llm_by_price : {
      id          = n
      label       = local.models[n].label
      description = format("%s · $%.2f in / $%.2f out per 1M tokens", local.models[n].model, local.models[n].input_cost, local.models[n].output_cost)
    }],
  )
}

# ---- The providers: one per model, each with its key from the vault -------------------
resource "konnect_ai_gateway_model_provider" "llm" {
  for_each = local.on.ai ? local.models : {}

  gateway_id = local.gw
  openai = each.value.provider != "openai" ? null : {
    name         = each.key
    display_name = each.value.label
    config       = { auth = { headers = [{ name = "Authorization", value = "{vault://${local.vault}/${each.value.key}}" }] } }
  }
  deepseek = each.value.provider != "deepseek" ? null : {
    name         = each.key
    display_name = each.value.label
    config       = { auth = { headers = [{ name = "Authorization", value = "{vault://${local.vault}/${each.value.key}}" }] } }
  }
  dashscope = each.value.provider != "dashscope" ? null : {
    name         = each.key
    display_name = each.value.label
    config       = { auth = { headers = [{ name = "Authorization", value = "{vault://${local.vault}/${each.value.key}}" }] } }
  }

  depends_on = [konnect_ai_gateway_vault.env]

  # When a model leaves tripnest.yaml, update "auto" before deleting its provider: Konnect won't delete one in use.
  lifecycle {
    create_before_destroy = true
  }
}

# ---- Who may talk to Nest: travelers signed in with Keycloak ---------------------------
# The token's groups claim puts the caller in a plan (consumer group: token budgets in act 5, billing in act 6, MCP
# tool access in act 7), and its client ID is passed on as X-Client-Id (the billed customer, act 6).
resource "konnect_ai_gateway_auth_strategy" "keycloak" {
  count = local.on.ai ? 1 : 0

  gateway_id = local.gw
  openid_connect = {
    name         = "keycloak"
    display_name = "Keycloak (realm ${var.keycloak_realm})"
    config = {
      issuer                     = local.oidc_discovery
      issuers_allowed            = [local.issuer_public, local.issuer_internal]
      auth_methods               = ["bearer"]
      bearer_token_param_type    = ["header"]
      cache_tokens_salt          = "tripnest-ai-gateway"
      run_on_preflight           = false # CORS preflights carry no token
      consumer_groups_claim      = [var.identity_claims.groups]
      consumer_groups_optional   = true
      authenticated_groups_claim = [var.identity_claims.groups]
      # Not consumer_claims: it can't be combined with consumer_groups_claim, and the plans need the groups.
      # X-Caller-Id: the caller's opaque Keycloak ID, which the token budgets count by (act 5). Every token has a sub,
      # so Kong always overwrites a value the client sends itself.
      upstream_headers_claims = [var.identity_claims.client_id, var.identity_claims.caller]
      upstream_headers_names  = ["X-Client-Id", "X-Caller-Id"]
    }
  }
}

resource "konnect_ai_gateway_consumer_group" "tier" {
  for_each = local.on.ai ? local.plans : {}

  gateway_id   = local.gw
  name         = each.key
  display_name = "Plan: ${each.key}"
  policies     = [konnect_ai_gateway_policy.plan_budget[each.key].name] # switched on in act 5
}

# ---- Nest's models: one per choice in the picker ---------------------------------------
resource "konnect_ai_gateway_model" "nest" {
  for_each = local.on.ai ? local.nest_models : {}

  gateway_id = local.gw
  model = {
    name         = each.key
    display_name = "Nest · ${each.value.label}"
    access       = { auth_strategies = [konnect_ai_gateway_auth_strategy.keycloak[0].openid_connect.name] }
    config = {
      # POST /ai/chat/completions; the request's "model" picks this entity.
      route    = { paths = ["/ai"], model = { body_param = "model", values = [each.key] } }
      balancer = { priority = local.balancer }
      model    = { name_header = true } # X-Kong-LLM-Model: which model really answered (shown under each reply)
      # Kong always puts the call's model and tokens on its "chat <model>" span (gen_ai.*); with payloads it adds the
      # messages too (gen_ai.input.messages / gen_ai.output.messages), for Langfuse. See var.log_llm_payloads.
      logging = { payloads = var.log_llm_payloads }
    }
    targets  = [for t in each.value.targets : local.target_entity[t.provider]]
    policies = local.nest_policies
  }

  depends_on = [konnect_ai_gateway_model_provider.llm]
}

# ---- The model picker's list comes from the gateway, not from the app ------------------
resource "konnect_ai_gateway_policy" "model_catalog" {
  count = local.on.ai ? 1 : 0

  gateway_id   = local.gw
  name         = "model-catalog"
  display_name = "Nest's model list"
  type         = "request-termination"
  config = jsonencode({
    status_code  = 200
    content_type = "application/json"
    body         = jsonencode({ object = "list", data = local.model_catalog })
  })
  labels = local.labels
}

resource "konnect_ai_gateway_agent" "model_catalog" {
  count = local.on.ai ? 1 : 0

  gateway_id   = local.gw
  name         = "model-catalog"
  display_name = "Nest's model list (GET /ai/models)"
  type         = "http"
  config = {
    url   = "http://localhost:32000"                                 # never called: the request-termination policy answers
    route = { paths = ["/ai/models"], methods = ["GET", "OPTIONS"] } # OPTIONS: the browser's CORS preflight
  }
  policies = [konnect_ai_gateway_policy.model_catalog[0].name]
}

# ---- One system prompt for every LLM call, owned by the platform, not by each app ------
resource "konnect_ai_gateway_policy" "system_prompt" {
  count = local.on.ai ? 1 : 0

  gateway_id   = local.gw
  name         = "system-prompt"
  display_name = "Nest's instructions"
  type         = "ai-prompt-decorator"
  config = jsonencode({
    prompts = { prepend = [{ role = "system", content = trimspace(local.ai.system_prompt) }] }
  })
  labels = local.labels
}

locals {
  # Each target as the model entity takes it: the settings go in the block named after the provider type.
  target_entity = {
    for name, t in local.llm_target : name => {
      name     = t.name
      provider = t.provider
      weight   = t.weight
      config = {
        openai    = t.kind == "openai" ? t.settings : null
        deepseek  = t.kind == "deepseek" ? t.settings : null
        dashscope = t.kind == "dashscope" ? merge(t.settings, { international = true }) : null
      }
    }
  }

  # Policies on every LLM model; act 5's guardrails are attached from act 4 but switched off until then
  # (act5-governance.tf). Nest also gets the semantic cache.
  llm_policies = local.on.ai ? [
    konnect_ai_gateway_policy.system_prompt[0].name,
    konnect_ai_gateway_policy.prompt_guard[0].name,
    konnect_ai_gateway_policy.semantic_prompt_guard[0].name,
    konnect_ai_gateway_policy.sanitizer[0].name,
    konnect_ai_gateway_policy.token_budget[0].name,
  ] : []
  nest_policies = concat(local.llm_policies, local.on.ai ? [
    konnect_ai_gateway_policy.semantic_cache[0].name,
    konnect_ai_gateway_policy.metering[0].name, # switched on in act 6, and only runs for partner plans
  ] : [])
}

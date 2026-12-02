# =======================================================================================
# Act 5: AI goes wrong
# CISO: "Customers paste passport numbers into the chat, and someone just tried to jailbreak it."
# CFO:  "Why is our AI bill so high? And what happens when a provider goes down?"
# The same Nest chat as act 4, now with guardrails, token budgets, a semantic cache and failover. Nothing changes in
# the app: every new behavior is a policy on the models (act4-nest.tf lists them in local.llm_policies).
# The policies are created with the models in act 4, switched off, and this act switches them on: Konnect won't delete
# a policy a model still references, so moving between acts only ever flips `enabled`.
#
# Resilience is the models' balancer: from this act local.balancer retries on the next cheapest model.
# Outage drill, breaking Auto's first choice:  make act N=5 TF_ARGS="-var simulate_outage=deepseek"
# =======================================================================================

locals {
  embeddings = {
    auth  = { header_name = "Authorization", header_value = local.secret.embeddings_auth_header }
    model = { provider = "openai", name = local.ai.semantic.embeddings_model }
  }
  vectordb = {
    strategy        = "redis"
    distance_metric = "cosine"
    dimensions      = local.ai.semantic.dimensions
    redis           = local.redis
  }
}

# ---- Security: block jailbreaks by pattern ...
resource "konnect_ai_gateway_policy" "prompt_guard" {
  count = local.on.ai ? 1 : 0

  gateway_id   = local.gw
  enabled      = local.on.governance
  name         = "prompt-guard"
  display_name = "Jailbreak patterns"
  type         = "ai-prompt-guard"
  config = jsonencode({
    deny_patterns                  = local.ai.guardrails.blocked_patterns
    allow_all_conversation_history = false
    match_all_roles                = false
  })
  labels = local.labels
}

# ... and by meaning, however the prompt is worded.
resource "konnect_ai_gateway_policy" "semantic_prompt_guard" {
  count = local.on.ai ? 1 : 0

  gateway_id   = local.gw
  enabled      = local.on.semantic
  name         = "semantic-prompt-guard"
  display_name = "Off-limits requests, by meaning"
  type         = "ai-semantic-prompt-guard"
  config = jsonencode({
    embeddings = local.embeddings
    vectordb   = local.vectordb
    rules = {
      deny_prompts                   = local.ai.guardrails.blocked_topics
      match_all_conversation_history = false
    }
  })
  labels = local.labels
}

# ---- Privacy: PII never reaches an LLM provider ---------------------------------------
resource "konnect_ai_gateway_policy" "sanitizer" {
  count = local.on.ai ? 1 : 0

  gateway_id   = local.gw
  enabled      = local.on.governance
  name         = "pii-sanitizer"
  display_name = "Remove PII before any LLM"
  type         = "ai-sanitizer"
  config = jsonencode({
    host      = var.pii_service.host
    port      = var.pii_service.port
    scheme    = "http"
    anonymize = concat(local.ai.guardrails.pii.types, ["custom"])
    # The PII service's built-in detectors miss passport numbers like X1234567 (verified live), so TripNest's own
    # pattern catches them: one or two letters followed by 6-8 digits.
    custom_patterns              = local.ai.guardrails.pii.custom_patterns
    sanitization_mode            = "INPUT"
    redact_type                  = "placeholder"
    recover_redacted             = local.ai.guardrails.pii.restore_in_answers
    stop_on_error                = true # fail closed: no sanitizer, no LLM call
    skip_logging_sanitized_items = true
  })
  labels = local.labels
}

# ---- Cost: token budgets per plan (Keycloak group → consumer group) -------------------
# Policy scopes do the plan logic: each plan's budget is attached to its consumer group (act4-nest.tf), the fallback to
# the models, and the AI Gateway runs only the most specific one (consumer group beats model). So a traveler gets the
# travelers budget, and only callers in no plan get the fallback.
locals {
  token_budget_config = {
    for name, limit in merge(
      { for tier, plan in local.plans : tier => plan.ai_tokens_per_minute },
      { fallback = local.ai.fallback_tokens_per_minute },
      ) : name => {
      strategy             = "redis"
      sync_rate            = 0
      redis                = local.redis
      namespace            = "ai-tokens-${name}"
      hide_client_headers  = false # Nest shows the budget left under each reply
      error_hide_providers = true
      error_message        = "Your plan's AI token budget for this minute is used up."
      # One budget per caller within the plan: the agent by its consumer (API key), everyone else by the token's sub.
      # Not by IP: the plugin counts the direct connection, so everyone behind one proxy would share a budget.
      policies = [for match in [
        { type = "consumer", key = "id", partition_by = true },
        { type = "header", key = "X-Caller-Id", partition_by = true },
        ] : {
        window_type = "sliding"
        match       = [match]
        limits      = [{ limit = limit, window_size = 60, tokens_count_strategy = "total_tokens" }]
      }]
    }
  }
}

resource "konnect_ai_gateway_policy" "plan_budget" {
  for_each = local.on.ai ? local.plans : {}

  gateway_id   = local.gw
  enabled      = local.on.governance
  name         = "token-budget-${each.key}"
  display_name = "AI token budget: ${each.key} (${each.value.ai_tokens_per_minute}/min)"
  type         = "ai-rate-limiting-advanced"
  config       = jsonencode(local.token_budget_config[each.key])
  labels       = local.labels
}

resource "konnect_ai_gateway_policy" "token_budget" {
  count = local.on.ai ? 1 : 0

  gateway_id   = local.gw
  enabled      = local.on.governance
  name         = "token-budget"
  display_name = "AI token budget: callers in no plan (${local.ai.fallback_tokens_per_minute}/min)"
  type         = "ai-rate-limiting-advanced"
  config       = jsonencode(local.token_budget_config["fallback"])
  labels       = local.labels
}

# ---- Cost + speed: answer reworded repeat questions from the cache --------------------
# Nest's models only: in an agent's tool-calling loop the last message is a tool result, and a cache hit would be wrong.
resource "konnect_ai_gateway_policy" "semantic_cache" {
  count = local.on.ai ? 1 : 0

  gateway_id   = local.gw
  enabled      = local.on.semantic
  name         = "semantic-cache"
  display_name = "Answer reworded repeats from the cache"
  type         = "ai-semantic-cache"
  config = jsonencode({
    embeddings               = local.embeddings
    vectordb                 = local.vectordb
    cache_ttl                = local.ai.semantic.cache_ttl_seconds
    exact_caching            = true
    ignore_system_prompts    = true # the system prompt is the same for everyone
    ignore_assistant_prompts = true
    message_countback        = 1
  })
  labels = local.labels
}

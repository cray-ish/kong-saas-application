# =======================================================================================
# Act 5: AI goes wrong
# CISO: "Customers paste passport numbers into the chat, and someone just tried to jailbreak it."
# CFO:  "Why is our OpenAI bill so high? And what happens when OpenAI goes down?"
# Outage drill:  make act N=5 TF_ARGS="-var simulate_openai_outage=true"
# =======================================================================================

# ---- Resilience: three providers, tried in order (priority balancer) ------------------
resource "konnect_gateway_plugin_ai_proxy_advanced" "chat" {
  count = local.on.ai_governance ? 1 : 0

  control_plane_id = local.cp_id
  route            = { id = konnect_gateway_route.ai_chat[0].id }
  config = {
    balancer = local.ai_failover
    targets  = local.llm_targets
  }
  tags = local.tags
}

# ---- Security: block jailbreaks by pattern ...
resource "konnect_gateway_plugin_ai_prompt_guard" "assistant" {
  for_each = local.on.ai_governance ? local.ai_routes : {}

  control_plane_id = local.cp_id
  route            = { id = each.value }
  config = {
    deny_patterns                  = var.prompt_deny_patterns
    allow_all_conversation_history = false
    match_all_roles                = false
  }
  tags = local.tags
}

# ... and by meaning, however the prompt is worded.
resource "konnect_gateway_plugin_ai_semantic_prompt_guard" "assistant" {
  for_each = local.on.ai_governance ? local.ai_routes : {}

  control_plane_id = local.cp_id
  route            = { id = each.value }
  config = {
    embeddings = local.embeddings
    vectordb   = local.vectordb
    rules = {
      deny_prompts                   = var.semantic_deny_prompts
      match_all_conversation_history = false
    }
  }
  tags = local.tags
}

# ---- Privacy: PII never reaches an LLM provider ---------------------------------------
resource "konnect_gateway_plugin_ai_sanitizer" "assistant" {
  for_each = local.on.ai_governance ? local.ai_routes : {}

  control_plane_id = local.cp_id
  route            = { id = each.value }
  config = {
    host                         = var.pii_service.host
    port                         = var.pii_service.port
    scheme                       = "http"
    anonymize                    = var.pii_types
    sanitization_mode            = "INPUT"
    redact_type                  = "placeholder"
    recover_redacted             = var.recover_redacted
    stop_on_error                = true # fail closed: no sanitizer, no LLM call
    skip_logging_sanitized_items = true
  }
  tags = local.tags
}

# ---- Cost: token budgets per plan (Keycloak group → consumer group) -------------------
resource "konnect_gateway_plugin_ai_rate_limiting_advanced" "assistant" {
  for_each = local.on.ai_governance ? local.ai_routes : {}

  control_plane_id = local.cp_id
  route            = { id = each.value }
  config = {
    strategy             = "redis"
    sync_rate            = 0
    redis                = local.redis
    namespace            = "ai-${each.key}"
    hide_client_headers  = false
    error_hide_providers = true
    error_message        = "Your plan's AI token budget for this minute is used up."
    policies = concat(
      [
        for tier, plan in var.tiers : {
          window_type = "sliding"
          match = [
            { type = "consumer_group", key = "name", values = [tier] },
            { type = "ip", partition_by = true }, # one budget per caller IP within the plan
          ]
          limits = [{ limit = plan.tokens_per_minute, window_size = 60, tokens_count_strategy = "total_tokens" }]
        }
      ],
      [
        # No match conditions = fallback for callers in none of the plans.
        {
          window_type = "sliding"
          match       = null
          limits      = [{ limit = var.fallback_tokens_per_minute, window_size = 60, tokens_count_strategy = "total_tokens" }]
        }
      ],
    )
  }
  tags = local.tags
}

# ---- Cost + speed: answer reworded repeat questions from the cache --------------------
# Chat route only: in an agent's tool-calling loop the last message is a tool result, and a cache hit would be wrong.
resource "konnect_gateway_plugin_ai_semantic_cache" "assistant" {
  count = local.on.ai_governance ? 1 : 0

  control_plane_id = local.cp_id
  route            = { id = konnect_gateway_route.ai_chat[0].id }
  config = {
    embeddings               = local.embeddings
    vectordb                 = local.vectordb
    cache_ttl                = var.semantic_cache_ttl
    exact_caching            = true
    ignore_system_prompts    = true # the decorator's system prompt is the same for everyone
    ignore_assistant_prompts = true
    message_countback        = 1
  }
  tags = local.tags
}

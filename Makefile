.DEFAULT_GOAL := help

# The local runtime is split into stacks, one compose project each (infra/<stack>/compose.yml), all on the shared
# `tripnest` network so they reach each other by service name. Start them together (make up) or one at a time.
STACKS   := data apps identity observability llm-observability api-gateway ai-gateway
NETWORK  := tripnest
ENV_FILE := $(if $(wildcard infra/.env),--env-file infra/.env)
compose   = docker compose $(ENV_FILE) -f infra/$(1)/compose.yml
BASE_URL ?= http://localhost:8080

# Terraform runs in Docker (pinned), like the tests, and talks to Konnect over the internet. Two control planes, two
# Terraform roots: the API gateway (infra/api-gateway/kong: web app + REST APIs) and the AI Gateway
# (infra/ai-gateway/kong: LLMs + MCP). make act applies both.
# The Konnect token comes from infra/.env and is passed through the environment, so it never shows in command lines.
export TF_VAR_konnect_token := $(shell sed -n 's/^KONNECT_TOKEN=//p' infra/.env 2>/dev/null | tr -d '"'"'"' ')
# Nest's thumbs up/down go from the browser straight to Langfuse, signed with the project's public key (it can only
# add scores; the secret key never leaves the server). The web app is built with it (make up / up-apps).
export LANGFUSE_PUBLIC_KEY := $(shell sed -n 's/^LANGFUSE_PUBLIC_KEY=//p' infra/secrets/demo.env 2>/dev/null)
TF_IMAGE   := hashicorp/terraform:1.17.1
TF_RUN     := docker run --rm -u $$(id -u):$$(id -g) -e HOME=/tmp \
              -e TF_VAR_konnect_token -e TF_VAR_public_url -e TF_VAR_public_ai_url -e TF_VAR_mcp_client_api_key \
              -v "$(CURDIR)/infra:/infra"
TF         := $(TF_RUN) -w /infra/api-gateway/kong $(TF_IMAGE)
TF_AI      := $(TF_RUN) -w /infra/ai-gateway/kong $(TF_IMAGE)
AI_URL     := http://localhost:8010
DECK_IMAGE := kong/deck:v1.69.0
DP_CERT    := infra/secrets/konnect-dp.crt
DP_KEY     := infra/secrets/konnect-dp.key
reverse     = $(if $(1),$(call reverse,$(wordlist 2,$(words $(1)),$(1))) $(firstword $(1)))

help: ## Show available commands
	@grep -E '^[a-zA-Z_%-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

secrets: ## Create this laptop's demo passwords + client secrets and render the Keycloak realm (safe to re-run)
	@python3 infra/scripts/demo_secrets.py

passwords: ## Show the demo logins (from infra/secrets/demo.env)
	@echo "Demo users (alice, ben, mallory, dev-globetrotter, dev-skyhigh): $$(sed -n 's/^DEMO_USER_PASSWORD=//p' infra/secrets/demo.env)"
	@echo "Keycloak admin (http://localhost:8180/auth/admin): admin / $$(sed -n 's/^KC_BOOTSTRAP_ADMIN_PASSWORD=//p' infra/secrets/demo.env)"
	@echo "Grafana admin (http://localhost:3000): admin / $$(sed -n 's/^GF_SECURITY_ADMIN_PASSWORD=//p' infra/secrets/demo.env)"
	@echo "pgAdmin (http://localhost:5050): admin@tripnest.dev / $$(sed -n 's/^PGADMIN_DEFAULT_PASSWORD=//p' infra/secrets/demo.env)"
	@echo "Langfuse (http://localhost:3300): admin@tripnest.dev / $$(sed -n 's/^LANGFUSE_ADMIN_PASSWORD=//p' infra/secrets/demo.env)"

# --- Local stacks (infra/<stack>/compose.yml) ----------------------------------------------

network: ## Create the shared Docker network the stacks join (done by every up-* target)
	@docker network inspect $(NETWORK) >/dev/null 2>&1 || docker network create $(NETWORK) >/dev/null

up: up-data up-apps up-identity up-observability ## Start data, apps, identity and observability (the gateways are separate)
	@echo "\nTripNest is starting → $(BASE_URL)  ·  Grafana http://localhost:3000  ·  Jaeger http://localhost:16686"
	@echo "The gateways are separate: make act N=1 && make kong-up ai-up   (make ps to watch health)"

up-data: secrets network ## Start PostgreSQL, Redis, pgAdmin and Redis Insight and wait until they are ready
	$(call compose,data) up -d --wait

up-apps: up-data ## Build and start the flights, hotels and bookings services and the web front end
	$(call compose,apps) up -d --build

up-identity: secrets network ## Start Keycloak
	$(call compose,identity) up -d

up-observability: secrets network ## Start the OTel Collector, Jaeger, Loki, Prometheus and Grafana
	$(call compose,observability) up -d

up-llm-observability: secrets network ## Start Langfuse: every LLM call through the AI Gateway → http://localhost:3300
	$(call compose,llm-observability) up -d --wait
	@echo "Model prices for Langfuse (from infra/tripnest.yaml):" && python3 infra/llm-observability/model_prices.py
	@echo "Langfuse → http://localhost:3300  (login: make passwords)"

up-api-gateway: kong-up ## Same as make kong-up

up-ai-gateway: ai-up ## Same as make ai-up

down: ## Stop every stack (keeps data)
	@for s in $(call reverse,$(STACKS)); do $(call compose,$$s) down; done
	@docker network rm $(NETWORK) >/dev/null 2>&1 || true

down-%: ## Stop one stack (keeps data): make down-observability
	$(call compose,$*) down

clean: ## Stop every stack and delete all data
	@for s in $(call reverse,$(STACKS)); do $(call compose,$$s) down -v; done
	@docker network rm $(NETWORK) >/dev/null 2>&1 || true

ps: ## Show containers and health, stack by stack
	@for s in $(STACKS); do echo "\033[36m$$s\033[0m"; $(call compose,$$s) ps; echo; done

logs: ## Follow logs of every stack (make logs-<stack> for one)
	@trap 'kill 0' INT TERM; for s in $(STACKS); do $(call compose,$$s) logs -f --tail=50 & done; wait

logs-%: ## Follow logs of one stack: make logs-apps
	$(call compose,$*) logs -f --tail=50

reset: ## Delete all bookings and re-seed flights + hotels (for rehearsals)
	$(call compose,apps) run --rm bookings-init python -m app.cli reset
	$(call compose,apps) run --rm flights-init python -m app.cli reset
	$(call compose,apps) run --rm hotels-init python -m app.cli reset

test: ## Run unit tests (in a throwaway Python container)
	docker run --rm -v "$(CURDIR)/apps/backend:/src:ro" -w /src/bookings -e PYTHONDONTWRITEBYTECODE=1 python:3.13-slim \
		sh -c "mkdir -p /tmp/common && cp -r /src/common/pyproject.toml /src/common/tripnest_common /tmp/common/ \
		&& pip install -q --root-user-action=ignore /tmp/common -r requirements.txt pytest \
		&& python -m pytest -q -p no:cacheprovider tests"

web-test: ## Run the web app unit tests (Nest chat: messages, Kong's reply headers, errors, rendering)
	docker run --rm -v "$(CURDIR)/apps/frontend/web:/src:ro" -w /src node:24-slim sh -c 'node --test tests/*.test.ts'

smoke: ## End-to-end check against the running stack
	BASE_URL=$(BASE_URL) ./infra/scripts/smoke.sh

web-dev: ## Run the front end with hot reload (services must be up)
	cd apps/frontend/web && npm install && npm run dev

# --- Kong configuration in Konnect (Terraform: infra/api-gateway/kong, infra/ai-gateway/kong) ---

kong-generate: ## Generate services + routes from the OpenAPI specs (openapi2kong → kong2tf)
	DECK_IMAGE=$(DECK_IMAGE) ./infra/api-gateway/kong/apiops/generate.sh
	$(TF) fmt openapi.generated.tf >/dev/null

kong-init: ## Download the Konnect Terraform provider (both gateways)
	$(TF) init -input=false
	$(TF_AI) init -input=false

konnect-cert: ## Create the local data plane's key + certificate (once; the key never leaves this laptop)
	@mkdir -p infra/secrets
	@if [ -f $(DP_CERT) ]; then echo "Data plane certificate already exists ($(DP_CERT))"; else \
	  openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:secp384r1 -nodes -days 1095 \
	    -subj "/CN=kong_clustering" -keyout $(DP_KEY) -out $(DP_CERT) 2>/dev/null \
	  && chmod 600 $(DP_KEY) && echo "Created $(DP_CERT) and $(DP_KEY)"; fi

kong-validate: konnect-cert kong-generate kong-init ## Regenerate from the specs, then check all 7 acts on both gateways (offline)
	$(TF) fmt -check -diff
	$(TF) validate
	$(TF_AI) fmt -check -diff
	$(TF_AI) validate
	@for a in 1 2 3 4 5 6 7; do \
	  $(TF) plan -input=false -refresh=false -lock=false -var act=$$a >/dev/null \
	  && $(TF_AI) plan -input=false -refresh=false -lock=false -var act=$$a -var mcp_client_api_key=validate >/dev/null \
	    && echo "  act $$a ok (API gateway + AI Gateway)" || exit 1; \
	done

act: konnect-cert ## Put both gateways (in Konnect) into an act's state: make act N=5 [AI_ARGS="-var simulate_outage=deepseek"]
	@test -n "$(N)" || { echo "usage: make act N=<1-7> [TF_ARGS=... for the API gateway] [AI_ARGS=... for the AI Gateway]"; exit 1; }
	@test -n "$$TF_VAR_konnect_token" || { echo "Add KONNECT_TOKEN=kpat_... to infra/.env first"; exit 1; }
	@python3 infra/scripts/konnect_sync.py snapshot
	$(TF) apply -input=false -auto-approve -var act=$(N) $(TF_ARGS)
	$(TF_AI) apply -input=false -auto-approve -var act=$(N) $(AI_ARGS)
	@python3 infra/scripts/konnect_sync.py wait
	@if [ $(N) -ge 4 ] && docker ps --format '{{.Names}}' | grep -q '^tripnest-ai-gateway-ai-gateway-1$$'; then \
	  printf "Waiting for the AI Gateway to receive its configuration"; \
	  for i in $$(seq 1 30); do \
	    if [ "$$(curl -s -o /dev/null -w '%{http_code}' $(AI_URL)/ai/models)" = "200" ]; then echo " received."; break; fi; \
	    printf "."; sleep 2; [ $$i -eq 30 ] && echo " not yet: check 'docker logs tripnest-ai-gateway-ai-gateway-1'"; \
	  done; true; fi

kong-plan: konnect-cert ## Show what an act would change in Konnect, on both gateways: make kong-plan N=4
	@test -n "$(N)" || { echo "usage: make kong-plan N=<1-7>"; exit 1; }
	$(TF) plan -input=false -var act=$(N) $(TF_ARGS)
	$(TF_AI) plan -input=false -var act=$(N) $(AI_ARGS)

kong-up: network ## Start the API gateway's data plane, connected to Konnect (after make act N=…)
	@$(TF) output -json data_plane_env > infra/secrets/konnect-dp.json 2>/dev/null \
	  || { echo "No control plane yet: run make act N=1 first"; exit 1; }
	@python3 -c 'import json; print("\n".join(f"{k}={v}" for k, v in json.load(open("infra/secrets/konnect-dp.json")).items()))' \
	  > infra/secrets/konnect-dp.env
	@KONNECT_DP_CERT="$$(cat $(DP_CERT))" KONNECT_DP_KEY="$$(cat $(DP_KEY))" $(call compose,api-gateway) up -d
	@printf "Waiting for Kong to receive its configuration from Konnect"
	@for i in $$(seq 1 45); do \
	  code=$$(curl -s -o /dev/null -w '%{http_code}' http://localhost:8000/); \
	  if [ "$$code" != "404" ] && [ "$$code" != "000" ]; then echo " ready."; break; fi; printf "."; sleep 2; \
	  if [ $$i -eq 45 ]; then echo " still no routes after 90s: check 'docker logs tripnest-api-gateway-kong-1'"; fi; \
	done
	@echo "API gateway → http://localhost:8000  (Konnect › Gateway Manager › tripnest)"

kong-down: ## Stop the API gateway's data plane (the configuration stays in Konnect)
	$(call compose,api-gateway) down

ai-up: network ## Start the AI Gateway's data plane and the PII service, connected to Konnect (after make act N=…)
	@$(TF_AI) output -json data_plane_env > infra/secrets/ai-gateway-dp.json 2>/dev/null \
	  || { echo "No AI Gateway yet: run make act N=1 first"; exit 1; }
	@python3 -c 'import json; print("\n".join(f"{k}={v}" for k, v in json.load(open("infra/secrets/ai-gateway-dp.json")).items()))' \
	  > infra/secrets/ai-gateway-dp.env
	@KONNECT_DP_CERT="$$(cat $(DP_CERT))" KONNECT_DP_KEY="$$(cat $(DP_KEY))" $(call compose,ai-gateway) up -d
	@printf "Waiting for the AI Gateway data plane"
	@for i in $$(seq 1 45); do \
	  code=$$(curl -s -o /dev/null -w '%{http_code}' $(AI_URL)/); \
	  if [ "$$code" != "000" ]; then echo " up."; break; fi; printf "."; sleep 2; \
	  if [ $$i -eq 45 ]; then echo " not up after 90s: check 'docker logs tripnest-ai-gateway-ai-gateway-1'"; fi; \
	done
	@echo "AI Gateway → $(AI_URL)  (Konnect › AI Gateway › tripnest-ai)"

ai-down: ## Stop the AI Gateway's data plane (the configuration stays in Konnect)
	$(call compose,ai-gateway) down

kong-destroy: ## Remove everything Terraform created in Konnect, including both control planes
	$(TF_AI) destroy -input=false -auto-approve
	$(TF) destroy -input=false -auto-approve

specs: ## Re-export the services' OpenAPI specs into infra/api-gateway/kong/specs (oas-validation uses them)
	docker run --rm -e OWNER=$$(id -u):$$(id -g) \
		-v "$(CURDIR)/apps/backend:/src:ro" -v "$(CURDIR)/infra/api-gateway/kong/specs:/out" \
		-v "$(CURDIR)/infra/scripts/export-specs.sh:/export-specs.sh:ro" \
		python:3.13-slim sh /export-specs.sh

# --- Konnect Metering & Billing (infra/billing, from the billing section of infra/tripnest.yaml) --------------------
# Not part of the acts: the catalog (meters, features, plans, customers, subscriptions) is created once and carries
# the usage history and invoices. Terraform and kongctl can't manage it, so these scripts call Konnect's API.

billing: ## Create or update the billing catalog in Konnect: meters, features, plans, customers, subscriptions
	@infra/billing/billing.sh apply

billing-status: ## Show the billing catalog in Konnect and anything missing or out of date
	@infra/billing/billing.sh status

billing-archive: ## Stop selling the plans (no new subscriptions); current customers keep running
	@infra/billing/billing.sh archive

billing-destroy: ## Cancel subscriptions, delete customers, archive + delete plans, delete features and meters (asks first)
	@infra/billing/billing.sh destroy

# --- Demo traffic: personas (Locust) and AI attacks (promptfoo), see demo/README.md -------------------------------

SCENARIO ?= baseline
DURATION ?= 60s
USERS    ?= 30
LABEL    ?= $(shell date +%H:%M)
DEMO      = docker compose -f demo/compose.yml

load: network ## Locust web UI → http://localhost:8089: pick the personas for the act you're showing
	$(DEMO) up -d locust
	@echo "Locust → http://localhost:8089   (personas: demo/load/locustfile.py; make load-stop when done)"

load-stop: ## Stop the Locust web UI
	$(DEMO) stop locust

attack: network ## One act's personas without the UI, then a summary: make attack SCENARIO=act2 [DURATION=60s USERS=30]
	@demo/attack.sh $(SCENARIO) $(DURATION) $(USERS)

redteam: network ## Send the AI attack suite to Nest through the AI Gateway: make redteam [LABEL="act 5"]
	@demo/redteam.sh "$(LABEL)"

redteam-view: network ## promptfoo's results viewer → http://localhost:15500 (every make redteam run, side by side)
	$(DEMO) --profile redteam up -d promptfoo
	@echo "promptfoo → http://localhost:15500"

# --- Slides ------------------------------------------------------------------------------

slides: ## Present the deck offline → http://127.0.0.1:8765/presenter.html (S = notes, F = fullscreen)
	@echo "Presenting → http://127.0.0.1:8765/presenter.html   (Ctrl+C to stop)"
	python3 -m http.server 8765 --bind 127.0.0.1 --directory slides

slides-build: ## Regenerate slides/slides.excalidraw from slides/build.py
	python3 slides/build.py

.PHONY: help secrets passwords network up up-data up-apps up-identity up-observability up-llm-observability up-api-gateway up-ai-gateway down clean ps logs reset test web-test smoke web-dev slides slides-build kong-generate kong-init \
	konnect-cert kong-validate act kong-plan kong-up kong-down ai-up ai-down kong-destroy specs \
	billing billing-status billing-archive billing-destroy load load-stop attack redteam redteam-view

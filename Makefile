.DEFAULT_GOAL := help

# The local runtime is split into stacks, one compose project each (infra/<stack>/compose.yml), all on the shared
# `tripnest` network so they reach each other by service name. Start them together (make up) or one at a time.
STACKS   := data apps identity observability gateway
NETWORK  := tripnest
ENV_FILE := $(if $(wildcard infra/.env),--env-file infra/.env)
compose   = docker compose $(ENV_FILE) -f infra/$(1)/compose.yml
BASE_URL ?= http://localhost:8080

# Terraform runs in Docker (pinned), like the tests, and talks to Konnect (the control plane) over the internet.
# The Konnect token comes from infra/.env and is passed through the environment, so it never shows in command lines.
export TF_VAR_konnect_token := $(shell sed -n 's/^KONNECT_TOKEN=//p' infra/.env 2>/dev/null | tr -d '"'"'"' ')
TF_IMAGE   := hashicorp/terraform:1.17.1
TF_RUN     := docker run --rm -u $$(id -u):$$(id -g) -e HOME=/tmp \
              -e TF_VAR_konnect_token -e TF_VAR_public_url -e TF_VAR_mcp_client_api_key \
              -v "$(CURDIR)/infra:/infra" -w /infra/gateway/kong
TF         := $(TF_RUN) $(TF_IMAGE)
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

# --- Local stacks (infra/<stack>/compose.yml) ----------------------------------------------

network: ## Create the shared Docker network the stacks join (done by every up-* target)
	@docker network inspect $(NETWORK) >/dev/null 2>&1 || docker network create $(NETWORK) >/dev/null

up: up-data up-apps up-identity up-observability ## Start data, apps, identity and observability (Kong is separate: make kong-up)
	@echo "\nTripNest is starting → $(BASE_URL)  ·  Grafana http://localhost:3000  ·  Jaeger http://localhost:16686"
	@echo "Kong is separate: make act N=1 && make kong-up   (make ps to watch health)"

up-data: network ## Start PostgreSQL and wait until it is healthy
	$(call compose,data) up -d --wait

up-apps: up-data ## Build and start the flights, hotels and bookings services and the web front end
	$(call compose,apps) up -d --build

up-identity: secrets network ## Start Keycloak
	$(call compose,identity) up -d

up-observability: secrets network ## Start the OTel Collector, Jaeger, Loki, Prometheus and Grafana
	$(call compose,observability) up -d

up-gateway: kong-up ## Same as make kong-up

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

web-test: ## Run the web app unit tests (smart-search parsing)
	docker run --rm -v "$(CURDIR)/apps/frontend/web:/src:ro" -w /src node:24-slim sh -c 'node --test tests/*.test.ts'

smoke: ## End-to-end check against the running stack
	BASE_URL=$(BASE_URL) ./infra/scripts/smoke.sh

web-dev: ## Run the front end with hot reload (services must be up)
	cd apps/frontend/web && npm install && npm run dev

# --- Kong configuration (Terraform, infra/gateway/kong) ----------------------------------

kong-generate: ## Generate services + routes from the OpenAPI specs (openapi2kong → kong2tf)
	DECK_IMAGE=$(DECK_IMAGE) ./infra/gateway/kong/apiops/generate.sh
	$(TF) fmt openapi.generated.tf >/dev/null

kong-init: ## Download the Kong Terraform provider
	$(TF) init -input=false

konnect-cert: ## Create the local data plane's key + certificate (once; the key never leaves this laptop)
	@mkdir -p infra/secrets
	@if [ -f $(DP_CERT) ]; then echo "Data plane certificate already exists ($(DP_CERT))"; else \
	  openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:secp384r1 -nodes -days 1095 \
	    -subj "/CN=kong_clustering" -keyout $(DP_KEY) -out $(DP_CERT) 2>/dev/null \
	  && chmod 600 $(DP_KEY) && echo "Created $(DP_CERT) and $(DP_KEY)"; fi

kong-validate: konnect-cert kong-generate kong-init ## Regenerate from the specs, then check all 7 acts (offline)
	$(TF) fmt -check -diff
	$(TF) validate
	@for a in 1 2 3 4 5 6 7; do \
	  $(TF) plan -input=false -refresh=false -lock=false -var act=$$a -var mcp_client_api_key=validate >/dev/null \
	    && echo "  act $$a ok" || exit 1; \
	done

act: konnect-cert ## Put Kong (in Konnect) into an act's state: make act N=3 [TF_ARGS="-var ai_provider=deepseek"]
	@test -n "$(N)" || { echo "usage: make act N=<1-7> [TF_ARGS=...]"; exit 1; }
	@test -n "$$TF_VAR_konnect_token" || { echo "Add KONNECT_TOKEN=kpat_... to infra/.env first"; exit 1; }
	@python3 infra/scripts/konnect_sync.py snapshot
	$(TF) apply -input=false -auto-approve -var act=$(N) $(TF_ARGS)
	@python3 infra/scripts/konnect_sync.py wait

kong-plan: konnect-cert ## Show what an act would change in Konnect: make kong-plan N=4
	@test -n "$(N)" || { echo "usage: make kong-plan N=<1-7>"; exit 1; }
	$(TF) plan -input=false -var act=$(N) $(TF_ARGS)

kong-up: network ## Start the gateway stack: Kong data plane (connected to Konnect, after make act N=…), Redis, PII service
	@$(TF) output -json data_plane_env > infra/secrets/konnect-dp.json 2>/dev/null \
	  || { echo "No control plane yet: run make act N=1 first"; exit 1; }
	@python3 -c 'import json; print("\n".join(f"{k}={v}" for k, v in json.load(open("infra/secrets/konnect-dp.json")).items()))' \
	  > infra/secrets/konnect-dp.env
	@KONNECT_DP_CERT="$$(cat $(DP_CERT))" KONNECT_DP_KEY="$$(cat $(DP_KEY))" $(call compose,gateway) up -d
	@printf "Waiting for Kong to receive its configuration from Konnect"
	@for i in $$(seq 1 45); do \
	  code=$$(curl -s -o /dev/null -w '%{http_code}' http://localhost:8000/); \
	  if [ "$$code" != "404" ] && [ "$$code" != "000" ]; then echo " ready."; break; fi; printf "."; sleep 2; \
	  if [ $$i -eq 45 ]; then echo " still no routes after 90s: check 'docker logs tripnest-gateway-kong-1'"; fi; \
	done
	@echo "Kong data plane → http://localhost:8000  (Konnect › Gateway Manager › tripnest)"

kong-down: ## Stop the gateway stack (the configuration stays in Konnect)
	$(call compose,gateway) down

kong-destroy: ## Remove everything Terraform created in Konnect, including the control plane
	$(TF) destroy -input=false -auto-approve

specs: ## Re-export the services' OpenAPI specs into infra/gateway/kong/specs (oas-validation uses them)
	docker run --rm -e OWNER=$$(id -u):$$(id -g) \
		-v "$(CURDIR)/apps/backend:/src:ro" -v "$(CURDIR)/infra/gateway/kong/specs:/out" \
		-v "$(CURDIR)/infra/scripts/export-specs.sh:/export-specs.sh:ro" \
		python:3.13-slim sh /export-specs.sh

# --- Slides ------------------------------------------------------------------------------

slides: ## Present the deck offline → http://127.0.0.1:8765/presenter.html (S = notes, F = fullscreen)
	@echo "Presenting → http://127.0.0.1:8765/presenter.html   (Ctrl+C to stop)"
	python3 -m http.server 8765 --bind 127.0.0.1 --directory slides

slides-build: ## Regenerate slides/slides.excalidraw from slides/build.py
	python3 slides/build.py

.PHONY: help secrets passwords network up up-data up-apps up-identity up-observability up-gateway down clean ps logs reset test web-test smoke web-dev slides slides-build kong-generate kong-init \
	konnect-cert kong-validate act kong-plan kong-up kong-down kong-destroy specs

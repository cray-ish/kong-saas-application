.DEFAULT_GOAL := help
COMPOSE := docker compose -f infra/docker-compose.yml
BASE_URL ?= http://localhost:8080

# Terraform runs in Docker (pinned), like the tests. act/kong-plan/kong-destroy join the compose network to reach kong:8001.
TF_IMAGE   := hashicorp/terraform:1.17.1
TF_NETWORK ?= tripnest_default
TF_RUN     := docker run --rm -u $$(id -u):$$(id -g) -e HOME=/tmp \
              -e TF_VAR_public_url -e TF_VAR_mcp_client_api_key -e TF_VAR_kong_admin_token \
              -v "$(CURDIR)/infra/kong:/w" -w /w
TF         := $(TF_RUN) $(TF_IMAGE)
TF_KONG    := $(TF_RUN) --network $(TF_NETWORK) $(TF_IMAGE)
DECK_IMAGE := kong/deck:v1.69.0

help: ## Show available commands
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}'

up: ## Build and start the whole stack (http://localhost:8080)
	$(COMPOSE) up -d --build
	@echo "\nTripNest is starting → $(BASE_URL)  (make ps to watch health)"

down: ## Stop the stack (keeps data)
	$(COMPOSE) down

clean: ## Stop the stack and delete all data
	$(COMPOSE) down -v

ps: ## Show containers and health
	$(COMPOSE) ps

logs: ## Follow logs of all services
	$(COMPOSE) logs -f --tail=50

reset: ## Delete all bookings and re-seed flights + hotels (for rehearsals)
	$(COMPOSE) run --rm bookings-init python -m app.cli reset
	$(COMPOSE) run --rm flights-init python -m app.cli reset
	$(COMPOSE) run --rm hotels-init python -m app.cli reset

test: ## Run unit tests (in a throwaway Python container)
	docker run --rm -v "$(CURDIR)/apps/backend:/src:ro" -w /src/bookings -e PYTHONDONTWRITEBYTECODE=1 python:3.13-slim \
		sh -c "mkdir -p /tmp/common && cp -r /src/common/pyproject.toml /src/common/tripnest_common /tmp/common/ \
		&& pip install -q --root-user-action=ignore /tmp/common -r requirements.txt pytest \
		&& python -m pytest -q -p no:cacheprovider tests"

smoke: ## End-to-end check against the running stack
	BASE_URL=$(BASE_URL) ./infra/scripts/smoke.sh

web-dev: ## Run the front end with hot reload (services must be up)
	cd apps/frontend/web && npm install && npm run dev

# --- Kong configuration (Terraform, infra/kong) ------------------------------------------

kong-generate: ## Generate services + routes from the OpenAPI specs (openapi2kong → kong2tf)
	DECK_IMAGE=$(DECK_IMAGE) ./infra/kong/apiops/generate.sh
	$(TF) fmt openapi.generated.tf >/dev/null

kong-init: ## Download the Kong Terraform provider
	$(TF) init -input=false

kong-validate: kong-generate kong-init ## Regenerate from the specs, then check all 6 acts (no running Kong needed)
	$(TF) fmt -check -diff
	$(TF) validate
	@for a in 1 2 3 4 5 6; do \
	  $(TF) plan -input=false -refresh=false -lock=false -var act=$$a -var mcp_client_api_key=validate >/dev/null \
	    && echo "  act $$a ok" || exit 1; \
	done

act: ## Put Kong into an act's state: make act N=3 [TF_ARGS="-var ai_provider=deepseek"]
	@test -n "$(N)" || { echo "usage: make act N=<1-6> [TF_ARGS=...]"; exit 1; }
	$(TF_KONG) apply -input=false -auto-approve -var act=$(N) $(TF_ARGS)

kong-plan: ## Show what an act would change: make kong-plan N=4
	@test -n "$(N)" || { echo "usage: make kong-plan N=<1-6>"; exit 1; }
	$(TF_KONG) plan -input=false -var act=$(N) $(TF_ARGS)

kong-destroy: ## Remove everything Terraform created in Kong
	$(TF_KONG) destroy -input=false -auto-approve

specs: ## Re-export the services' OpenAPI specs into infra/kong/specs (oas-validation uses them)
	docker run --rm -e OWNER=$$(id -u):$$(id -g) \
		-v "$(CURDIR)/apps/backend:/src:ro" -v "$(CURDIR)/infra/kong/specs:/out" \
		-v "$(CURDIR)/infra/scripts/export-specs.sh:/export-specs.sh:ro" \
		python:3.13-slim sh /export-specs.sh

.PHONY: help up down clean ps logs reset test smoke web-dev kong-generate kong-init kong-validate act kong-plan kong-destroy specs

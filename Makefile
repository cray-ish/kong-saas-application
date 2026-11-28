.DEFAULT_GOAL := help
COMPOSE := docker compose
BASE_URL ?= http://localhost:8080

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
	docker run --rm -v "$(CURDIR)/services:/src" -w /src/bookings python:3.13-slim \
		sh -c "pip install -q --root-user-action=ignore /src/common -r requirements.txt pytest && python -m pytest -q tests"

smoke: ## End-to-end check against the running stack
	BASE_URL=$(BASE_URL) ./scripts/smoke.sh

web-dev: ## Run the front end with hot reload (services must be up)
	cd web && npm install && npm run dev

.PHONY: help up down clean ps logs reset test smoke web-dev

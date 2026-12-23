.DEFAULT_GOAL := help
COMPOSE := docker compose
API := $(COMPOSE) exec -T api
WEB := $(COMPOSE) exec -T web
API_PORT ?= 8000
WEB_PORT ?= 5173
export API_PORT WEB_PORT

help: ## List targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  %-12s %s\n", $$1, $$2}'

# Images are rebuilt only when a Dockerfile or a dependency manifest changes; source edits
# hot-reload. package-lock.json is deliberately not listed: the web container's
# `npm install` rewrites it, which would rebuild (and restart) on every `make up`.
.build-stamp: backend/Dockerfile backend/pyproject.toml backend/uv.lock frontend/Dockerfile frontend/package.json
	$(COMPOSE) build
	@touch $@

up: .build-stamp ## Start the dev stack (hot reload) and wait until healthy
	$(COMPOSE) up -d --wait

down: ## Stop the dev stack (keeps the database volume)
	$(COMPOSE) down

reset: ## Stop the dev stack and delete its database
	$(COMPOSE) down -v

logs: ## Follow logs
	$(COMPOSE) logs -f

health: ## Exit 0 when API, database, and UI are all serving
	@curl -fsS http://localhost:$(API_PORT)/healthz >/dev/null && curl -fsS http://localhost:$(WEB_PORT)/ >/dev/null && echo healthy

test: up ## Run backend and frontend tests inside the dev containers
	$(API) pytest -q
	$(WEB) npm test

lint: up ## Lint, format-check, and type-check
	$(API) ruff check .
	$(API) ruff format --check .
	$(WEB) npm run lint

fmt: up ## Auto-format the backend
	$(API) ruff check --fix .
	$(API) ruff format .

migrate: up ## Apply database migrations
	$(API) alembic upgrade head

migration: up ## Create a migration: make migration name="add widgets"
	$(API) alembic revision --autogenerate -m "$(name)"

psql: ## Open psql on the dev database
	$(COMPOSE) exec db psql -U outpost outpost

prod-build: ## Build the production images (same Dockerfiles, `prod` target)
	docker build -t outpost-api:local --target prod backend
	docker build -t outpost-web:local --target prod frontend

.PHONY: help up down reset logs health test lint fmt migrate migration psql prod-build

# ============================================
# Chetak Trading Platform - Makefile
# ============================================

COMPOSE := docker compose -f infrastructure/docker/docker-compose.yml
COMPOSE_DEV := $(COMPOSE) -f infrastructure/docker/docker-compose.dev.yml
COMPOSE_PROD := $(COMPOSE) -f infrastructure/docker/docker-compose.prod.yml

.PHONY: help up down dev infra-up infra-down test lint proto migrate clean ci test-all test-frontend

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-15s\033[0m %s\n", $$1, $$2}'

# ---- Docker Compose ----

up: ## Start all services
	$(COMPOSE) up -d

down: ## Stop all services
	$(COMPOSE) down

dev: ## Start in development mode with hot-reload
	$(COMPOSE_DEV) up -d

infra-up: ## Start infrastructure only (timescaledb, redis, kafka)
	$(COMPOSE) up -d timescaledb redis kafka kafka-init

infra-down: ## Stop infrastructure
	$(COMPOSE) stop timescaledb redis kafka

logs: ## Follow all service logs
	$(COMPOSE) logs -f

status: ## Show service status
	$(COMPOSE) ps

restart: ## Restart all services
	$(COMPOSE) restart

# ---- Build ----

build: ## Build all Docker images
	$(COMPOSE) build

build-no-cache: ## Build without cache
	$(COMPOSE) build --no-cache

# ---- Testing ----

test: ## Run service tests (569 tests across 4 services)
	cd services/backend && python -m pytest tests/ -v --ignore=tests/integration
	cd services/strategy-engine && python -m pytest tests/ -v
	cd services/feed-processor && python -m pytest tests/ -v
	cd services/simulation && python -m pytest tests/ -v

test-backend: ## Run backend tests (202 tests)
	cd services/backend && python -m pytest tests/ -v --ignore=tests/integration

test-engine: ## Run strategy-engine tests (300 tests)
	cd services/strategy-engine && python -m pytest tests/ -v

test-feed: ## Run feed-processor tests (42 tests)
	cd services/feed-processor && python -m pytest tests/ -v

test-simulation: ## Run simulation tests (25 tests)
	cd services/simulation && python -m pytest tests/ -v

test-packages: ## Run shared package tests (282 tests across 10 packages)
	cd packages/chetak-models && python -m pytest tests/ -v
	cd packages/chetak-config-common && python -m pytest tests/ -v
	cd packages/chetak-features && python -m pytest tests/ -v
	cd packages/chetak-strategies && python -m pytest tests/ -v
	cd packages/chetak-broker-common && python -m pytest tests/ -v
	cd packages/chetak-risk-common && python -m pytest tests/ -v
	cd packages/chetak-analytics-common && python -m pytest tests/ -v
	cd packages/chetak-events && python -m pytest tests/ -v
	cd packages/chetak-infra-common && python -m pytest tests/ -v
	cd packages/chetak-projections && python -m pytest tests/ -v

test-frontend: ## Run frontend tests (249 tests)
	cd services/frontend && npx vitest run

test-all: test test-packages test-frontend ## Run ALL tests (1100 across 15 suites)
	@echo "All test suites complete."

test-quick: ## Run all tests in quiet mode
	cd services/backend && python -m pytest tests/ -q --ignore=tests/integration
	cd services/strategy-engine && python -m pytest tests/ -q
	cd services/feed-processor && python -m pytest tests/ -q
	cd services/simulation && python -m pytest tests/ -q
	cd packages/chetak-models && python -m pytest tests/ -q
	cd packages/chetak-config-common && python -m pytest tests/ -q
	cd packages/chetak-features && python -m pytest tests/ -q
	cd packages/chetak-strategies && python -m pytest tests/ -q
	cd packages/chetak-broker-common && python -m pytest tests/ -q
	cd packages/chetak-risk-common && python -m pytest tests/ -q
	cd packages/chetak-analytics-common && python -m pytest tests/ -q
	cd packages/chetak-events && python -m pytest tests/ -q
	cd packages/chetak-infra-common && python -m pytest tests/ -q
	cd packages/chetak-projections && python -m pytest tests/ -q
	cd services/frontend && npx vitest run

test-integration: ## Run integration tests (requires Docker DB)
	python -m pytest tests/integration/ -v

ci: ## Run full local CI pipeline (lint + QCLAW + all 1100 tests)
	bash scripts/ci-local.sh

# ---- Code Quality ----

lint: ## Run all linters
	ruff check --config pyproject.toml services/ packages/

lint-fix: ## Auto-fix lint errors
	ruff check --fix --config pyproject.toml services/ packages/

typecheck: ## Run mypy type checking
	cd services/feed-processor && mypy src/
	cd services/strategy-engine && mypy src/
	cd services/backend && mypy src/

# ---- Protobuf ----

proto: ## Generate gRPC Python stubs for all services
	python scripts/generate_protos.py

# ---- Database ----

migrate: ## Run database migrations
	cd services/backend && alembic upgrade head

migrate-create: ## Create a new migration (usage: make migrate-create MSG="description")
	cd services/backend && alembic revision --autogenerate -m "$(MSG)"

# ---- Cleanup ----

clean: ## Remove all containers, volumes, and generated files
	$(COMPOSE) down -v --remove-orphans
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .pytest_cache -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .mypy_cache -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .ruff_cache -exec rm -rf {} + 2>/dev/null || true

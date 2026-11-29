#!/usr/bin/env make
# SchemaSentinel development targets.

.DEFAULT_GOAL := help

.PHONY: help dev-up dev-down backend-install backend-test backend-lint alembic frontend-install frontend-test frontend-check seed-demo ci

help:
	@grep -E '^[a-zA-Z0-9_-]+:.*?## ' $(MAKEFILE_LIST) | sed 's/:.*## /: /'

dev-up: ## Start the full stack
	docker compose up --build

dev-down: ## Stop the stack and remove volumes
	docker compose down -v

backend-install: ## Install backend dependencies
	python3.12 -m venv backend/.venv 2>/dev/null || python -m venv backend/.venv
	backend/.venv/bin/pip install -e 'backend[dev]' 2>/dev/null || backend/.venv/Scripts/python -m pip install -e 'backend[dev]'

backend-test: ## Run backend tests with coverage
	cd backend && (.venv/bin/python || .venv/Scripts/python) -m pytest --cov=app --cov-report=term-missing --cov-fail-under=80

backend-lint: ## Run Ruff and mypy
	cd backend && (.venv/bin/python || .venv/Scripts/python) -m ruff check . && (.venv/bin/python || .venv/Scripts/python) -m ruff format --check . && (.venv/bin/python || .venv/Scripts/python) -m mypy app

alembic: ## Apply metadata migrations
	cd backend && (.venv/bin/alembic || .venv/Scripts/alembic) upgrade head

frontend-install: ## Install frontend dependencies
	cd frontend && npm ci

frontend-test: ## Run frontend unit tests
	cd frontend && npm run test

frontend-check: ## Lint, typecheck, test and build frontend
	cd frontend && npm run lint && npm run typecheck && npm run test && npm run build

seed-demo: ## Load demo PostgreSQL and MySQL data
	docker compose exec -T demo-postgres psql -U demo -d demo -f /docker-entrypoint-initdb.d/01_schema.sql
	docker compose exec -T demo-mysql mysql -uroot -pdemo-root demo < demo/mysql/01_schema.sql

ci: backend-lint backend-test frontend-check ## Full local CI

#!/usr/bin/env make
# SchemaSentinel development targets.

.DEFAULT_GOAL := help

COVERAGE_REPORTS := backend/coverage-reports

.PHONY: help dev-up dev-down backend-install backend-test backend-test-integration coverage-report coverage-report-unit coverage-report-integration backend-lint alembic frontend-install frontend-test frontend-check seed-demo smoke secret-scan ci test-integration

help:
	@grep -E '^[a-zA-Z0-9_-]+:.*?## ' $(MAKEFILE_LIST) | sed 's/:.*## /: /'

dev-up: ## Start the full stack
	docker compose up --build

dev-down: ## Stop the stack and remove volumes
	docker compose down -v

backend-install: ## Install backend dependencies
	python3.12 -m venv backend/.venv 2>/dev/null || python -m venv backend/.venv
	backend/.venv/bin/pip install -e 'backend[dev]' 2>/dev/null || backend/.venv/Scripts/python -m pip install -e 'backend[dev]'

backend-test: ## Run backend unit and SQLite API tests with coverage
	mkdir -p $(COVERAGE_REPORTS)
	cd backend && (.venv/bin/python || .venv/Scripts/python) -m pytest -v -rs -m "not integration" --cov=app --cov-report=term-missing --cov-report=json:coverage-reports/unit.json --cov-fail-under=80

backend-test-integration: ## Run backend Docker integration tests
	cd backend && (.venv/bin/python || .venv/Scripts/python) -m pytest -v -rs -m integration

test-integration: backend-test-integration ## Alias for backend-test-integration

coverage-report-unit: backend-test ## Generate the unit coverage JSON report

coverage-report-integration: ## Generate the Docker integration coverage JSON report
	mkdir -p $(COVERAGE_REPORTS)
	cd backend && (.venv/bin/python || .venv/Scripts/python) -m pytest -q -m integration --cov=app --cov-report=term-missing --cov-report=json:coverage-reports/integration.json

coverage-report: coverage-report-unit coverage-report-integration ## Generate separate unit and integration coverage reports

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

smoke: ## Run the full-stack smoke test against Docker Compose
	python3 scripts/smoke.py 2>/dev/null || python scripts/smoke.py

secret-scan: ## Scan the full git history for secrets
	python3 scripts/scan_secrets.py 2>/dev/null || python scripts/scan_secrets.py

ci: backend-lint backend-test frontend-check secret-scan ## Full local CI

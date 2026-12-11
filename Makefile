AGENTS_DIR := src
AGENT_DIR := $(AGENTS_DIR)/adk_02_portfolio_desk
SESSIONS_DIR := .sessions
SESSION_DB_URL ?= sqlite+aiosqlite:///./$(SESSIONS_DIR)/portfolio_desk.db
SESSION_FLAGS := --session_service_uri "$(SESSION_DB_URL)"
POSTGRES_URL := postgresql+asyncpg://postgres:postgres@localhost:5432
TEST_POSTGRES_URL ?= $(POSTGRES_URL)/postgres
EVAL_RUN := uv run --group eval adk eval $(AGENT_DIR) --print_detailed_results

.PHONY: help sync install hooks hooks-run run web api db-up db-down eval test test-postgres lint lint-fix format format-check audit ci check clean

help: ## Lists all available Makefile commands
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-16s\033[0m %s\n", $$1, $$2}'

sync: ## Installs runtime and dev dependencies using uv
	uv sync

install: sync ## Alias for sync

hooks: ## Installs the pre-commit hooks into .git/hooks
	uv run pre-commit install

hooks-run: ## Runs all pre-commit hooks against all files
	uv run pre-commit run --all-files

$(SESSIONS_DIR):
	mkdir -p $@

run: | $(SESSIONS_DIR) ## Chats with the agent in the terminal, persisting sessions
	uv run adk run $(SESSION_FLAGS) $(AGENT_DIR)

web: | $(SESSIONS_DIR) ## Starts the ADK dev UI on localhost, persisting sessions
	uv run adk web $(SESSION_FLAGS) $(AGENTS_DIR)

api: | $(SESSIONS_DIR) ## Starts the ADK API server on localhost, persisting sessions
	uv run adk api_server $(SESSION_FLAGS) $(AGENT_DIR)

db-up: ## Starts PostgreSQL in Docker for sessions and tests
	docker compose up -d --wait postgres

db-down: ## Stops PostgreSQL and removes its container
	docker compose down

eval: ## Runs the eval sets against Gemini (requires credentials)
	$(EVAL_RUN) evals/portfolio_desk.evalset.json --config_file_path evals/test_config.json
	$(EVAL_RUN) evals/portfolio_desk_guardrails.evalset.json --config_file_path evals/guardrails_config.json

test: ## Runs the test suite with pytest
	uv run pytest

test-postgres: ## Runs the test suite including PostgreSQL sessions (requires make db-up)
	PORTFOLIO_DESK_TEST_POSTGRES_URL="$(TEST_POSTGRES_URL)" uv run pytest

lint: ## Checks code with ruff
	uv run ruff check .

lint-fix: ## Automatically fixes ruff lint issues
	uv run ruff check --fix .

format: ## Formats code with ruff
	uv run ruff format .

format-check: ## Verifies formatting with ruff without modifying files
	uv run ruff format --check .

audit: ## Audits dependencies for known security vulnerabilities
	uv run pip-audit

ci: lint format-check audit test ## Runs full verification pipeline locally

check: ci ## Alias for ci

clean: ## Cleans build artifacts and caches
	rm -rf .ruff_cache .pytest_cache dist build *.egg-info .coverage htmlcov
	find . -type d -name '__pycache__' -not -path './.venv*' -exec rm -rf {} +

ENV_FILE ?= .env
COMPOSE := docker compose --env-file $(ENV_FILE) -f compose.yaml

.PHONY: dev check test contract-test build config migrate

dev:
	$(COMPOSE) up --build

check:
	uv run ruff check .
	uv run ruff format --check .
	uv run pytest

test:
	uv run pytest

contract-test:
	uv run pytest tests/test_contract.py

build:
	$(COMPOSE) build

config:
	$(MAKE) config-env ENV_FILE=.env.example

config-env:
	docker compose --env-file $(ENV_FILE) -f compose.yaml config --quiet

migrate:
	uv run python -m agentic_platform.migrate

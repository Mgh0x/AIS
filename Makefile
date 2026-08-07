.PHONY: up down infra-ps infra-logs migrate make-migration migration-check migration-history test test-unit test-integration coverage lint format api worker seed-sample constitution

up:
	docker compose up -d --wait --wait-timeout 300

down:
	docker compose down

infra-ps:
	docker compose ps

infra-logs:
	docker compose logs -f --tail=200

migrate:
	cd backend && uv run alembic upgrade head

make-migration:
	cd backend && uv run alembic revision --autogenerate -m "$(name)"

migration-check:
	cd backend && uv run alembic check

migration-history:
	cd backend && uv run alembic history

test:
	cd backend && uv run pytest

# Fast inner loop: no database, no coverage. ~1s.
test-unit:
	cd backend && uv run pytest tests/unit --no-cov

test-integration:
	cd backend && uv run pytest tests/integration

# Same suite as `test`, plus branch coverage measured against the fail_under
# floor in pyproject.toml. CI runs this one; `test` stays bare for fast local
# iteration.
coverage:
	cd backend && uv run pytest --cov --cov-report=term

lint:
	cd backend && uv run ruff check src tests scripts migrations

format:
	cd backend && uv run ruff format src tests migrations

constitution:
	cd backend && uv run python scripts/constitution_check.py
	cd backend && uv run ruff check src tests scripts migrations
	cd backend && uv run mypy

api:
	cd backend && uv run uvicorn scout.api.main:app --reload

worker:
	@echo "Celery worker lands with the job infrastructure (FAZ 021+). No scout.workers.celery_app yet."
	@exit 0

seed-sample:
	cd backend && uv run python -m scout.infrastructure.db.seed

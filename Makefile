.PHONY: up down dev test lint format typecheck migrate rollback help ci docker-build docker-up docker-down frontend-build frontend-dev seed seed-clean clean

help:
	@echo "Available commands:"
	@echo "  make up            - Start PostgreSQL & Redis services via Docker"
	@echo "  make down          - Stop database services"
	@echo "  make dev           - Start FastAPI backend dev server with hot reload"
	@echo "  make frontend-dev  - Start Vite frontend dev server"
	@echo "  make test          - Run automated pytest suite with coverage"
	@echo "  make lint          - Run ruff linter on backend"
	@echo "  make format        - Auto-format backend code using ruff"
	@echo "  make typecheck     - Run mypy static type analysis"
	@echo "  make seed          - Seed realistic starter data (rules, contracts, transactions, anomalies)"
	@echo "  make seed-clean    - Clear tenant data and re-seed from scratch"
	@echo "  make frontend-build- Compile React frontend bundle with TypeScript"
	@echo "  make ci            - Run full automated CI suite locally (lint + typecheck + test + build)"
	@echo "  make docker-build  - Build multi-stage production Docker images"
	@echo "  make docker-up     - Launch full stack (Postgres + Redis + Backend + Frontend)"
	@echo "  make docker-down   - Stop full container stack"
	@echo "  make clean         - Remove build and test cache artifacts"
	@echo "  make migrate       - Run alembic database migrations"
	@echo "  make rollback      - Rollback last database migration"

up:
	docker compose up -d postgres redis

down:
	docker compose down

dev:
	uv run uvicorn src.main:app --reload --port 8000

frontend-dev:
	cd frontend && npm run dev

test:
	uv run pytest -v --cov=src

lint:
	uv run ruff check src/ tests/

format:
	uv run ruff format src/ tests/

typecheck:
	uv run mypy src/

seed:
	python -m scripts.seed_data --count 50

seed-clean:
	python -m scripts.seed_data --clean --count 50

frontend-build:
	cd frontend && npm run build

ci: lint typecheck test frontend-build
	@echo "=== All local CI quality gates passed successfully! ==="

docker-build:
	docker compose build

docker-up:
	docker compose up -d

docker-down:
	docker compose down -v

clean:
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete 2>/dev/null || true
	rm -rf .pytest_cache .coverage htmlcov frontend/dist

migrate:
	uv run alembic upgrade head

rollback:
	uv run alembic downgrade -1

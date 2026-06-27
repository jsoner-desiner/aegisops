.PHONY: help install dev lint test build clean docker-up docker-down migrate

help:
	@echo "AegisOps - Available commands:"
	@echo "  make install     - Install backend and frontend dependencies"
	@echo "  make dev         - Start development environment"
	@echo "  make lint        - Run linters (black, isort, flake8, mypy)"
	@echo "  make test        - Run all tests"
	@echo "  make build       - Build Docker images"
	@echo "  make docker-up   - Start Docker Compose infrastructure"
	@echo "  make docker-down - Stop Docker Compose infrastructure"
	@echo "  make migrate     - Run database migrations"
	@echo "  make clean       - Clean build artifacts"

install:
	cd backend && pip install -e ".[dev]"
	cd frontend && npm install

dev:
	@echo "Starting development environment..."
	@echo "Backend will start on http://localhost:8000"
	@echo "Frontend will start on http://localhost:3000"
	@make docker-up
	@cd backend && python -m aegisops.main &
	@cd frontend && npm run dev

lint:
	cd backend && black src
	cd backend && isort src
	cd backend && flake8 src --max-line-length=100
	cd backend && mypy src

test:
	cd backend && pytest tests/ -v --cov=src/aegisops

build:
	docker build -f infra/docker/Dockerfile.backend -t aegisops/backend:latest .
	docker build -f infra/docker/Dockerfile.frontend -t aegisops/frontend:latest .

docker-up:
	docker-compose -f infra/docker/docker-compose.yml up -d

docker-down:
	docker-compose -f infra/docker/docker-compose.yml down

migrate:
	cd backend && alembic upgrade head

clean:
	find . -type d -name __pycache__ -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete
	find . -type f -name ".coverage" -delete
	find . -type d -name ".pytest_cache" -exec rm -rf {} +
	find . -type d -name "node_modules" -exec rm -rf {} +
	find . -type d -name "dist" -exec rm -rf {} +

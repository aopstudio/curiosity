.PHONY: setup run dev-backend dev-frontend build test check seed reset-db

PYTHON ?= $(shell command -v python3.13 || command -v python3.12 || command -v python3.11 || command -v python3.10 || command -v python3)
PIP := backend/.venv/bin/pip

setup:
	$(PYTHON) -c "import sys; sys.version_info >= (3, 10) or sys.exit('Python >= 3.10 required. Use make setup PYTHON=/path/to/python3.13')"
	$(PYTHON) -m venv backend/.venv
	$(PIP) install -r backend/requirements-dev.txt
	cd frontend && npm ci --no-audit --no-fund
	cd frontend && npm run build

build:
	cd frontend && npm run build

run: build
	cd backend && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000

dev-backend:
	cd backend && .venv/bin/uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

dev-frontend:
	cd frontend && npm run dev

check:
	cd backend && DATABASE_URL=sqlite:// .venv/bin/python -c "from app.main import app, init_db; init_db(); assert app.openapi()['paths']['/api/directory']"
	cd frontend && npm run check

test: check
	@if [ -d backend/tests ]; then cd backend && .venv/bin/python -m pytest -q; else echo "Local backend tests not present. Ran startup checks only."; fi
	@if [ -d frontend/tests ]; then cd frontend && npm test; else echo "Local frontend tests not present. Ran type checks only."; fi

seed:
	cd backend && .venv/bin/python -m app.cli seed --reset

reset-db:
	rm -f backend/curiosity.db backend/curiosity.db-wal backend/curiosity.db-shm
	@echo "Database reset. Restart the backend to create an empty directory."

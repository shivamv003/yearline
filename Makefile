PYTHON ?= python
.PHONY: install lint test run build
install:
	$(PYTHON) -m pip install -r backend/requirements.txt
	npm --prefix frontend ci

lint:
	cd backend && $(PYTHON) -m ruff check app tests
	cd backend && $(PYTHON) -m ruff format --check app tests
	cd backend && $(PYTHON) -m mypy --strict app tests
	npm --prefix frontend run lint

test:
	cd backend && $(PYTHON) -m pytest -q --cov=app --cov-fail-under=80
	npm --prefix frontend test

build:
	npm --prefix frontend run build

run: build
	$(PYTHON) -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --no-access-log

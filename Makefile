.PHONY: install run test test-fast test-coverage test-js test-all lint lint-js typecheck check lint-fix format clean docker-build docker-run

# ---- Setup ----
install:
	pip install -r requirements.txt

# ---- Development server ----
run:
	uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# ---- Tests ----
test:
	pytest tests/ -v

test-js:
	node --test "tests/js/*.test.js"

test-all: test test-js

test-fast:
	pytest tests/ -v --no-cov -x

test-coverage:
	pytest tests/ --cov=app --cov-report=html
	@echo "Coverage report at htmlcov/index.html"

# ---- Linting ----
lint:
	ruff check app/ tests/
	ruff format --check app/ tests/

lint-js:
	npx eslint app/static/js tests/js

typecheck:
	mypy

# Everything CI runs
check: lint typecheck test test-js

lint-fix:
	ruff check --fix app/ tests/
	ruff format app/ tests/

format:
	ruff format app/ tests/

# ---- Docker ----
docker-build:
	docker build -t airwise:latest .

docker-run:
	docker run -p 8080:8080 --env-file .env airwise:latest

# ---- Clean ----
clean:
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .pytest_cache -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name htmlcov -exec rm -rf {} + 2>/dev/null || true
	find . -name .coverage -delete 2>/dev/null || true
	@echo "Clean complete"

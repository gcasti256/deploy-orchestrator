.PHONY: lint format test typecheck ci install

lint:
	ruff check src/ tests/

format:
	ruff format src/ tests/

test:
	pytest --tb=short -q

typecheck:
	mypy src/

ci: lint typecheck test

install:
	pip install -e ".[dev]"

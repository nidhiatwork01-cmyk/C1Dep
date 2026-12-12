.PHONY: install lint format typecheck test check

PYTHON ?= python

install:
	$(PYTHON) -m pip install -e ".[dev]"

lint:
	$(PYTHON) -m ruff check src tests evals
	$(PYTHON) -m ruff format --check src tests evals

format:
	$(PYTHON) -m ruff format src tests evals
	$(PYTHON) -m ruff check --fix src tests evals

typecheck:
	$(PYTHON) -m mypy src tests evals

test:
	$(PYTHON) -m pytest

check: lint typecheck test

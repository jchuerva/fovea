.PHONY: lint test

lint:
	python3 scripts/lint.py

test:
	uv run --locked pytest -q

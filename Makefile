.PHONY: lint test

lint:
	python3 scripts/lint.py

test:
	python3 -m pytest -q

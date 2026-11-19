PY ?= .venv/bin/python
export DYLD_FALLBACK_LIBRARY_PATH ?= /opt/homebrew/lib

.PHONY: install migrate run worker test lint format css seed

install:
	uv pip install -p $(PY) -r requirements/dev.txt || $(PY) -m pip install -r requirements/dev.txt

migrate:
	$(PY) manage.py migrate

run:
	$(PY) manage.py tailwind runserver

worker:
	.venv/bin/celery -A config worker -l info

test:
	.venv/bin/pytest

lint:
	.venv/bin/ruff check .
	.venv/bin/ruff format --check .

format:
	.venv/bin/ruff check --fix .
	.venv/bin/ruff format .

css:
	$(PY) manage.py tailwind build

seed:
	$(PY) manage.py seed_demo

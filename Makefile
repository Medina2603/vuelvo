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
	$(PY) -m celery -A config worker -l info

test:
	$(PY) -m pytest

lint:
	$(PY) -m ruff check .
	$(PY) -m ruff format --check .

format:
	$(PY) -m ruff check --fix .
	$(PY) -m ruff format .

css:
	$(PY) manage.py tailwind build

seed:
	$(PY) manage.py seed_demo

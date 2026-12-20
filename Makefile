.PHONY: install dev seed eval spot rag lint test test-pg all

install:
	pip install -r requirements-dev.txt

dev:
	uvicorn app.api:app --reload --port 8000

seed:
	python -m app.seedgen

eval:
	python -m eval.run_eval --min-pass 1.0

spot:
	python -m eval.run_eval --limit 45 --concurrency 2 --rpm 15

rag:
	python -m eval.run_rag_eval

lint:
	python eval/lint_replies.py

test:
	python -m pytest -q

test-pg:
	python -m scripts.pg_run

all: lint test eval rag

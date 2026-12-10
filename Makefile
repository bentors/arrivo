.PHONY: up down logs migrate shell schema check-schema seed lint typecheck test check

BACKEND = docker compose run --rm backend
FRONTEND = docker compose run --rm --no-deps frontend

up:
	docker compose up -d

down:
	docker compose down

logs:
	docker compose logs -f

migrate:
	docker compose run --rm -e DB_ROLE=owner backend python manage.py migrate

shell:
	$(BACKEND) python manage.py shell

schema:
	$(BACKEND) python manage.py spectacular --file openapi.yaml --lang en --validate --fail-on-warn
	$(FRONTEND) npm run gen:api

check-schema:
	$(BACKEND) pytest tests/test_schema.py::test_committed_schema_is_current
	$(FRONTEND) npm run gen:api
	git diff --exit-code frontend/src/api/schema.d.ts

seed:
	$(BACKEND) python manage.py seed_demo --reset

lint:
	$(BACKEND) ruff check .
	$(BACKEND) ruff format --check .
	$(FRONTEND) npm run lint

typecheck:
	$(BACKEND) mypy .
	$(FRONTEND) npm run typecheck

test:
	$(BACKEND) pytest
	$(FRONTEND) npm test

check: lint typecheck test check-schema

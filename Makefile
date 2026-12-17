.PHONY: up down logs reset backend frontend

up:
	docker compose up --build

down:
	docker compose down

logs:
	docker compose logs -f

reset:
	docker compose down -v
	docker compose up --build

backend:
	cd backend && uvicorn app.main:app --reload --port 8000

frontend:
	cd frontend && npm run dev

.PHONY: test integration

test:
	python3 -m pytest -q backend/tests --junitxml=reports/backend.xml
	mvn -ntp -B -f java-client/pom.xml test

# Only run against disposable local instances. This changes active scenarios and versions.
integration:
	python3 -m pytest -q backend/integration/stack_checks.py --junitxml=reports/wiremock.xml
	python3 cli/svp.py check > reports/contracts.json
	python3 cli/svp.py wiremock payment retry-once --export-only > reports/retry-once.json

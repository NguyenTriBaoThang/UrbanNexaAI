.PHONY: up down ps logs migrate sync-rbac seed keygen test lint build mock-api secret-scan

up:
	docker compose up -d --build

down:
	docker compose down

ps:
	docker compose ps

logs:
	docker compose logs -f api worker web portal

migrate:
	cd apps/api && alembic upgrade head

sync-rbac:
	cd apps/api && python -m scripts.sync_rbac

seed:
	cd apps/api && python -m scripts.seed_operator_demo

keygen:
	cd apps/api && python -m scripts.generate_auth_keys

lint:
	cd apps/api && ruff check app/ tests/ --select E9,F63,F7,F82
	npm --prefix apps/web run lint
	npm --prefix apps/portal run lint

test:
	npm --prefix apps/web run test
	cd apps/api && APP_ENV=test pytest -p no:cacheprovider -q

build:
	npm --prefix apps/web run build
	npm --prefix apps/portal run build
	npm --prefix docs-site run build

mock-api:
	python scripts/mock_api_server.py --port 8010

secret-scan:
	python scripts/secret_scan.py

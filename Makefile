.DEFAULT_GOAL := help

ENV_FILE ?= .env
-include $(ENV_FILE)
export POSTGRES_DB POSTGRES_USER POSTGRES_PASSWORD APP_DB_USER APP_DB_PASSWORD ADMIN_DATABASE_URL DATABASE_URL JWT_SECRET
export DEMO_CLIENT_PASSWORD DEMO_EMPLOYEE_PASSWORD DEMO_ADMIN_PASSWORD DB_PORT API_PORT FRONTEND_PORT SCALE_RENTALS
export COMPOSE_PROJECT_NAME

.PHONY: help up down build logs test e2e scale benchmark concurrency expire clean

help: ## Показать доступные команды
	@grep -E '^[a-zA-Z_-]+:.*?## ' Makefile | awk 'BEGIN {FS = ":.*?## "}; {printf "%-16s %s\n", $$1, $$2}'

up: ## Запустить PostgreSQL, API и сайт
	docker compose up -d db
	docker compose run --build --rm -e ADMIN_DATABASE_URL -e APP_DB_USER -e APP_DB_PASSWORD -e POSTGRES_DB -e DEMO_CLIENT_PASSWORD -e DEMO_EMPLOYEE_PASSWORD -e DEMO_ADMIN_PASSWORD -e SCALE_RENTALS api sh -c 'alembic upgrade head && python db/bootstrap.py && python -m db.seed.scale'
	docker compose up --build -d api frontend

down: ## Остановить контейнеры
	docker compose down

build: ## Пересобрать образы
	docker compose build

logs: ## Показать журналы сервисов
	docker compose logs -f

test: ## Запустить backend-тесты
	docker compose up -d db
	docker compose run --build --rm --no-deps -e TEST_ISOLATED=1 -e ADMIN_DATABASE_URL -e APP_DB_USER -e APP_DB_PASSWORD -e POSTGRES_DB -e DEMO_CLIENT_PASSWORD -e DEMO_EMPLOYEE_PASSWORD -e DEMO_ADMIN_PASSWORD api python -m pytest -q

e2e: ## Запустить браузерный сценарий (нужен make up)
	docker run --rm --network host -e DEMO_CLIENT_PASSWORD -e DEMO_EMPLOYEE_PASSWORD -e DEMO_ADMIN_PASSWORD -v "$(PWD)/frontend:/app" -w /app mcr.microsoft.com/playwright:v1.51.1-noble sh -c "npm install --no-audit --no-fund && npx playwright test"

scale: ## Сформировать демо и масштабный набор на пустой БД
	docker compose run --rm -e DEMO_CLIENT_PASSWORD -e DEMO_EMPLOYEE_PASSWORD -e DEMO_ADMIN_PASSWORD -e SCALE_RENTALS api python -m db.seed.scale

benchmark: ## Сравнить планы запросов до и после индексов
	docker compose run --rm -e ADMIN_DATABASE_URL api python scripts/benchmark.py

concurrency: ## Продемонстрировать гонку за последнюю единицу
	docker compose run --rm -e ADMIN_DATABASE_URL api python scripts/concurrency.py

expire: ## Обработать невостребованные брони
	docker compose run --rm -e ADMIN_DATABASE_URL api python scripts/expire.py

clean: ## Удалить контейнеры и ДАННЫЕ базы
	@read -p "Удалить Docker-том с данными? [y/N] " answer; [ "$$answer" = "y" ] || exit 1
	docker compose down -v

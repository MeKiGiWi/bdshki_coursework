.DEFAULT_GOAL := help

.PHONY: help up down build logs test e2e seed scale benchmark concurrency expire clean

help: ## Показать доступные команды
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "%-16s %s\n", $$1, $$2}'

up: ## Запустить PostgreSQL, API и сайт
	docker compose up --build -d

down: ## Остановить контейнеры
	docker compose down

build: ## Пересобрать образы
	docker compose build

logs: ## Показать журналы сервисов
	docker compose logs -f

test: ## Запустить backend-тесты
	docker compose run --build --rm --no-deps api python -m pytest -q

e2e: ## Запустить браузерный сценарий (нужен make up)
	docker run --rm --network host -v "$(PWD)/frontend:/app" -w /app mcr.microsoft.com/playwright:v1.51.1-noble sh -c "npm install --no-audit --no-fund && npx playwright test"

seed: ## Загрузить демонстрационные данные
	docker compose exec api python -m db.seed.demo

scale: ## Добавить 25 000 аренд и 100 000 финансовых записей
	docker compose exec api python -m db.seed.scale

benchmark: ## Сравнить планы запросов до и после индексов
	docker compose exec api python scripts/benchmark.py

concurrency: ## Продемонстрировать гонку за последнюю единицу
	docker compose exec api python scripts/concurrency.py

expire: ## Обработать невостребованные брони
	docker compose exec api python scripts/expire.py

clean: ## Удалить контейнеры и ДАННЫЕ базы
	@read -p "Удалить Docker-том с данными? [y/N] " answer; [ "$$answer" = "y" ] || exit 1
	docker compose down -v

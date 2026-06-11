.PHONY: generate up down down-v logs ps psql

# Регенерация Python-FastAPI server stubs (контроллеры + DTO) из OpenAPI.
# Воспроизводимо: на любой машине с Docker даёт идентичный код.
generate:
	./scripts/codegen.sh

up:
	docker compose up --build -d

down:
	docker compose down

down-v:
	docker compose down -v

logs:
	docker compose logs -f api

ps:
	docker compose ps

psql:
	docker compose exec db psql -U app -d marketplace

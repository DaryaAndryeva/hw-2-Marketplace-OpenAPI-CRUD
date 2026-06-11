# Шпаргалка для защиты ДЗ-2 (Marketplace)

Голые `curl`-команды с тестовыми данными + SQL-селекты. Без переменных и функций.

**Как пользоваться токенами:** защищённые запросы требуют заголовок
`Authorization: Bearer <ТОКЕН>`. Зарегистрируйтесь/залогиньтесь (§9), **скопируйте
из ответа значение `access_token`** (длинная строка в кавычках) и вставьте его
вместо `ВСТАВЬТЕ_ТОКЕН_...` в нужной команде. Так же с `id` товара/заказа —
берёте из ответа и подставляете вместо `ID_ТОВАРА` / `ID_ЗАКАЗА`.

Базовый адрес: `http://localhost:8081`

---

## 0. Поднять систему

```bash
cd /Users/andreyevada/hse/soa/hw-2
make down-v && make generate && make up
docker compose ps
curl -s http://localhost:8081/health
```

---

## §8 — Логирование (JSON + X-Request-Id)

```bash
# заголовок X-Request-Id в ответе
curl -s -D - http://localhost:8081/health -o /dev/null | grep -i x-request-id

# JSON-лог на каждый запрос (пароли замаскированы как ***)
docker compose logs --tail=10 api
```

---

## §9 — JWT: регистрация / login / refresh

```bash
# регистрация SELLER  -> скопируйте access_token из ответа
curl -s -X POST http://localhost:8081/auth/register -H 'Content-Type: application/json' \
  -d '{"email":"test@test.com","password":"11111111","role":"SELLER"}'

# регистрация USER (роль по умолчанию)
curl -s -X POST http://localhost:8081/auth/register -H 'Content-Type: application/json' \
  -d '{"email":"user@test.com","password":"11111111"}'

# регистрация ADMIN
curl -s -X POST http://localhost:8081/auth/register -H 'Content-Type: application/json' \
  -d '{"email":"admin@test.com","password":"111111111","role":"ADMIN"}'

# ещё один USER (для проверки "чужого" заказа)
curl -s -X POST http://localhost:8081/auth/register -H 'Content-Type: application/json' \
  -d '{"email":"user2@ex.com","password":"111111111"}'

# ещё один SELLER (для проверки ownership товара)
curl -s -X POST http://localhost:8081/auth/register -H 'Content-Type: application/json' \
  -d '{"email":"seller2@ex.com","password":"111111111","role":"SELLER"}'
```

```bash
# login -> access + refresh
curl -s -X POST http://localhost:8081/auth/login -H 'Content-Type: application/json' \
  -d '{"email":"test@test.com","password":"11111111"}'

# refresh -> новая пара токенов (вставьте refresh_token из ответа login/register)
curl -s -X POST http://localhost:8081/auth/refresh -H 'Content-Type: application/json' \
  -d '{"refresh_token":"eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxIiwianRpIjoiM2VmMTI0NzMtOGFiNS00MGRkLWEyZWYtZDkzNWQxMTJkYjdjIiwidHlwZSI6InJlZnJlc2giLCJpYXQiOjE3ODExNzc4MjgsImV4cCI6MTc4MjM4NzQyOH0.lqGyXXIkA0hn_gzC-d7GXTUl8XwsF0NdTO8VmF993O0"}'

# неверный пароль -> 401 INVALID_CREDENTIALS
curl -s -X POST http://localhost:8081/auth/login -H 'Content-Type: application/json' \
  -d '{"email":"test@test.com","password":"wrongpassword"}'

# битый refresh -> 401 REFRESH_TOKEN_INVALID
curl -s -X POST http://localhost:8081/auth/refresh -H 'Content-Type: application/json' \
  -d '{"refresh_token":"garbage"}'

# без токена -> 401 TOKEN_INVALID
curl -s -X POST http://localhost:8081/products -H 'Content-Type: application/json' -d '{}'

# битый access -> 401 TOKEN_INVALID
curl -s -X POST http://localhost:8081/products -H 'Authorization: Bearer broken' \
  -H 'Content-Type: application/json' -d '{}'
```

---

## §1–§4 — Products CRUD

```bash
# SELLER создаёт товар (seller_id проставится сам) -> запомните id из ответа
curl -s -X POST http://localhost:8081/products \
  -H 'Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxIiwicm9sZSI6IlNFTExFUiIsInR5cGUiOiJhY2Nlc3MiLCJpYXQiOjE3ODExNzc2ODMsImV4cCI6MTc4MTE3OTQ4M30.66DQBXZG34kqqpUW7q-wn9uq_CvZ__dcwgyziex0svE' -H 'Content-Type: application/json' \
  -d '{"name":"Laptop","price":1200,"stock":5,"category":"electronics","status":"ACTIVE"}'

# чтение по id (публично, без токена)
curl -s http://localhost:8081/products/ID_ТОВАРА

# пагинация (публично)
curl -s "http://localhost:8081/products?page=0&size=2"

# фильтр по статусу
curl -s "http://localhost:8081/products?status=ACTIVE"

# фильтр по категории
curl -s "http://localhost:8081/products?category=electronics"

# обновление (SELLER — свой товар)
curl -s -X PUT http://localhost:8081/products/11 \
  -H 'Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxIiwicm9sZSI6IlNFTExFUiIsInR5cGUiOiJhY2Nlc3MiLCJpYXQiOjE3ODExNzc2ODMsImV4cCI6MTc4MTE3OTQ4M30.66DQBXZG34kqqpUW7q-wn9uq_CvZ__dcwgyziex0svE' -H 'Content-Type: application/json' -H 'Content-Type: application/json' \
  -d '{"name":"Laptop v2","price":1300,"stock":5,"category":"electronics","status":"ACTIVE"}'
```

```bash
# создать второй товар для демонстрации soft-delete -> запомните его id
curl -s -X POST http://localhost:8081/products \
  -H 'Authorization: Bearer ВСТАВЬТЕ_ТОКЕН_SELLER' -H 'Content-Type: application/json' \
  -d '{"name":"Widget","price":50,"stock":10,"category":"misc","status":"ACTIVE"}'

# мягкое удаление
curl -s -X DELETE http://localhost:8081/products/ID_ВТОРОГО_ТОВАРА \
  -H 'Authorization: Bearer ВСТАВЬТЕ_ТОКЕН_SELLER'

# теперь статус ARCHIVED
curl -s http://localhost:8081/products/ID_ВТОРОГО_ТОВАРА

# редактировать архивный -> 409 INVALID_STATE_TRANSITION
curl -s -X PUT http://localhost:8081/products/ID_ВТОРОГО_ТОВАРА \
  -H 'Authorization: Bearer ВСТАВЬТЕ_ТОКЕН_SELLER' -H 'Content-Type: application/json' \
  -d '{"name":"x","price":1,"stock":1,"category":"c","status":"ACTIVE"}'
```

---

## §5–§6 — Ошибки и валидация

```bash
# несуществующий товар -> 404 PRODUCT_NOT_FOUND
curl -s http://localhost:8081/products/999999

# price=0 -> 400 VALIDATION_ERROR (в details список полей)
curl -s -X POST http://localhost:8081/products \
  -H 'Authorization: Bearer ВСТАВЬТЕ_ТОКЕН_SELLER' -H 'Content-Type: application/json' \
  -d '{"name":"x","price":0,"stock":1,"category":"c","status":"ACTIVE"}'

# нет name + stock<0 + неверный enum -> 400 VALIDATION_ERROR
curl -s -X POST http://localhost:8081/products \
  -H 'Authorization: Bearer ВСТАВЬТЕ_ТОКЕН_SELLER' -H 'Content-Type: application/json' \
  -d '{"price":1,"stock":-1,"category":"c","status":"WRONG"}'
```

---

## §10 — Ролевая модель

```bash
# USER создаёт товар -> 403 ACCESS_DENIED
curl -s -X POST http://localhost:8081/products \
  -H 'Authorization: Bearer ВСТАВЬТЕ_ТОКЕН_USER' -H 'Content-Type: application/json' \
  -d '{"name":"X","price":1,"stock":1,"category":"c","status":"ACTIVE"}'

# чужой SELLER правит товар -> 403 ACCESS_DENIED
curl -s -X PUT http://localhost:8081/products/ID_ТОВАРА \
  -H 'Authorization: Bearer ВСТАВЬТЕ_ТОКЕН_SELLER2' -H 'Content-Type: application/json' \
  -d '{"name":"hack","price":1,"stock":0,"category":"c","status":"ACTIVE"}'

# ADMIN правит любой товар -> 200
curl -s -X PUT http://localhost:8081/products/ID_ТОВАРА \
  -H 'Authorization: Bearer ВСТАВЬТЕ_ТОКЕН_ADMIN' -H 'Content-Type: application/json' \
  -d '{"name":"Laptop Pro","price":1200,"stock":5,"category":"electronics","status":"ACTIVE"}'

# USER создаёт промокод -> 403 ACCESS_DENIED
curl -s -X POST http://localhost:8081/promo-codes \
  -H 'Authorization: Bearer ВСТАВЬТЕ_ТОКЕН_USER' -H 'Content-Type: application/json' \
  -d '{"code":"NOPE","discount_type":"PERCENTAGE","discount_value":10,"min_order_amount":0,"max_uses":5,"valid_from":"2020-01-01T00:00:00Z","valid_until":"2030-01-01T00:00:00Z"}'
```

---

## §7 — Заказы: happy path

> Между созданиями заказа действует rate-limit **5 секунд** — иногда нужно подождать.

```bash
# USER создаёт заказ на 2 шт (цена 1200 -> total 2400, остаток 5 -> 3) -> запомните id заказа
curl -s -X POST http://localhost:8081/orders \
  -H 'Authorization: Bearer ВСТАВЬТЕ_ТОКЕН_USER' -H 'Content-Type: application/json' \
  -d '{"items":[{"product_id":ID_ТОВАРА,"quantity":2}]}'

# остаток списался
curl -s http://localhost:8081/products/ID_ТОВАРА

# USER читает свой заказ -> 200
curl -s http://localhost:8081/orders/ID_ЗАКАЗА -H 'Authorization: Bearer ВСТАВЬТЕ_ТОКЕН_USER'
```

## §7 — Заказы: негативные сценарии

```bash
# повторный заказ сразу -> 429 ORDER_LIMIT_EXCEEDED
curl -s -X POST http://localhost:8081/orders \
  -H 'Authorization: Bearer ВСТАВЬТЕ_ТОКЕН_USER' -H 'Content-Type: application/json' \
  -d '{"items":[{"product_id":ID_ТОВАРА,"quantity":1}]}'

# подождать 6 сек и повторить -> 409 ORDER_HAS_ACTIVE (первый заказ ещё активен)
sleep 6
curl -s -X POST http://localhost:8081/orders \
  -H 'Authorization: Bearer ВСТАВЬТЕ_ТОКЕН_USER' -H 'Content-Type: application/json' \
  -d '{"items":[{"product_id":ID_ТОВАРА,"quantity":1}]}'

# чужой заказ читает другой USER -> 403 ORDER_OWNERSHIP_VIOLATION
curl -s http://localhost:8081/orders/ID_ЗАКАЗА -H 'Authorization: Bearer ВСТАВЬТЕ_ТОКЕН_USER2'

# SELLER лезет в заказы -> 403 ACCESS_DENIED
curl -s http://localhost:8081/orders/ID_ЗАКАЗА -H 'Authorization: Bearer ВСТАВЬТЕ_ТОКЕН_SELLER'

# ADMIN видит любой заказ -> 200
curl -s http://localhost:8081/orders/ID_ЗАКАЗА -H 'Authorization: Bearer ВСТАВЬТЕ_ТОКЕН_ADMIN'

# несуществующий товар -> 404 PRODUCT_NOT_FOUND
curl -s -X POST http://localhost:8081/orders \
  -H 'Authorization: Bearer ВСТАВЬТЕ_ТОКЕН_USER2' -H 'Content-Type: application/json' \
  -d '{"items":[{"product_id":999999,"quantity":1}]}'

# не хватает остатков -> 409 INSUFFICIENT_STOCK (details: requested/available)
curl -s -X POST http://localhost:8081/orders \
  -H 'Authorization: Bearer ВСТАВЬТЕ_ТОКЕН_USER2' -H 'Content-Type: application/json' \
  -d '{"items":[{"product_id":ID_ТОВАРА,"quantity":999}]}'

# создать неактивный товар (SELLER) -> запомните его id
curl -s -X POST http://localhost:8081/products \
  -H 'Authorization: Bearer ВСТАВЬТЕ_ТОКЕН_SELLER' -H 'Content-Type: application/json' \
  -d '{"name":"Off","price":10,"stock":3,"category":"misc","status":"INACTIVE"}'

# заказать неактивный товар -> 409 PRODUCT_INACTIVE
curl -s -X POST http://localhost:8081/orders \
  -H 'Authorization: Bearer ВСТАВЬТЕ_ТОКЕН_USER2' -H 'Content-Type: application/json' \
  -d '{"items":[{"product_id":ID_НЕАКТИВНОГО,"quantity":1}]}'
```

## §7 — Обновление и отмена (возврат остатков)

```bash
sleep 6
# обновить заказ (2 -> 1): старые остатки вернулись, новые зарезервированы, total пересчитан -> 1200
curl -s -X PUT http://localhost:8081/orders/ID_ЗАКАЗА \
  -H 'Authorization: Bearer ВСТАВЬТЕ_ТОКЕН_USER' -H 'Content-Type: application/json' \
  -d '{"items":[{"product_id":ID_ТОВАРА,"quantity":1}]}'

# остаток пересчитан
curl -s http://localhost:8081/products/ID_ТОВАРА

# отменить заказ -> status CANCELED, остатки вернулись
curl -s -X POST http://localhost:8081/orders/ID_ЗАКАЗА/cancel \
  -H 'Authorization: Bearer ВСТАВЬТЕ_ТОКЕН_USER'

# повторная отмена -> 409 INVALID_STATE_TRANSITION
curl -s -X POST http://localhost:8081/orders/ID_ЗАКАЗА/cancel \
  -H 'Authorization: Bearer ВСТАВЬТЕ_ТОКЕН_USER'
```

## §7 — Промокоды

```bash
# SELLER создаёт промокод 10% (мин. сумма 500)
curl -s -X POST http://localhost:8081/promo-codes \
  -H 'Authorization: Bearer ВСТАВЬТЕ_ТОКЕН_SELLER' -H 'Content-Type: application/json' \
  -d '{"code":"WELCOME10","discount_type":"PERCENTAGE","discount_value":10,"min_order_amount":500,"max_uses":5,"valid_from":"2020-01-01T00:00:00Z","valid_until":"2030-01-01T00:00:00Z"}'

# дубль кода -> 409 PROMO_CODE_CONFLICT
curl -s -X POST http://localhost:8081/promo-codes \
  -H 'Authorization: Bearer ВСТАВЬТЕ_ТОКЕН_SELLER' -H 'Content-Type: application/json' \
  -d '{"code":"WELCOME10","discount_type":"FIXED_AMOUNT","discount_value":1,"min_order_amount":0,"max_uses":1,"valid_from":"2020-01-01T00:00:00Z","valid_until":"2030-01-01T00:00:00Z"}'

# чтение промокода по коду
curl -s http://localhost:8081/promo-codes/WELCOME10 -H 'Authorization: Bearer ВСТАВЬТЕ_ТОКЕН_USER'

# заказ с промокодом: total 2400 -> скидка 240 -> 2160 (USER2, у него нет активного заказа)
sleep 6
curl -s -X POST http://localhost:8081/orders \
  -H 'Authorization: Bearer ВСТАВЬТЕ_ТОКЕН_USER2' -H 'Content-Type: application/json' \
  -d '{"items":[{"product_id":ID_ТОВАРА,"quantity":2}],"promo_code":"WELCOME10"}'

# промокод с недостижимым минимумом
curl -s -X POST http://localhost:8081/promo-codes \
  -H 'Authorization: Bearer ВСТАВЬТЕ_ТОКЕН_SELLER' -H 'Content-Type: application/json' \
  -d '{"code":"BIGMIN","discount_type":"FIXED_AMOUNT","discount_value":100,"min_order_amount":999999,"max_uses":5,"valid_from":"2020-01-01T00:00:00Z","valid_until":"2030-01-01T00:00:00Z"}'

# применить его (USER2 — отмените сначала свой активный заказ, или возьмите свежего пользователя)
# -> 422 PROMO_CODE_MIN_AMOUNT
curl -s -X POST http://localhost:8081/orders \
  -H 'Authorization: Bearer ВСТАВЬТЕ_ТОКЕН_USER2' -H 'Content-Type: application/json' \
  -d '{"items":[{"product_id":ID_ТОВАРА,"quantity":1}],"promo_code":"BIGMIN"}'

# несуществующий промокод -> 422 PROMO_CODE_INVALID
curl -s -X POST http://localhost:8081/orders \
  -H 'Authorization: Bearer ВСТАВЬТЕ_ТОКЕН_USER2' -H 'Content-Type: application/json' \
  -d '{"items":[{"product_id":ID_ТОВАРА,"quantity":1}],"promo_code":"GHOST99"}'
```

---

## §4 — Показать содержимое таблиц (обязательно на защите!)

```bash
make psql
```
Внутри psql:
```sql
SELECT id, email, role FROM users;
SELECT id, user_id, status, total_amount, discount_amount, promo_code_id FROM orders;
SELECT * FROM order_items;
SELECT code, discount_type, discount_value, current_uses, max_uses FROM promo_codes;
SELECT user_id, operation_type, created_at FROM user_operations ORDER BY created_at DESC LIMIT 5;
SELECT version, description, success FROM flyway_schema_history;
\d orders
\q
```

---

## Таблица кодов ошибок

| Код | HTTP | Когда |
|-----|------|-------|
| VALIDATION_ERROR | 400 | плохой ввод (нарушены ограничения DTO) |
| TOKEN_INVALID / TOKEN_EXPIRED | 401 | нет/битый/просроченный access |
| INVALID_CREDENTIALS | 401 | неверный email/пароль |
| REFRESH_TOKEN_INVALID | 401 | битый/отозванный refresh |
| ACCESS_DENIED | 403 | недостаточно прав по роли |
| ORDER_OWNERSHIP_VIOLATION | 403 | чужой заказ |
| PRODUCT_NOT_FOUND / ORDER_NOT_FOUND | 404 | сущность не найдена |
| ORDER_HAS_ACTIVE | 409 | уже есть активный заказ |
| INVALID_STATE_TRANSITION | 409 | недопустимый переход статуса |
| INSUFFICIENT_STOCK | 409 | не хватает остатков |
| PRODUCT_INACTIVE | 409 | заказ неактивного товара |
| PROMO_CODE_CONFLICT | 409 | дубликат кода |
| PROMO_CODE_INVALID | 422 | промокод не найден/истёк/исчерпан |
| PROMO_CODE_MIN_AMOUNT | 422 | сумма ниже минимума промокода |
| ORDER_LIMIT_EXCEEDED | 429 | превышен rate-limit |

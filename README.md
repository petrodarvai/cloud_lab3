# Лабораторна робота 3

Опрацювання даних з IoT-сенсорів за допомогою serverless-технологій.

## Структура проєкту

```text
emulator/  - емулятор датчиків
functions/ - serverless-функції
terraform/ - AWS інфраструктура
docs/      - документація архітектури й компонентів
```

## Завдання 1

Емулятор датчиків знаходиться в каталозі [emulator/](emulator/).
Інструкція запуску: [emulator/README.md](emulator/README.md).

## Завдання 2

Публічна адреса приймача:

```text
https://x6v9agzbqc.execute-api.eu-central-1.amazonaws.com/sensors
```

Архітектура приймання:

```text
Емулятор -> API Gateway HTTP API -> Lambda ingest -> Amazon SQS
```

API-ключ передається в заголовку `x-api-key` і зберігається в AWS Secrets Manager.
Валідні запити повертають `202 Accepted`, некоректні — `400 Bad Request`.

Документація: [docs/INGEST.md](docs/INGEST.md).

## Завдання 3

Черга SQS запускає одну dispatcher-функцію для обробки типів
`temperature`, `humidity` і `light`.
Результат і стан датчиків зберігаються в DynamoDB з ідемпотентністю за
`_message_id`. Некоректні повідомлення повертаються як помилки окремих елементів
пакету; після повторних спроб вони переходять у DLQ.

Документація: [docs/PROCESSING.md](docs/PROCESSING.md).

## Завдання 4

Processed measurements are stored in PostgreSQL RDS in a private network.
The history API supports `GET /sensors/{sensor_id}/history` with `from`, `to`,
and `limit`, and returns records in descending chronological order.

Документація: [docs/DATA.md](docs/DATA.md).
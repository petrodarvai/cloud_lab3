# Приймання вимірювань

Приймач доступний через AWS API Gateway HTTP API. Він перевіряє API-ключ,
валідує тіло запиту та додає повідомлення до стандартної черги Amazon SQS.

## HTTP-запит

```http
POST /sensors
Content-Type: application/json
x-api-key: <IOT_API_KEY>
```

## Схема повідомлення

```json
{
  "sensor_id": "temperature-01",
  "sensor_type": "temperature",
  "value": 23.45,
  "unit": "C",
  "location": {
    "lat": 49.83826,
    "lon": 24.02324
  },
  "measured_at": "2026-12-01T15:30:00.000Z"
}
```

Поля обов'язкові. Допустимі типи датчиків: `temperature`, `humidity`, `light`.
Для температури одиниця — `C`, для вологості — `%`, для освітленості — `lx`.
Час має містити часовий пояс ISO 8601.

## Приклад curl

```powershell
$url = "https://<api-id>.execute-api.<region>.amazonaws.com/sensors"

curl.exe -i `
  -X POST "$url" `
  -H "x-api-key: <IOT_API_KEY>" `
  -H "Content-Type: application/json" `
  --data '{\"sensor_id\":\"temperature-01\",\"sensor_type\":\"temperature\",\"value\":23.45,\"unit\":\"C\",\"location\":{\"lat\":49.83826,\"lon\":24.02324},\"measured_at\":\"2026-12-01T15:30:00.000Z\"}'
```

Успіх повертається як `202 Accepted`:

```json
{
  "message": "Measurement accepted",
  "message_id": "<uuid>",
  "queue_message_id": "<sqs-message-id>"
}
```

Некоректне тіло повертається як `400 Bad Request`. Відсутній ключ повертається як
`401 Unauthorized`, неправильний ключ — як `403 Forbidden`.

## Чому приймач не обробляє вимірювання

Приймач відповідає лише за доступ, перевірку контракту й асинхронне приймання.
Черга відокремлює публічний HTTP-вхід від повільнішої або тимчасово недоступної
обробки. Це захищає приймач від прямого запису в базу, дозволяє повторювати
обробку і забезпечує буферизацію під навантаженням.

# Емулятор IoT-датчиків

Емулятор надсилає вимірювання для трьох датчиків:

| sensor_id | sensor_type | unit | частота |
|---|---|---|---|
| temperature-01 | temperature | C | 100 ms |
| humidity-01 | humidity | % | 50 ms |
| light-01 | light | lx | 20 ms |

Частота кожного датчика налаштовується окремою змінною та має бути в межах
від 20 до 100 мілісекунд.

## Запуск Docker

```powershell
docker build -t lab3-sensor-emulator .
docker run --rm `
  -e INGEST_ENDPOINT="https://example.execute-api.region.amazonaws.com/sensors" `
  -e IOT_API_KEY="replace-me" `
  -e RUN_DURATION_SECONDS="300" `
  lab3-sensor-emulator
```

## Доступні змінні

| Змінна | Обов'язкова | За замовчуванням |
|---|---|---|
| INGEST_ENDPOINT | Так | - |
| IOT_API_KEY | Так | - |
| RUN_DURATION_SECONDS | Ні | 300 |
| HTTP_TIMEOUT_SECONDS | Ні | 5 |
| TEMPERATURE_01_INTERVAL_MS | Ні | 100 |
| HUMIDITY_01_INTERVAL_MS | Ні | 50 |
| LIGHT_01_INTERVAL_MS | Ні | 20 |
| *_LAT | Ні | Львівська координата |
| *_LON | Ні | Львівська координата |

Емулятор журналює загальну кількість успішно надісланих повідомлень і помилок
кожні 5 секунд, а також перед завершенням.

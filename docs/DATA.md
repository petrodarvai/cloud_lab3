# Збереження та читання історії вимірювань

Для реляційної історії використовується одна таблиця PostgreSQL
`measurements`. Це узгоджується зі спільною схемою всіх трьох датчиків:
у них однакові ключові поля й координати, а додатковий тип задається колонкою
`sensor_type`.

## Схема

```sql
CREATE TABLE measurements (
    message_id TEXT PRIMARY KEY,
    sensor_id TEXT NOT NULL,
    sensor_type TEXT NOT NULL,
    value DOUBLE PRECISION NOT NULL,
    unit TEXT NOT NULL,
    lat DOUBLE PRECISION NOT NULL,
    lon DOUBLE PRECISION NOT NULL,
    measured_at TIMESTAMPTZ NOT NULL,
    processed JSONB NOT NULL
);

CREATE INDEX idx_measurements_sensor_time
ON measurements (sensor_id, measured_at DESC);
```

Індексуєються запити конкретного датчика за часовим діапазоном.
Окремі таблиці для кожного типу створювати недоцільно: з ними повторювалася б
одна й та сама схема запитів, а загальний індекс і API були складнішими.

## Запит історії

```text
GET /sensors/{sensor_id}/history?from=<ISO8601>&to=<ISO8601>&limit=<number>
```

Приклад:

```powershell
curl.exe "https://x6v9agzbqc.execute-api.eu-central-1.amazonaws.com/sensors/temperature-01/history?from=2026-12-01T15:00:00Z&to=2026-12-01T17:00:00Z&limit=10"
```

Приклад відповіді:

```json
[
  {
    "sensor_id": "temperature-01",
    "sensor_type": "temperature",
    "value": 23.45,
    "unit": "C",
    "location": {"lat": 49.83826, "lon": 24.02324},
    "measured_at": "2026-12-01T15:30:00.000Z",
    "processed": {
      "value_c": 23.45,
      "in_range": true,
      "anomaly": false
    }
  }
]
```

Результат сортується за `measured_at DESC`.

## Підключення до RDS

Обробна й читаюча Lambda-функції знаходяться в приватних підмережах.
Параметри PostgreSQL зберігаються в AWS Secrets Manager і читаються через
SDK під час виконання.

Кожен виклик створює або повторно використовує підключення в пам'яті
виконуваного середовища. Підключення закривається при завершенні контейнера.
Для serverless кількість одночасних підключень є обмеженням, бо кожна Lambda
може масштабуватися окремо й прив'язати нове з'єднання до RDS.

У цій реалізації виконання не тримає довгий пул у глобальному контексті
одного викликання, а повторне використання всередині warm Lambda обмежене
і є очевидним. Для більшого навантаження було б доречно встановити RDS Proxy
або використовувати Data API.

import json
import os
from decimal import Decimal

import boto3
from botocore.exceptions import ClientError
import psycopg2
from psycopg2.extras import Json


dynamodb = boto3.resource("dynamodb")
processed_table = dynamodb.Table(os.environ["PROCESSED_TABLE"])
state_table = dynamodb.Table(os.environ["SENSOR_STATE_TABLE"])
secrets = boto3.client("secretsmanager")
database_connection = None


SENSOR_LIMITS = {
    "temperature": (-40.0, 85.0),
    "humidity": (0.0, 100.0),
    "light": (0.0, 100000.0),
}


def validate(payload):
    required = {
        "sensor_id",
        "sensor_type",
        "value",
        "unit",
        "location",
        "measured_at",
    }
    missing = required - payload.keys()
    if missing:
        raise ValueError(f"Missing fields: {', '.join(sorted(missing))}")
    if not isinstance(payload["sensor_id"], str) or not payload["sensor_id"].strip():
        raise ValueError("sensor_id must be a non-empty string")
    if payload["sensor_type"] not in SENSOR_LIMITS:
        raise ValueError(f"Unknown sensor type: {payload['sensor_type']}")
    if isinstance(payload["value"], bool) or not isinstance(payload["value"], (int, float)):
        raise ValueError("value must be a number")
    if not isinstance(payload["location"], dict):
        raise ValueError("location must be an object")


def process_temperature(payload):
    value = float(payload["value"])
    in_range = SENSOR_LIMITS["temperature"][0] <= value <= SENSOR_LIMITS["temperature"][1]
    return {
        "value_c": value,
        "in_range": in_range,
        "anomaly": not in_range,
    }


def process_humidity(payload):
    value = float(payload["value"])
    in_range = SENSOR_LIMITS["humidity"][0] <= value <= SENSOR_LIMITS["humidity"][1]
    return {
        "value_percent": value,
        "in_range": in_range,
        "anomaly": not in_range,
    }


def process_light(payload):
    lux = float(payload["value"])
    lumens = lux
    in_range = SENSOR_LIMITS["light"][0] <= lux <= SENSOR_LIMITS["light"][1]
    return {
        "value_lx": lux,
        "lumens_at_one_square_meter": round(lumens, 2),
        "in_range": in_range,
        "anomaly": not in_range,
    }


PROCESSORS = {
    "temperature": process_temperature,
    "humidity": process_humidity,
    "light": process_light,
}


def get_previous(sensor_id):
    result = state_table.get_item(Key={"sensor_id": sensor_id})
    item = result.get("Item")
    if not item:
        return None
    value = item.get("value")
    return float(value) if value is not None else None


def decimal(value):
    return Decimal(str(round(float(value), 6)))


def get_database_connection():
    global database_connection
    if database_connection is not None and not database_connection.closed:
        return database_connection

    secret = secrets.get_secret_value(SecretId=os.environ["DB_SECRET_ARN"])
    config = json.loads(secret["SecretString"])
    database_connection = psycopg2.connect(
        host=config["host"],
        port=config["port"],
        dbname=config["dbname"],
        user=config["username"],
        password=config["password"],
        connect_timeout=5,
        sslmode="require",
    )
    database_connection.autocommit = False
    return database_connection


def ensure_history_schema():
    connection = get_database_connection()
    with connection.cursor() as cursor:
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS measurements (
                message_id TEXT PRIMARY KEY,
                sensor_id TEXT NOT NULL,
                sensor_type TEXT NOT NULL,
                value DOUBLE PRECISION NOT NULL,
                unit TEXT NOT NULL,
                lat DOUBLE PRECISION NOT NULL,
                lon DOUBLE PRECISION NOT NULL,
                measured_at TIMESTAMPTZ NOT NULL,
                processed JSONB NOT NULL
            )
            """
        )
        cursor.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_measurements_sensor_time
            ON measurements (sensor_id, measured_at DESC)
            """
        )
    connection.commit()


def store_postgres(payload, processed, message_id):
    connection = get_database_connection()
    location = payload["location"]
    with connection.cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO measurements (
                message_id, sensor_id, sensor_type, value, unit,
                lat, lon, measured_at, processed
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s::TIMESTAMPTZ, %s)
            ON CONFLICT (message_id) DO NOTHING
            RETURNING message_id
            """,
            (
                message_id,
                payload["sensor_id"],
                payload["sensor_type"],
                float(payload["value"]),
                payload["unit"],
                float(location["lat"]),
                float(location["lon"]),
                payload["measured_at"],
                Json(processed),
            ),
        )
        inserted = cursor.fetchone() is not None
    connection.commit()
    return inserted


def update_state(payload, processed):
    sensor_id = payload["sensor_id"]
    previous = get_previous(sensor_id)
    deviation = None
    if previous is not None:
        deviation = round(float(payload["value"]) - previous, 6)

    if processed["anomaly"] is False and deviation is not None:
        if payload["sensor_type"] == "temperature" and abs(deviation) > 10:
            processed["anomaly"] = True
            processed["reason"] = "Temperature changed by more than 10 units"
        elif payload["sensor_type"] == "humidity" and abs(deviation) > 20:
            processed["anomaly"] = True
            processed["reason"] = "Humidity changed by more than 20 percent"
        elif payload["sensor_type"] == "light" and abs(deviation) > 500:
            processed["anomaly"] = True
            processed["reason"] = "Illuminance changed by more than 500 lx"

    processed["previous_value"] = previous
    processed["deviation"] = deviation

    state_table.update_item(
        Key={"sensor_id": sensor_id},
        UpdateExpression="SET #v=:v, #t=:t, #m=:m",
        ExpressionAttributeNames={
            "#v": "value",
            "#t": "sensor_type",
            "#m": "measured_at",
        },
        ExpressionAttributeValues={
            ":v": decimal(payload["value"]),
            ":t": payload["sensor_type"],
            ":m": payload["measured_at"],
        },
    )


def already_processed(message_id):
    result = processed_table.get_item(
        Key={"message_id": message_id},
        ConsistentRead=True,
    )
    return "Item" in result


def store_processed(payload, processed, message_id):
    if already_processed(message_id):
        return False

    try:
        processed_table.put_item(
            Item={
                "message_id": message_id,
                "sensor_id": payload["sensor_id"],
                "sensor_type": payload["sensor_type"],
                "measured_at": payload["measured_at"],
                "processed": json.dumps(processed, ensure_ascii=False),
            },
            ConditionExpression="attribute_not_exists(message_id)",
        )
    except ClientError as error:
        if error.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return False
        raise
    return True


def lambda_handler(event, context):
    failures = []
    ensure_history_schema()

    for record in event.get("Records", []):
        try:
            payload = json.loads(record["body"])
            validate(payload)

            message_id = payload.pop("_message_id", record["messageId"])

            processed = PROCESSORS[payload["sensor_type"]](payload)
            update_state(payload, processed)

            postgres_inserted = store_postgres(payload, processed, message_id)
            ddb_inserted = store_processed(payload, processed, message_id)

            if not ddb_inserted:
                print(json.dumps({
                    "duplicate": True,
                    "postgres_duplicate": not postgres_inserted,
                    "message_id": message_id,
                }))
                continue

            print(json.dumps({
                "processed": True,
                "message_id": message_id,
                "sensor_id": payload["sensor_id"],
                "sensor_type": payload["sensor_type"],
                "result": processed,
            }, ensure_ascii=False))
        except Exception as error:
            print(json.dumps({
                "processed": False,
                "message_id": record.get("messageId"),
                "error": str(error),
            }, ensure_ascii=False))
            failures.append({"itemIdentifier": record["messageId"]})

    return {"batchItemFailures": failures}

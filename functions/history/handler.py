import json
import os
from datetime import datetime

import boto3
import psycopg2


secrets = boto3.client("secretsmanager")
database_connection = None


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
    return database_connection


def parse_iso8601(value, name):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            raise ValueError
        return parsed
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be ISO 8601 with timezone")


def json_response(status, body):
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body, ensure_ascii=False, default=str),
    }


def lambda_handler(event, context):
    try:
        sensor_id = event["pathParameters"]["sensor_id"]
        params = event.get("queryStringParameters") or {}

        from_value = parse_iso8601(params.get("from"), "from")
        to_value = parse_iso8601(params.get("to"), "to")
        limit = int(params.get("limit", "100"))
        if limit < 1 or limit > 1000:
            raise ValueError("limit must be from 1 to 1000")

        conditions = ["sensor_id = %s"]
        arguments = [sensor_id]
        if from_value:
            conditions.append("measured_at >= %s")
            arguments.append(from_value)
        if to_value:
            conditions.append("measured_at <= %s")
            arguments.append(to_value)
        arguments.append(limit)

        connection = get_database_connection()
        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                SELECT sensor_id, sensor_type, value, unit, lat, lon,
                       measured_at, processed
                FROM measurements
                WHERE {' AND '.join(conditions)}
                ORDER BY measured_at DESC
                LIMIT %s
                """,
                arguments,
            )
            rows = cursor.fetchall()

        measurements = [
            {
                "sensor_id": row[0],
                "sensor_type": row[1],
                "value": row[2],
                "unit": row[3],
                "location": {"lat": row[4], "lon": row[5]},
                "measured_at": row[6].isoformat(),
                "processed": row[7],
            }
            for row in rows
        ]
        return json_response(200, measurements)
    except (ValueError, KeyError) as error:
        return json_response(400, {"error": str(error)})
    except Exception as error:
        print(json.dumps({"error": str(error)}))
        return json_response(500, {"error": "Unable to read measurement history"})

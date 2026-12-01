import json
import os
import uuid
from datetime import datetime

import boto3


sqs = boto3.client("sqs")
secrets = boto3.client("secretsmanager")
API_KEY = None

SENSOR_TYPES = {
    "temperature": "C",
    "humidity": "%",
    "light": "lx",
}


def get_api_key():
    global API_KEY
    if API_KEY is None:
        response = secrets.get_secret_value(
            SecretId=os.environ["API_KEY_SECRET_ARN"]
        )
        API_KEY = response["SecretString"]
    return API_KEY


def response(status, body):
    return {
        "statusCode": status,
        "headers": {
            "Content-Type": "application/json",
        },
        "body": json.dumps(body, ensure_ascii=False),
    }


def is_iso8601_utc(value):
    if not isinstance(value, str):
        return False
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.tzinfo is not None
    except (TypeError, ValueError):
        return False


def validate(payload):
    if not isinstance(payload, dict):
        return "Request body must be a JSON object."

    required = [
        "sensor_id",
        "sensor_type",
        "value",
        "unit",
        "location",
        "measured_at",
    ]
    missing = [field for field in required if field not in payload]
    if missing:
        return f"Missing required fields: {', '.join(missing)}"

    if not isinstance(payload["sensor_id"], str) or not payload["sensor_id"].strip():
        return "sensor_id must be a non-empty string."

    sensor_type = payload["sensor_type"]
    if sensor_type not in SENSOR_TYPES:
        return "sensor_type must be one of: temperature, humidity, light."

    if payload["unit"] != SENSOR_TYPES[sensor_type]:
        return f"unit must be '{SENSOR_TYPES[sensor_type]}' for {sensor_type}."

    if isinstance(payload["value"], bool) or not isinstance(payload["value"], (int, float)):
        return "value must be a number."

    location = payload["location"]
    if not isinstance(location, dict):
        return "location must be an object."
    if "lat" not in location or "lon" not in location:
        return "location must contain lat and lon."
    if (
        isinstance(location["lat"], bool)
        or isinstance(location["lon"], bool)
        or not isinstance(location["lat"], (int, float))
        or not isinstance(location["lon"], (int, float))
    ):
        return "location.lat and location.lon must be numbers."
    if not -90 <= location["lat"] <= 90:
        return "location.lat must be in the range -90 to 90."
    if not -180 <= location["lon"] <= 180:
        return "location.lon must be in the range -180 to 180."

    if not is_iso8601_utc(payload["measured_at"]):
        return "measured_at must be ISO 8601 with a UTC timezone."

    return None


def lambda_handler(event, context):
    headers = event.get("headers") or {}
    api_key_header = next(
        (
            value
            for name, value in headers.items()
            if name.lower() == "x-api-key"
        ),
        None,
    )
    if not api_key_header or not get_api_key():
        return response(401, {"error": "Unauthorized"})
    if api_key_header != get_api_key():
        return response(403, {"error": "Invalid API key"})

    try:
        payload = json.loads(event.get("body") or "")
    except (json.JSONDecodeError, UnicodeDecodeError):
        return response(400, {"error": "Request body must be valid JSON."})

    validation_error = validate(payload)
    if validation_error:
        return response(400, {"error": validation_error})

    message_id = str(uuid.uuid4())
    payload["_message_id"] = message_id

    result = sqs.send_message(
        QueueUrl=os.environ["QUEUE_URL"],
        MessageBody=json.dumps(payload, ensure_ascii=False),
    )

    return response(
        202,
        {
            "message": "Measurement accepted",
            "message_id": message_id,
            "queue_message_id": result["MessageId"],
        },
    )

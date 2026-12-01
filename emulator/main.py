import json
import os
import signal
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone


DEFAULT_SENSORS = [
    {
        "sensor_id": "temperature-01",
        "sensor_type": "temperature",
        "unit": "C",
        "interval_ms": 100,
        "location": {"lat": 49.83826, "lon": 24.02324},
    },
    {
        "sensor_id": "humidity-01",
        "sensor_type": "humidity",
        "unit": "%",
        "interval_ms": 50,
        "location": {"lat": 49.83826, "lon": 24.02324},
    },
    {
        "sensor_id": "light-01",
        "sensor_type": "light",
        "unit": "lx",
        "interval_ms": 20,
        "location": {"lat": 49.83826, "lon": 24.02324},
    },
]


class Emulator:
    def __init__(self) -> None:
        self.endpoint = os.getenv("INGEST_ENDPOINT", "").strip()
        self.api_key = os.getenv("IOT_API_KEY", "").strip()
        self.duration_seconds = int(os.getenv("RUN_DURATION_SECONDS", "300"))
        self.timeout_seconds = float(os.getenv("HTTP_TIMEOUT_SECONDS", "5"))
        self.running = True
        self.sent = 0
        self.errors = 0

    def load_sensor(self, sensor_id: str, defaults: dict) -> dict:
        prefix = sensor_id.upper().replace("-", "_")
        interval_ms = int(
            os.getenv(f"{prefix}_INTERVAL_MS", str(defaults["interval_ms"]))
        )
        if interval_ms < 20 or interval_ms > 100:
            raise ValueError(
                f"{prefix}_INTERVAL_MS must be from 20 to 100 milliseconds"
            )

        return {
            **defaults,
            "interval_ms": interval_ms,
            "sensor_id": os.getenv(f"{prefix}_ID", defaults["sensor_id"]),
            "location": {
                "lat": float(
                    os.getenv(
                        f"{prefix}_LAT",
                        str(defaults["location"]["lat"]),
                    )
                ),
                "lon": float(
                    os.getenv(
                        f"{prefix}_LON",
                        str(defaults["location"]["lon"]),
                    )
                ),
            },
        }

    def generate_value(self, sensor_type: str) -> float:
        timestamp = time.time()
        if sensor_type == "temperature":
            value = 20.0 + 8.0 * ((timestamp % 60) / 60)
        elif sensor_type == "humidity":
            value = 40.0 + 25.0 * ((timestamp % 40) / 40)
        else:
            value = 300.0 + 700.0 * ((timestamp % 30) / 30)
        return round(value, 2)

    def send(self, sensor: dict) -> None:
        payload = {
            "sensor_id": sensor["sensor_id"],
            "sensor_type": sensor["sensor_type"],
            "value": self.generate_value(sensor["sensor_type"]),
            "unit": sensor["unit"],
            "location": sensor["location"],
            "measured_at": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace(
                "+00:00", "Z"
            ),
        }
        body = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            self.endpoint,
            data=body,
            headers={
                "Content-Type": "application/json",
                "x-api-key": self.api_key,
            },
            method="POST",
        )

        try:
            with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                response.read()
                if 200 <= response.status < 300:
                    self.sent += 1
                else:
                    self.errors += 1
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError) as error:
            self.errors += 1
            print(
                f"[ERROR] {sensor['sensor_id']}: {error}",
                file=sys.stderr,
            )

    def log_status(self) -> None:
        print(
            f"[STATUS] sent={self.sent} errors={self.errors}",
            flush=True,
        )

    def stop(self, *_: object) -> None:
        self.running = False

    def run(self) -> int:
        if not self.endpoint:
            print("[ERROR] INGEST_ENDPOINT is required", file=sys.stderr)
            return 2
        if not self.api_key:
            print("[ERROR] IOT_API_KEY is required", file=sys.stderr)
            return 2

        if self.duration_seconds < 1:
            print("[ERROR] RUN_DURATION_SECONDS must be at least 1", file=sys.stderr)
            return 2

        sensors = []
        for defaults in DEFAULT_SENSORS:
            sensors.append(self.load_sensor(defaults["sensor_id"], defaults))

        signal.signal(signal.SIGINT, self.stop)
        signal.signal(signal.SIGTERM, self.stop)

        deadline = time.monotonic() + self.duration_seconds
        next_send = {
            sensor["sensor_id"]: time.monotonic()
            for sensor in sensors
        }
        last_status = time.monotonic()

        print(
            f"[START] endpoint={self.endpoint} duration={self.duration_seconds}s",
            flush=True,
        )

        while self.running and time.monotonic() < deadline:
            now = time.monotonic()

            for sensor in sensors:
                sensor_id = sensor["sensor_id"]
                if now >= next_send[sensor_id]:
                    self.send(sensor)
                    next_send[sensor_id] = now + sensor["interval_ms"] / 1000

            if now - last_status >= 5:
                self.log_status()
                last_status = now

            time.sleep(0.005)

        self.log_status()
        print("[STOP] emulator stopped", flush=True)
        return 0


if __name__ == "__main__":
    raise SystemExit(Emulator().run())

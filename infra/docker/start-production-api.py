"""Attendre PostgreSQL, y compris au redémarrage par Docker hors Compose."""

import os
import time

import psycopg


database_url = os.environ["GROUNDTRUTH_DATABASE_URL"]
deadline = time.monotonic() + 90
while True:
    try:
        with psycopg.connect(database_url, connect_timeout=3):
            break
    except psycopg.OperationalError:
        if time.monotonic() >= deadline:
            raise SystemExit("PostgreSQL indisponible après 90 secondes.")
        time.sleep(2)

uvicorn = "/app/.venv/bin/uvicorn"
os.execv(uvicorn, [uvicorn, "groundtruth.api:app", "--host", "0.0.0.0", "--port", "8000"])

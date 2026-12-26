#!/bin/sh
# Start script for hosts that give us a PORT (Maritime, Render, ...).
set -e

PYBIN="${PYTHON:-python}"

if [ "$SEED_DEMO" = "1" ]; then
    echo "seeding demo family"
    "$PYBIN" scripts/seed.py
fi

exec "$PYBIN" -m uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8080}"

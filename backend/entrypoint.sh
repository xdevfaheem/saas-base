#!/bin/sh
set -e

# run migrations before starting the server
alembic upgrade head
exec gunicorn app.server:app \
    --worker-class uvicorn.workers.UvicornWorker \
    --workers "${WEB_CONCURRENCY:-2}" \
    --bind 0.0.0.0:8000 \
    --forwarded-allow-ips "*" \
    --access-logfile -

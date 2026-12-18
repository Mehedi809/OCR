#!/bin/sh
# Runs on every start: apply DB migrations, make sure the admin account exists, then serve.
set -e
python manage.py migrate --noinput
python manage.py ensure_admin
if [ "$SEED_SAMPLE" = "1" ]; then python manage.py seed_sample; fi
# 1 worker + a few threads keeps memory low on small servers; OCR itself is limited by OCR_CONCURRENCY.
exec gunicorn config.wsgi:application --bind "0.0.0.0:${PORT:-10000}" --workers 1 --threads 4 --timeout 120

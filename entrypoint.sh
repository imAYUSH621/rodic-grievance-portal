#!/bin/sh
set -e
python manage.py migrate --noinput
python manage.py collectstatic --noinput >/dev/null 2>&1 || true
python manage.py seed_demo
exec gunicorn config.wsgi:application --bind 0.0.0.0:${PORT:-8000} --workers 2

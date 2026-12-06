#!/bin/sh
set -e
python manage.py migrate --noinput
python manage.py collectstatic --noinput >/dev/null 2>&1 || true
python manage.py seed_demo
# Free-tier friendly: the escalation sweep can run in-process.
# docker compose runs it as its own service instead (RUN_ESCALATOR=false).
if [ "${RUN_ESCALATOR:-true}" = "true" ]; then
  python manage.py escalation_daemon &
fi
exec gunicorn config.wsgi:application --bind 0.0.0.0:${PORT:-8000} --workers 2

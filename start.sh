#!/usr/bin/env bash
set -eu
export DJANGO_SETTINGS_MODULE=config.settings.production

echo "Running migrations before starting server..."
python manage.py migrate --no-input

echo "Preparing subject and language choices..."
python manage.py seed_data --lookups-only

echo "Starting Daphne server..."
exec daphne -b 0.0.0.0 -p ${PORT:-8000} config.asgi:application

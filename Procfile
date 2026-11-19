release: python manage.py migrate --noinput
web: gunicorn config.wsgi:application --bind 0.0.0.0:$PORT --workers ${WEB_CONCURRENCY:-3} --timeout 60
worker: celery -A config worker -B -l info --concurrency ${CELERY_CONCURRENCY:-2}

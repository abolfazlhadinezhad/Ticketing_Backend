FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && useradd --system --uid 10001 --create-home ticketing \
    && mkdir -p staticfiles media \
    && chown -R ticketing:ticketing staticfiles media

COPY manage.py .
COPY config/ config/
COPY apps/ apps/
USER ticketing
EXPOSE 8000

CMD ["sh", "-c", "python manage.py collectstatic --noinput --verbosity 0 && exec gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 2"]

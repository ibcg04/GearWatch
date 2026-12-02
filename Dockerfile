# Backend de GearWatch (v0.9, D1): api, migrate y worker usan esta imagen.
FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    LOG_FORMAT=json

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && useradd --create-home --uid 10001 gearwatch

COPY alembic.ini scraper.py ./
COPY alembic ./alembic
COPY app ./app
RUN mkdir -p /app/data && chown gearwatch /app/data

USER gearwatch
EXPOSE 8000
CMD ["uvicorn", "app.api.main:app", "--host", "0.0.0.0", "--port", "8000"]

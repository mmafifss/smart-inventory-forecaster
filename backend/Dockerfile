FROM python:3.11-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends libpq5 \
    && rm -rf /var/lib/apt/lists/*

COPY analytics_engine/requirements.txt /app/analytics_engine/requirements.txt
COPY backend/requirements.txt /app/backend/requirements.txt

RUN pip install --no-cache-dir -r /app/analytics_engine/requirements.txt \
    && pip install --no-cache-dir -r /app/backend/requirements.txt

COPY analytics_engine /app/analytics_engine
COPY backend /app/backend
COPY database/seed.py /app/database/seed.py
COPY database/migrate.py /app/database/migrate.py
COPY database/migrations /app/database/migrations

EXPOSE 8000

CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]

FROM python:3.12-slim

WORKDIR /app

COPY pyproject.toml .
COPY app ./app
COPY tests ./tests
COPY alembic ./alembic
COPY alembic.ini .

RUN pip install --no-cache-dir --upgrade pip && pip install --no-cache-dir ".[dev]"

EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && python -m app.seed && uvicorn app.main:app --host 0.0.0.0 --port 8000"]

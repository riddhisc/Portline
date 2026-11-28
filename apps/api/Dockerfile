# Multi-stage Dockerfile for Portline API (Non-root, Security Hardened)

# Stage 1: Build virtualenv
FROM python:3.12-slim AS builder

WORKDIR /build

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# INSTALL_DEV=true (default) keeps pytest/ruff/mypy in the image so `docker exec ... pytest` works
# locally. For production build with:  --build-arg INSTALL_DEV=false
ARG INSTALL_DEV=true
COPY pyproject.toml .
RUN pip install --no-cache-dir --upgrade pip \
    && if [ "$INSTALL_DEV" = "true" ]; then pip install --no-cache-dir ".[dev]"; \
       else pip install --no-cache-dir .; fi

# Stage 2: Minimal Runtime
FROM python:3.12-slim AS runner

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Create unprivileged service user
RUN groupadd -g 1001 portline && \
    useradd -u 1001 -g portline -m -s /bin/bash portline

COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY --chown=portline:portline pyproject.toml .
COPY --chown=portline:portline alembic.ini .
COPY --chown=portline:portline alembic ./alembic
COPY --chown=portline:portline app ./app
COPY --chown=portline:portline tests ./tests

USER portline

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# SKIP_SEED=true skips the demo users/data (use it for any public deployment).
CMD ["sh", "-c", "alembic upgrade head && ( [ \"$SKIP_SEED\" = \"true\" ] || python -m app.seed ) && uvicorn app.main:app --host 0.0.0.0 --port 8000"]

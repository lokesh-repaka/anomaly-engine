# ── Stage 1: Builder ──
FROM python:3.13-slim AS builder

WORKDIR /app

# Install system build dependencies and uv for fast, reliable package resolution
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install uv package installer
COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/uv

# Create virtual environment
ENV VIRTUAL_ENV=/opt/venv
RUN uv venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Copy package definition and install production dependencies
COPY pyproject.toml README.md MVP_BLUEPRINT.md ./
RUN uv pip install --no-cache -r pyproject.toml --extra-index-url https://download.pytorch.org/whl/cpu

# Copy application source to install local package in editable or wheel mode
COPY src/ ./src/
RUN uv pip install --no-cache --no-deps -e .


# ── Stage 2: Production Runtime ──
FROM python:3.13-slim AS runtime

WORKDIR /app

# Install runtime dependencies (curl for container healthcheck, libpq5 for Postgres)
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    libpq5 \
    && rm -rf /var/lib/apt/lists/*

# Create dedicated non-root user and group
RUN groupadd -r appgroup && useradd -r -g appgroup -d /app -s /sbin/nologin appuser

# Copy virtualenv from builder stage
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

# Copy application code, migrations, configs, and pre-trained model artifacts
COPY src/ ./src/
COPY migrations/ ./migrations/
COPY alembic.ini ./
COPY artifacts/ ./artifacts/
COPY monitoring/ ./monitoring/
COPY feature_store/ ./feature_store/
COPY scripts/ ./scripts/
COPY params.yaml dvc.yaml ./
RUN mkdir -p /app/models/laya && chown -R appuser:appgroup /app/models

# Change ownership to non-root user
RUN chown -R appuser:appgroup /app

# Container Health Check (NFR-702)
HEALTHCHECK --interval=15s --timeout=5s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# Switch to non-root user
USER appuser

EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && uvicorn src.main:app --host 0.0.0.0 --port 8000"]

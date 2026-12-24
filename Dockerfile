FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright

WORKDIR /app

# Copy project metadata and source
COPY pyproject.toml README.md LICENSE alembic.ini ./
COPY alembic ./alembic
COPY app ./app
COPY exports/.gitkeep ./exports/.gitkeep

# Install system lib needed by Playwright's bundled Node driver, Python deps, and Chromium
RUN apt-get update \
    && apt-get install -y --no-install-recommends libatomic1 \
    && pip install --upgrade pip \
    && pip install . \
    && playwright install --with-deps chromium \
    && rm -rf /var/lib/apt/lists/*

# Run as non-root user
RUN useradd --create-home --shell /bin/bash appuser \
    && mkdir -p /app/exports \
    && chown -R appuser:appuser /app /ms-playwright

USER appuser

EXPOSE 8000

CMD ["sh", "-c", "if [ -n \"$DATABASE_URL\" ]; then alembic upgrade head; fi && uvicorn app.main:app --host 0.0.0.0 --port 8000"]

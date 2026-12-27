FROM python:3.11-slim

WORKDIR /app

# PostgreSQL client tools (pg_dump / pg_restore) for native database backups.
# Version 16 matches the postgres:16 service in docker-compose.yml.
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl ca-certificates gnupg \
    && install -d /usr/share/postgresql-common/pgdg \
    && curl -fsSL -o /usr/share/postgresql-common/pgdg/apt.postgresql.org.asc \
        https://www.postgresql.org/media/keys/ACCC4CF8.asc \
    && . /etc/os-release \
    && echo "deb [signed-by=/usr/share/postgresql-common/pgdg/apt.postgresql.org.asc] https://apt.postgresql.org/pub/repos/apt ${VERSION_CODENAME}-pgdg main" \
        > /etc/apt/sources.list.d/pgdg.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends postgresql-client-16 \
    && rm -rf /var/lib/apt/lists/*

# Reproducible install: requirements.lock pins every transitive dependency
# resolved on Python 3.11 (generate with the command in docs/DEPLOYMENT.md).
COPY requirements.txt requirements.lock /app/
RUN pip install --no-cache-dir -r requirements.lock

COPY . /app

ENV VENTUREX_DATABASE_URL=sqlite:////data/venturex.db
ENV VENTUREX_REPORTS_DIR=/data/reports
ENV VENTUREX_ENFORCE_AUTH=true

EXPOSE 8000

# One worker is required: restore draining counts in-flight requests in the
# worker that runs the restore. Shared maintenance state blocks other workers,
# but only one uvicorn worker is supported (production checks reject more).
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--timeout-graceful-shutdown", "20"]

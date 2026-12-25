# Base of the browser tests in GitHub (.github/workflows/e2e.yml): what server/memory_platform/Dockerfile.e2e takes from the `test` target of the server (PostgreSQL 17 with pgvector and
# the libraries of the server), without running the whole backend suite, which is the last step of that target.
FROM kairos-postgres:e2e
USER root
RUN apt-get update && apt-get install -y --no-install-recommends python3 python3-venv \
    && rm -rf /var/lib/apt/lists/*
RUN python3 -m venv /opt/memory-venv
ENV PATH=/opt/memory-venv/bin:$PATH PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/server
COPY server/memory_platform/requirements.txt /tmp/memory-requirements.txt
RUN pip install --no-cache-dir -r /tmp/memory-requirements.txt
WORKDIR /app
COPY --chown=postgres:postgres docs/contracts /app/docs/contracts
USER postgres

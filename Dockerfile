# Build: docker build --build-context common=../vehicle-debts-common -t debts-search-api .
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Third-party dependencies (service + shared library + setuptools build backend), pinned with
# hashes: a tampered or unexpected release fails the build instead of entering the image.
COPY requirements.lock ./
RUN pip install --require-hashes -r requirements.lock

# Shared library, delivered as the named build context "common".
# --no-deps: everything is already installed; --no-build-isolation: reuse the pinned setuptools.
COPY --from=common pyproject.toml README.md /common/
COPY --from=common src /common/src
RUN pip install --no-deps --no-build-isolation /common

COPY pyproject.toml ./
COPY app ./app
RUN pip install --no-deps --no-build-isolation .

RUN useradd --system --no-create-home --uid 10001 appuser
USER appuser

EXPOSE 8001

# Start period covers the wait for PostgreSQL on startup.
HEALTHCHECK --interval=10s --timeout=3s --start-period=60s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8001/health', timeout=2)"]

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8001", "--no-access-log"]

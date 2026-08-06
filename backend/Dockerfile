# syntax=docker/dockerfile:1
#
# Phase 020 remediation (M-003): digest-pinned base image (was a moving
# `python:3.12-slim` tag), uv-driven install from the frozen lockfile (was
# unpinned `pip install .`), migrations/alembic.ini included (were missing —
# the image could not run `alembic upgrade head`), non-root runtime user (was
# root), and a real HEALTHCHECK (was none).

FROM python:3.12-slim@sha256:646fb0bca3dd3ea1bcc6feb72c17ed16eed6e10cffc732fcc1478bd3e7f02d7b AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy

# Pinned to the same uv release the project's CI and lockfile use.
COPY --from=ghcr.io/astral-sh/uv@sha256:3d868e555f8f1dbc324afa005066cd11e1053fc4743b9808ca8025283e65efa5 /uv /uvx /bin/

WORKDIR /app

# Dependencies first (layer caches independently of source changes).
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project

COPY src ./src
COPY migrations ./migrations
COPY alembic.ini ./
RUN uv sync --frozen

FROM python:3.12-slim@sha256:646fb0bca3dd3ea1bcc6feb72c17ed16eed6e10cffc732fcc1478bd3e7f02d7b

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:${PATH}"

RUN groupadd --system --gid 1000 scout \
    && useradd --system --uid 1000 --gid scout --home-dir /app --shell /usr/sbin/nologin scout

WORKDIR /app
COPY --from=builder --chown=scout:scout /app /app

USER scout

EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=5 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8000/health/live', timeout=2).status == 200 else 1)"

CMD ["uvicorn", "scout.api.main:app", "--host", "0.0.0.0", "--port", "8000"]

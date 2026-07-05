FROM python:3.14-slim AS builder

# install uv
COPY --from=ghcr.io/astral-sh/uv:0.8.6 /uv /uvx /usr/local/bin/

# silence uv complaining about not being able to use hard links,
# tell uv to byte-compile packages for faster application startups,
# prevent uv from accidentally downloading isolated Python builds,
# pick python 3.14, don't install dev dependencies
ENV \
    UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    UV_PYTHON_DOWNLOADS=never \
    UV_PYTHON=python3.14 \
    UV_NO_DEV=1

WORKDIR /app

# install third-party dependencies first — layer is only invalidated
# when pyproject.toml or uv.lock changes, not on every code change
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    uv sync --frozen --no-install-project

COPY . .

# ensure entrypoint is executable before it's copied to the final stage
RUN chmod +x entrypoint.sh


FROM python:3.14-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    libmagic1 \
    file \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

ENV PATH="/app/.venv/bin:$PATH"

# copy the built app
COPY --from=builder /app /app

# non-root user (after the copy so ownership is consistent)
RUN useradd -m -u 1000 appuser
USER appuser

EXPOSE 8000

# no. of gunicorn worker processes (override in docker compose or .env)
ENV WEB_CONCURRENCY=2

ENTRYPOINT ["/app/entrypoint.sh"]


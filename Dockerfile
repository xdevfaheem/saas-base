# non-root user
RUN useradd -m appuser
USER appuser

FROM python:3.14-slim AS builder

# installing uv
COPY --from=ghcr.io/astral-sh/uv:0.8.6 /uv /uvx /usr/local/bin/

# silence uv complaining about not being able to use hard links, 
# tell uv to byte-compile packages for faster application startups,
# prevent uv from accidentally downloading isolated Python builds,
# pick python 3.14
# don't install dev dependencies
ENV \
    UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    UV_PYTHON_DOWNLOADS=never \
    UV_PYTHON=python3.14 \
    UV_NO_DEV=1

# setup working directory
WORKDIR /app

# install only third-party dependencies.
# this layer is invalidated only when pyproject.toml or uv.lock changes.
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    uv sync --frozen --no-install-project

COPY . .

# final build
FROM python:3.14-slim

WORKDIR /app

# extending path with virtual env's bin dir, for uvicorn to be found
ENV PATH="/app/.venv/bin:$PATH"

# copy the built application (source and venv)
COPY --from=builder /app /app

# exposing the port the app runs on
EXPOSE 8000

# launch the server
CMD ["uvicorn", "app.server:app", "--host", "0.0.0.0", "--port", "8000"]

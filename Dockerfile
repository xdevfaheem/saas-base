# Install python
FROM python:3.12-slim

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

# - Silence uv complaining about not being able to use hard links,
# - tell uv to byte-compile packages for faster application startups,
# - prevent uv from accidentally downloading isolated Python builds,
# - pick a Python (use `/usr/bin/python3.12` on uv 0.5.0 and later),
ENV UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    UV_PYTHON_DOWNLOADS=never \
    UV_PYTHON=python3.12 \

# Set workdir
WORKDIR /app

# Copy the application into container
COPY . .

# install app dependencies
RUN set -ex uv sync --strict --no-cache

EXPOSE 8000

# Run gunicorn (master) with uvicorn workers
# sh -exc: -e fail fast, -x verbose, c command
# nproc number of workers
# bind on all interface
CMD ["sh", "-exc", "gunicorn app.main:app -k uvicorn.workers.UvicornWorker -w $(nproc) -b 0.0.0.0:8000"]

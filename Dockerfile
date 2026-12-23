# The API (us_rag/serve/api.py). Models run elsewhere and are reached over HTTP, so this image
# has no torch: the `embed` dependency group is left out on purpose.
#
# THE API HAS NO LOGIN. Inside the container it must listen on every interface, or Docker could
# not reach it. What keeps it private is how the port is published: only ever on this machine,
# `-p 127.0.0.1:8000:8000`, as docker-compose.yml does. Never publish it as `-p 8000:8000`.

FROM python:3.12-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.10.2 /uv /bin/uv
ENV UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-default-groups --no-install-project

FROM python:3.12-slim
RUN useradd --system --uid 10001 --no-create-home app \
    && install -d -o app /app/traces
WORKDIR /app
COPY --from=build /app/.venv .venv
COPY configurations.yaml ./
# Same folders as in the repository: the code finds configurations.yaml relative to itself.
COPY backend/src backend/src
# There is no git in here, so traces take the version from this build argument.
ARG CODE_VERSION=unknown
ENV PATH=/app/.venv/bin:$PATH \
    PYTHONPATH=/app/backend/src \
    PYTHONUNBUFFERED=1 \
    CODE_VERSION=$CODE_VERSION \
    API_HOST=0.0.0.0 \
    API_PORT=8000
USER app
EXPOSE 8000
# Only "does the process answer". GET /health also asks the database and every model server,
# which is too much to repeat every 30 seconds.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s CMD ["python", "-c", \
    "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/openapi.json', timeout=4)"]
CMD ["python", "-m", "us_rag.serve.api"]

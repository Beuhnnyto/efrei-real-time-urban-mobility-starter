# Image unique Voltaire : API (`voltaire api`), collecteur (`voltaire collect`),
# migrations (`voltaire init-db`) et banc Cassandra (`voltaire lab`).
FROM ghcr.io/astral-sh/uv:0.9.11 AS uv

FROM python:3.12.12-slim-bookworm AS build
COPY --from=uv /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
# Couche dépendances d'abord : elle n'est reconstruite que si le lockfile change
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY README.md ./
COPY src ./src
RUN uv sync --frozen --no-dev --no-editable

FROM python:3.12.12-slim-bookworm
ARG VERSION=dev
ARG VCS_REF=unknown
LABEL org.opencontainers.image.title="voltaire-api" \
      org.opencontainers.image.description="Voltaire — API, ETL et outils Cassandra" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.revision="${VCS_REF}"
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin voltaire
COPY --from=build /app/.venv /app/.venv
ENV PATH=/app/.venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    VOLTAIRE_VERSION=${VERSION}
USER 10001
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=20s \
  CMD python -c "import urllib.request,sys; urllib.request.urlopen('http://127.0.0.1:8000/api/health/live', timeout=2)" || exit 1
ENTRYPOINT ["voltaire"]
CMD ["api"]

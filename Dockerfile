ARG PYTHON_VERSION=3.11
ARG GIT_COMMIT=unknown
ARG VERSION=local

FROM python:${PYTHON_VERSION}-slim-bookworm

LABEL org.opencontainers.image.revision="${GIT_COMMIT}" \
      org.opencontainers.image.version="${VERSION}"

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src
COPY cli.py ./

RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir .

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app/src \
    PORT=8000 \
    HOST=0.0.0.0 \
    WORKERS=1

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=15s --retries=3 \
    CMD python -c "import os,urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.getenv(\"PORT\",\"8000\")}/health')" || exit 1

ENTRYPOINT ["python", "cli.py"]
CMD ["app"]

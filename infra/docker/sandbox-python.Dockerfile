FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HOME=/tmp

RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir pytest==8.3.4 \
    && groupadd -g 1000 sandbox \
    && useradd -u 1000 -g 1000 -m -d /tmp -s /sbin/nologin sandbox \
    && mkdir -p /workspace \
    && chown -R 1000:1000 /workspace

WORKDIR /workspace
USER 1000:1000

CMD ["pytest", "--version"]

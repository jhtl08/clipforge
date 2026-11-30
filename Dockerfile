FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/models \
    OMP_NUM_THREADS=6

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    fonts-dejavu-core \
    ca-certificates \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt requirements-dev.txt ./
RUN pip install --no-cache-dir -r requirements.txt -r requirements-dev.txt

COPY pyproject.toml README.md AGENTS.md ./
COPY .pi ./.pi
COPY src ./src
COPY assets ./assets
COPY config ./config
COPY tests ./tests

RUN pip install --no-cache-dir --no-deps -e .

ENTRYPOINT ["autoclipping"]
CMD ["--help"]

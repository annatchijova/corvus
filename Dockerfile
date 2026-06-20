FROM python:3.12-slim

LABEL maintainer="CORVUS Team"
LABEL description="CORVUS Slack Intent Analysis Agent"

# System deps (sqlite3 is stdlib, no extras needed)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python deps first (layer cache)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy source
COPY corvus/ ./corvus/
COPY main.py .

# Runtime data directory
RUN mkdir -p /data/corvus
ENV CORVUS_DB_PATH=/data/corvus/memory.db

# Non-root user
RUN useradd -m -u 1000 corvus && chown -R corvus:corvus /app /data
USER corvus

CMD ["python", "main.py"]

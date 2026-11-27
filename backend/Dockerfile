FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install python dependencies
COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt

# Copy source code and data
COPY backend /app/backend
COPY data /app/data
COPY run.py /app/run.py

WORKDIR /app

EXPOSE 8000

# Precompute cache and start server
CMD ["python", "run.py"]

FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    postgresql-client \
    libpq-dev \
    gcc \
    libmagic1 \
    && rm -rf /var/lib/apt/lists/*

# Copy application source before installing dependencies.
# Supports both repository-root and readnwin-backend build contexts.
COPY . .

# Install Python dependencies from whichever context layout is present.
RUN if [ -f readnwin-backend/requirements.txt ]; then \
        pip install --no-cache-dir -r readnwin-backend/requirements.txt; \
    else \
        pip install --no-cache-dir -r requirements.txt; \
    fi

# Create storage directory structure (will be mounted as volume)
RUN mkdir -p /app/storage/books /app/storage/covers /app/storage/samples /app/storage/images


# Expose port
EXPOSE 8000

# Healthcheck
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
    CMD echo "healthy"

# Run the application from the backend directory in either build-context layout.
CMD ["sh", "-c", "cd /app/readnwin-backend 2>/dev/null || cd /app; exec uvicorn main:app --host 0.0.0.0 --port 8000"]

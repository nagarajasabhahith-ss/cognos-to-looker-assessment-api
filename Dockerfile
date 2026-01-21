FROM python:3.12-slim

WORKDIR /app

# Install system dependencies for lxml
RUN apt-get update && apt-get install -y \
    libxml2-dev \
    libxslt-dev \
    && rm -rf /var/lib/apt/lists/*

# Copy and install cognos-parser first (as a local package)
COPY ./cognos-parser /cognos-parser
RUN pip install --no-cache-dir -r /cognos-parser/requirements.txt

# Install API dependencies
COPY ./assessment-api/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application
COPY ./assessment-api .

# Run
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

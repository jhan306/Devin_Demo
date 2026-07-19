FROM python:3.11-slim

WORKDIR /app

# Install deps first for layer caching.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

# Fire-and-track orchestrator + auto-refreshing dashboard.
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]

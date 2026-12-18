# Same Python version as the local .venv
FROM python:3.12-slim

# Show print() output immediately instead of buffering it
ENV PYTHONUNBUFFERED=1

WORKDIR /code

# Tesseract recognises text in scanned CVs and photos, in German and English
RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-deu \
    && rm -rf /var/lib/apt/lists/*

# CPU-only torch: the default Linux build includes several GB of GPU libraries
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu

# Copied before the code, so editing code doesn't trigger a full reinstall
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

# Start the web API. 0.0.0.0 makes it reachable from outside the container
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

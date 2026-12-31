FROM python:3.13-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1
# Tekst lezen van een foto van een hoesje
RUN apt-get update && apt-get upgrade -y && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# Versie voor Instellingen > Over; ingevuld door GitHub bij het bouwen.
ARG APP_SHA=""
ARG APP_DATE=""
ARG APP_BUILT=""
ENV APP_SHA=$APP_SHA APP_DATE=$APP_DATE APP_BUILT=$APP_BUILT
RUN useradd -r -u 10001 gamedb
USER gamedb
EXPOSE 8000
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "--workers", "1", "--threads", "8", "--timeout", "120", "app:create_app()"]

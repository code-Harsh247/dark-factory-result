FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONHASHSEED=0 \
    DATA_DIR=/data \
    PORT=8080

WORKDIR /srv
COPY app ./app
RUN mkdir -p /data

EXPOSE 8080
CMD ["python", "-m", "app.main"]

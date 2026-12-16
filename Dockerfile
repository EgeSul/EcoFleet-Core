FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app:/app/EcoFleet.API

WORKDIR /app

# pg_dump / pg_restore (yedekleme ve geri yükleme provası) ve sağlık kontrolü için curl
RUN apt-get update && apt-get install -y --no-install-recommends curl postgresql-client \
    && rm -rf /var/lib/apt/lists/*

# Root olmayan uygulama kullanıcısı
RUN groupadd --system --gid 10001 ecofleet \
    && useradd --system --uid 10001 --gid ecofleet --home /app --shell /usr/sbin/nologin ecofleet

COPY requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY main.py ./main.py
COPY EcoFleet.API ./EcoFleet.API
COPY core ./core
COPY routers ./routers
COPY services ./services
COPY scripts ./scripts
COPY alembic.ini ./alembic.ini
COPY alembic ./alembic

# Yazılabilir dizinler yalnızca bunlardır; kök dosya sistemi salt okunur çalıştırılabilir
RUN mkdir -p /app/logs /app/backups /data \
    && chown -R ecofleet:ecofleet /app/logs /app/backups /data

USER ecofleet

EXPOSE 8000

# Sağlık: veritabanı erişimi dahil hazır mı (/ready)
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD curl -fsS http://127.0.0.1:8000/ready || exit 1

# Migration ayrı bir servis olarak çalışır (docker-compose.yml: migrate); uygulama yalnızca sunar.
# --forwarded-allow-ips: yalnızca compose ağındaki nginx'ten gelen X-Forwarded-For'a güvenilir;
# API'nin yayınlanmış bağlantı noktası yoktur, dolayısıyla dış istemci bu başlığı doğrudan gönderemez.
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]

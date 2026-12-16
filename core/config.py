import os
import secrets

# Ortam değişkenlerinin tek okunduğu yer. Üretimde yanlış yapılandırma uygulamayı başlatmaz.


ECOFLEET_ENV = os.getenv("ECOFLEET_ENV", "development").strip().lower()
PLATFORM_ADMIN_KEY = os.getenv("ECOFLEET_PLATFORM_KEY", "").strip()
_secret = os.getenv("ECOFLEET_SECRET_KEY", "").strip()

if ECOFLEET_ENV == "production":
    # Örnek (.env.example) değerleri ve kısa anahtarlar üretimde kabul edilmez
    if len(_secret) < 32 or _secret.startswith("change-"):
        raise RuntimeError("Production ortamında ECOFLEET_SECRET_KEY en az 32 karakter olmalı ve örnek değer olmamalıdır!")
    if PLATFORM_ADMIN_KEY and len(PLATFORM_ADMIN_KEY) < 32:
        raise RuntimeError("Production ortamında ECOFLEET_PLATFORM_KEY en az 32 karakter olmalıdır!")
elif not _secret:
    _secret = secrets.token_hex(32)
SECRET_KEY = _secret.encode("utf-8")

ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ECOFLEET_ACCESS_EXPIRE_MIN", "15"))
REFRESH_TOKEN_EXPIRE_DAYS = int(os.getenv("ECOFLEET_REFRESH_EXPIRE_DAYS", "7"))

BACKUP_DIR = os.getenv("ECOFLEET_BACKUP_DIR", os.path.abspath("./backups"))
BACKUP_INTERVAL_SECONDS = int(os.getenv("ECOFLEET_BACKUP_INTERVAL_SECONDS", str(6 * 60 * 60)))

# Arşivlenen kurumun kalıcı silinmeden önce beklemesi gereken gün sayısı
PURGE_RETENTION_DAYS = int(os.getenv("ECOFLEET_PURGE_RETENTION_DAYS", "30"))

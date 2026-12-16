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

BACKUP_DIR = os.getenv("ECOFLEET_BACKUP_DIR", os.path.abspath("./backups"))
BACKUP_INTERVAL_SECONDS = int(os.getenv("ECOFLEET_BACKUP_INTERVAL_SECONDS", str(6 * 60 * 60)))
# Yedek şifreleme anahtarı: 32 bayt, base64. Tanımsızsa yedek alınmaz (düz metin yedek yazılmaz).
BACKUP_KEY_B64 = os.getenv("ECOFLEET_BACKUP_KEY", "").strip()
# Dış kopya dizini (ağ paylaşımı veya ikinci disk). Boşsa dış kopya kapalıdır.
OFFSITE_DIR = os.getenv("ECOFLEET_OFFSITE_DIR", "").strip()
# Son başarılı yedek bu süreden eskiyse sağlık ucu uyarı verir
BACKUP_MAX_AGE_HOURS = int(os.getenv("ECOFLEET_BACKUP_MAX_AGE_HOURS", "26"))

# Oturum politikası
SESSION_IDLE_HOURS = int(os.getenv("ECOFLEET_SESSION_IDLE_HOURS", "12"))  # Bu süre kullanılmazsa oturum biter
SESSION_ABSOLUTE_DAYS = int(os.getenv("ECOFLEET_SESSION_ABSOLUTE_DAYS", "30"))  # Mutlak ömür; yenilemeyle uzamaz
MAX_ACTIVE_SESSIONS = int(os.getenv("ECOFLEET_MAX_ACTIVE_SESSIONS", "10"))  # Kullanıcı başına eşzamanlı oturum
SESSION_TOUCH_SECONDS = 300  # Son kullanım bu aralıktan sık veritabanına yazılmaz

# Arşivlenen kurumun kalıcı silinmeden önce beklemesi gereken gün sayısı
PURGE_RETENTION_DAYS = int(os.getenv("ECOFLEET_PURGE_RETENTION_DAYS", "30"))

# Parola politikası
PASSWORD_MIN_LENGTH = 10
PASSWORD_MAX_LENGTH = 128

# Giriş koruması
LOGIN_MAX_ATTEMPTS = int(os.getenv("ECOFLEET_LOGIN_MAX_ATTEMPTS", "20"))  # kimlik + IP başına pencere içinde
LOGIN_WINDOW_SECONDS = int(os.getenv("ECOFLEET_LOGIN_WINDOW_SECONDS", "600"))
ACCOUNT_LOCK_THRESHOLD = int(os.getenv("ECOFLEET_ACCOUNT_LOCK_THRESHOLD", "5"))  # hatalı parola eşiği
ACCOUNT_LOCK_MAX_MINUTES = int(os.getenv("ECOFLEET_ACCOUNT_LOCK_MAX_MINUTES", "30"))

# Parola sıfırlama
RESET_TOKEN_MINUTES = int(os.getenv("ECOFLEET_RESET_TOKEN_MINUTES", "30"))
RESET_REQUEST_LIMIT = int(os.getenv("ECOFLEET_RESET_REQUEST_LIMIT", "5"))  # kimlik + IP başına pencere içinde
PUBLIC_URL = os.getenv("ECOFLEET_PUBLIC_URL", "http://127.0.0.1:5174").rstrip("/")

# E-posta (SMTP). SMTP_HOST boşsa e-posta gönderilmez.
SMTP_HOST = os.getenv("SMTP_HOST", "").strip()
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "").strip()
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
SMTP_FROM = os.getenv("SMTP_FROM", "").strip()

# Metrik uç noktası: ECOFLEET_METRICS_TOKEN tanımlıysa X-Metrics-Token başlığı zorunlu
ECOFLEET_METRICS_TOKEN = os.getenv("ECOFLEET_METRICS_TOKEN", "").strip()

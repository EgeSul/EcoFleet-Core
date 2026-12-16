"""Çalışma zamanı ayarlarının doğrulanması. Hatalı üretim yapılandırmasında uygulama başlamaz."""
import base64
import binascii
from typing import Any, Dict, List, Mapping

ALLOWED_ENVIRONMENTS = ("development", "staging", "production")


def runtime_errors(env: Mapping[str, str]) -> List[str]:
    """Ortam değişkenlerini denetler ve sorunların listesini döndürür (boş liste: geçerli)."""
    environment = (env.get("ECOFLEET_ENV") or "development").strip().lower()
    if environment not in ALLOWED_ENVIRONMENTS:
        return [f"ECOFLEET_ENV geçersiz: {environment!r} (izinli: development, staging, production)"]
    if environment == "development":
        return []

    errors: List[str] = []
    secret = env.get("ECOFLEET_SECRET_KEY", "")
    if len(secret) < 32 or secret.startswith("change-"):
        errors.append("ECOFLEET_SECRET_KEY en az 32 karakter olmalı ve örnek değer olmamalı")
    if not env.get("DATABASE_URL", "").startswith("postgresql"):
        errors.append("DATABASE_URL PostgreSQL olmalı (SQLite staging/production'da kullanılamaz)")
    origins = [origin.strip() for origin in env.get("ECOFLEET_CORS_ORIGINS", "").split(",") if origin.strip()]
    if not origins or any(not origin.startswith("https://") for origin in origins):
        errors.append("ECOFLEET_CORS_ORIGINS yalnızca https:// kökenleri içermeli")
    if not env.get("ECOFLEET_PUBLIC_URL", "").startswith("https://"):
        errors.append("ECOFLEET_PUBLIC_URL https:// ile başlamalı")
    try:
        if len(base64.b64decode(env.get("ECOFLEET_BACKUP_KEY", ""), validate=True)) != 32:
            errors.append("ECOFLEET_BACKUP_KEY 32 bayt olmalı")
    except (binascii.Error, ValueError):
        errors.append("ECOFLEET_BACKUP_KEY geçerli base64 değil")
    platform_key = env.get("ECOFLEET_PLATFORM_KEY", "")
    if platform_key and len(platform_key) < 32:
        errors.append("ECOFLEET_PLATFORM_KEY tanımlıysa en az 32 karakter olmalı")
    return errors


def openapi_kwargs(environment: str) -> Dict[str, Any]:
    """API belgesi yalnızca geliştirmede açıktır; staging ve üretimde kapalıdır."""
    if (environment or "development").strip().lower() == "development":
        return {}
    return {"docs_url": None, "redoc_url": None, "openapi_url": None}

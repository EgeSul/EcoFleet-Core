"""Yerel geliştirme ortamını hazırlar: .devdata/dev.env (sırlar dahil; git'e girmez).

Mevcut dosya varsa değerleri korunur, yalnızca eksik anahtarlar üretilir. Sır değerleri konsola yazılmaz.
Kullanım: python scripts/dev_env.py
"""
import base64
import os
import secrets
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DEV_DIR = os.path.join(ROOT, ".devdata")
ENV_PATH = os.path.join(DEV_DIR, "dev.env")
DEV_PG_PORT = "5435"  # docker-compose.dev.yml ile aynı


def load_env(path: str = ENV_PATH) -> dict:
    values = {}
    if not os.path.exists(path):
        return values
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip()
    return values


def ensure(path: str = ENV_PATH) -> dict:
    existing = load_env(path)
    password = existing.get("DEV_POSTGRES_PASSWORD") or secrets.token_urlsafe(24)
    generated = {
        "ECOFLEET_ENV": "development",
        "DEV_POSTGRES_PASSWORD": password,
        "DATABASE_URL": f"postgresql://ecofleet:{password}@127.0.0.1:{DEV_PG_PORT}/ecofleet",
        "TEST_DATABASE_URL": f"postgresql://ecofleet:{password}@127.0.0.1:{DEV_PG_PORT}/ecofleet_test",
        "ECOFLEET_SECRET_KEY": secrets.token_urlsafe(48),
        "ECOFLEET_BACKUP_KEY": base64.b64encode(secrets.token_bytes(32)).decode("ascii"),
        "ECOFLEET_BACKUP_DIR": os.path.join(DEV_DIR, "backups"),
        "ECOFLEET_PUBLIC_URL": "http://127.0.0.1:5173",
        "ECOFLEET_CORS_ORIGINS": "http://127.0.0.1:5173,http://localhost:5173",
        "E2E_USERNAME": "yerel_yonetici",
        "E2E_PASSWORD": secrets.token_urlsafe(16),
        "ECOFLEET_PLATFORM_KEY": secrets.token_urlsafe(32),  # yerel kurum açma (deneme projesi için)
        "DENEME_USERNAME": "deneme_admin",
        "DENEME_PASSWORD": "Deneme-" + secrets.token_urlsafe(10) + "2026",  # harf + rakam (parola politikası)
    }
    values = {key: existing.get(key) or value for key, value in generated.items()}
    values.update({key: val for key, val in existing.items() if key not in values})
    os.makedirs(DEV_DIR, exist_ok=True)
    header = "# Yerel geliştirme ortamı. Bu dosya git'e EKLENMEZ (.devdata/ .gitignore'da).\n"
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(header + "".join(f"{key}={value}\n" for key, value in values.items()))
    return values


if __name__ == "__main__":
    ensure()
    print(f"Geliştirme ortamı hazır: {ENV_PATH}")
    print("Parolalar bu dosyada tutulur; konsola yazılmaz.")
    sys.exit(0)

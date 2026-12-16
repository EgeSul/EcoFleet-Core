import asyncio
import os
import sys
from datetime import datetime
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from loguru import logger
from sqlalchemy.exc import IntegrityError

# EcoFleet.API yolu, models/database'i kullanan modüllerden ÖNCE eklenmelidir
sys.path.append(os.path.abspath("./EcoFleet.API"))
from database import DATABASE_URL
import models
from core import config as app_config
from core.backup import backup_status, write_backup
from core.config import BACKUP_DIR, BACKUP_INTERVAL_SECONDS, OFFSITE_DIR
from core.security import hash_password, verify_password  # noqa: F401 (geriye dönük uyumluluk)
from routers import admin, auth, modules, notifications, platform, tenants, users, vehicles

# Şema artık migration ile yönetilir: python scripts/migrate.py

for folder in ["logs", "backups"]:
    os.makedirs(folder, exist_ok=True)

logger.add("logs/muski_erp_{time:YYYY-MM-DD}.log", rotation="00:00", retention="30 days", enqueue=True)

# --- BAŞLANGIÇ VERİLERİ ---
def seed_initial_data():
    return None


# --- YEDEKLEME İŞLEMLERİ ---
def _run_backup() -> str:
    manifest = write_backup(DATABASE_URL, BACKUP_DIR, OFFSITE_DIR)
    return f"{manifest['file']} (dış kopya: {manifest['offsite']['status']})"


async def backup_scheduler():
    while True:
        await asyncio.sleep(BACKUP_INTERVAL_SECONDS)
        try:
            logger.info(f"Otomatik yedek: {await asyncio.to_thread(_run_backup)}")
        except Exception as exc:
            logger.exception(f"Otomatik yedekleme hatası: {exc}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        logger.info(f"Başlangıç yedeği: {_run_backup()}")
    except Exception as exc:
        logger.exception(f"Başlangıç yedeği alınamadı: {exc}")
    task = asyncio.create_task(backup_scheduler())
    yield
    task.cancel()


# --- UYGULAMA VE YETKİ KONTROLÜ ---
app = FastAPI(title="MUSKİ Kurumsal Filo, Arıza & Finans ERP API", version="7.0.0", lifespan=lifespan)

allowed_origins = [
    origin.strip()
    for origin in os.getenv("ECOFLEET_CORS_ORIGINS", "http://127.0.0.1:5173,http://localhost:5173").split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.exception_handler(IntegrityError)
async def integrity_error_handler(request: Request, exc: IntegrityError):
    # Veritabanı kısıt ihlali (ör. aynı telefon): iç ayrıntı istemciye verilmez, yalnızca çakışma bildirilir
    logger.warning(f"Veritabanı kısıt ihlali: {request.url.path}")
    return JSONResponse(
        status_code=409,
        content={"detail": "Kayıt, mevcut bir kayıtla çakışıyor. Bilgileri kontrol edip tekrar deneyin."},
    )


# --- ROUTER KAYITLARI (her alan kendi modülünde) ---
for _router_module in (auth, users, vehicles, modules, notifications, admin, tenants, platform):
    app.include_router(_router_module.router)


@app.get("/health")
def health():
    """Hizmet sağlığı ve yedek durumu. Dosya yolu veya sır içermez."""
    backup = backup_status(BACKUP_DIR, OFFSITE_DIR, datetime.utcnow())
    return {"status": backup["status"], "backup": backup}

import asyncio
import os
import sys
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger

# EcoFleet.API yolu, models/database'i kullanan modüllerden ÖNCE eklenmelidir
sys.path.append(os.path.abspath("./EcoFleet.API"))
from database import engine, backup_database
import models
from core.config import BACKUP_DIR, BACKUP_INTERVAL_SECONDS
from core.security import hash_password, verify_password  # noqa: F401 (geriye dönük uyumluluk)
from routers import admin, auth, modules, notifications, tenants, users, vehicles

models.Base.metadata.create_all(bind=engine)

for folder in ["logs", "backups"]:
    os.makedirs(folder, exist_ok=True)

logger.add("logs/muski_erp_{time:YYYY-MM-DD}.log", rotation="00:00", retention="30 days", enqueue=True)

# --- BAŞLANGIÇ VERİLERİ ---
def seed_initial_data():
    return None


# --- YEDEKLEME İŞLEMLERİ ---
async def backup_scheduler():
    while True:
        await asyncio.sleep(BACKUP_INTERVAL_SECONDS)
        try:
            target = backup_database(BACKUP_DIR)
            logger.info(f"Otomatik veritabani yedegi: {target}")
        except Exception as exc:
            logger.exception(f"Otomatik veritabani yedekleme hatasi: {exc}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        target = backup_database(BACKUP_DIR)
        logger.info(f"Baslangic veritabani yedegi: {target}")
    except Exception as exc:
        logger.exception(f"Baslangic yedegi alinamadi: {exc}")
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


# --- ROUTER KAYITLARI (her alan kendi modülünde) ---
for _router_module in (auth, users, vehicles, modules, notifications, admin, tenants):
    app.include_router(_router_module.router)

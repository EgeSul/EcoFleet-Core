import asyncio
import hmac
import os
import re
import sys
import time
import uuid
from datetime import datetime
from typing import Optional
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from loguru import logger
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

# EcoFleet.API yolu, models/database'i kullanan modüllerden ÖNCE eklenmelidir
sys.path.append(os.path.abspath("./EcoFleet.API"))
from database import DATABASE_URL, engine
from core.metrics import http_metrics
from core.settings import openapi_kwargs, runtime_errors
import models
from core import config as app_config
from core.backup import backup_status, write_backup
from core.config import BACKUP_DIR, BACKUP_INTERVAL_SECONDS, OFFSITE_DIR
from core.security import hash_password, verify_password  # noqa: F401 (geriye dönük uyumluluk)
from routers import admin, auth, modules, notifications, platform, tenants, users, vehicles

# Üretim (ve staging) yapılandırması hatalıysa uygulama başlamaz
_startup_errors = runtime_errors(os.environ)
if _startup_errors:
    raise RuntimeError("Yapılandırma hataları: " + "; ".join(_startup_errors))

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
app = FastAPI(
    title="MUSKİ Kurumsal Filo, Arıza & Finans ERP API",
    version="7.0.0",
    lifespan=lifespan,
    **openapi_kwargs(app_config.ECOFLEET_ENV),
)

if app_config.ECOFLEET_ENV != "development" or os.getenv("ECOFLEET_LOG_JSON") == "1":
    # Yapılandırılmış (JSON) günlük: konteyner günlük toplayıcıları için stdout'a
    logger.add(sys.stdout, serialize=True, level="INFO")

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


# --- ÜRETİM ALTYAPISI: istek kimliği, güvenlik başlıkları, metrikler, hazırlık ve metrik uçları ---
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}
REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9-]{8,64}$")


@app.middleware("http")
async def request_context(request: Request, call_next):
    incoming = request.headers.get("x-request-id", "")
    request_id = incoming if REQUEST_ID_PATTERN.match(incoming) else uuid.uuid4().hex
    started = time.perf_counter()
    with logger.contextualize(request_id=request_id):
        response = await call_next(request)
        duration = time.perf_counter() - started
        http_metrics.observe(request.method, response.status_code, duration)
        # Yalnızca yöntem, yol, durum ve süre: sorgu dizgisi, gövde ve yetki başlıkları günlüğe yazılmaz
        logger.info(f"{request.method} {request.url.path} {response.status_code} {duration * 1000:.1f}ms")
    response.headers["X-Request-ID"] = request_id
    for header, value in SECURITY_HEADERS.items():
        response.headers.setdefault(header, value)
    if app_config.ECOFLEET_ENV == "production":
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response


@app.get("/ready")
def ready():
    """Hazırlık: veritabanına erişilebiliyorsa 200. Konteyner sağlık kontrolü bunu kullanır."""
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception:
        logger.exception("Hazır değil: veritabanına erişilemiyor")
        raise HTTPException(status_code=503, detail="Veritabanı erişilemiyor")
    return {"status": "ready"}


@app.get("/metrics", response_class=PlainTextResponse)
def metrics(x_metrics_token: Optional[str] = Header(None, alias="X-Metrics-Token")):
    """Prometheus metrikleri. Dış ağa kapalıdır (nginx); ECOFLEET_METRICS_TOKEN tanımlıysa belirteç de ister."""
    token = app_config.ECOFLEET_METRICS_TOKEN
    if token and not (x_metrics_token and hmac.compare_digest(x_metrics_token.encode("utf-8"), token.encode("utf-8"))):
        raise HTTPException(status_code=403, detail="Metrik erişimi için belirteç gerekli")
    return http_metrics.render()

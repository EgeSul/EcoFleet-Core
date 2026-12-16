import os
import sys
import json
import hashlib
import secrets
import hmac
import base64
import asyncio
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional, Literal
from contextlib import asynccontextmanager

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, InvalidHashError
from fastapi import FastAPI, HTTPException, Depends, Header, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from loguru import logger
from sqlalchemy.orm import Session
from sqlalchemy import or_

# EcoFleet.API yolu, models'i kullanan servislerden ÖNCE eklenmelidir
sys.path.append(os.path.abspath("./EcoFleet.API"))
from database import engine, get_db, backup_database
import models
from services.vehicle_service import VehicleService
from services.module_service import ModuleService
from services.backup_service import TenantBackupService
from services.tenant_service import TenantService

models.Base.metadata.create_all(bind=engine)

for folder in ["logs", "backups"]:
    os.makedirs(folder, exist_ok=True)

logger.add("logs/muski_erp_{time:YYYY-MM-DD}.log", rotation="00:00", retention="30 days", enqueue=True)

VEHICLE_KEYS = [
    "plate", "code", "ownership", "unit", "subunit", "responsible", "assignment",
    "status", "purpose", "vehicle_category", "type", "brand", "model", "year", "fuel", "km", "chassis",
    "engine", "color", "engineSize", "power", "transmission", "tire", "garage", "gps",
    "registration", "vizeDate", "exhaustVize", "inspection", "insurance", "casco",
    "mtv1", "mtv2", "mtvAmount", "license", "purchaseDate", "purchasePrice", "invoice",
    "purchaseNo", "warranty", "service", "rentalCompany", "contract", "rentalStart",
    "rentalEnd", "monthlyRent", "totalRent", "rentalKmLimit", "excessKm", "replacement",
    "photo", "doc", "note"
]

# Personelin kendi zimmetli aracında değiştirebileceği güvenli saha alanları
PERSONNEL_ALLOWED_VEHICLE_KEYS = {"km", "status", "garage", "tire", "note", "photo"}

# Sistemde tanımlı tek roller (rol değerleri bu kümeyle sınırlıdır)
ALLOWED_ROLES = ("personel", "yetkili", "admin")

ph = PasswordHasher()


def hash_password(password: str) -> str:
    return ph.hash(password)


def verify_password(plain_password: str, stored_hash: str) -> bool:
    try:
        return ph.verify(stored_hash, plain_password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def validate_password_policy(password: str) -> None:
    if len(password) < 8:
        raise HTTPException(status_code=400, detail="Şifre en az 8 karakter olmalıdır!")
    if not any(ch.isalpha() for ch in password) or not any(ch.isdigit() for ch in password):
        raise HTTPException(status_code=400, detail="Şifre en az bir harf ve bir rakam içermelidir!")


def normalize_plate(plate: str) -> str:
    return "".join(ch for ch in str(plate or "").upper() if ch.isalnum())


def normalize_name(name: str) -> str:
    return " ".join(str(name or "").strip().lower().split())


def format_display_plate(plate: str) -> str:
    return " ".join(str(plate or "").strip().upper().split())


def compute_dict_hash(data: Dict[str, Any], ignore_keys: Optional[List[str]] = None) -> str:
    ignore = set(ignore_keys or [])
    clean_items = {
        str(k).strip().lower(): str(v or "").strip().lower()
        for k, v in sorted(data.items())
        if k not in ignore
    }
    raw = json.dumps(clean_items, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def save_audit(db: Session, tenant_id: int, user: str, action: str, details: str):
    log = models.AuditLog(
        tenant_id=tenant_id,
        timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        user=user,
        action=action,
        details=details,
    )
    db.add(log)
    db.commit()


def push_notification(
    db: Session,
    tenant_id: int,
    actor_user: str,
    actor_role: str,
    category: str,
    title: str,
    details: str,
    plate: str = "",
):
    notif = models.NotificationLog(
        tenant_id=tenant_id,
        timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        actor_user=actor_user,
        actor_role=actor_role,
        category=category,
        plate=plate,
        title=title,
        details=details,
        is_read=False,
    )
    db.add(notif)
    db.commit()


def record_daily_km_movement(
    db: Session,
    tenant_id: int,
    plate: str,
    km_val: float,
    editor_name: str,
    baseline_km: Optional[float] = None,
):
    """Gün içerisinde yapılan ilk KM ve son KM düzenlemesini takip eder ve günlük farkı hesaplar."""
    if km_val <= 0:
        return
    p_disp = format_display_plate(plate)
    today_str = datetime.now().strftime("%Y-%m-%d")
    now_time = datetime.now().strftime("%H:%M:%S")

    log = db.query(models.DailyKmLog).filter(
        models.DailyKmLog.tenant_id == tenant_id,
        models.DailyKmLog.plate == p_disp,
        models.DailyKmLog.date_str == today_str,
    ).first()

    if not log:
        start_km = baseline_km if (baseline_km is not None and baseline_km > 0 and baseline_km <= km_val) else km_val
        diff = max(0.0, km_val - start_km)
        log = models.DailyKmLog(
            tenant_id=tenant_id,
            plate=p_disp,
            date_str=today_str,
            first_km=start_km,
            last_km=km_val,
            daily_km_diff=diff,
            first_edit_time=now_time,
            last_edit_time=now_time,
            first_editor=editor_name,
            last_editor=editor_name,
            edit_count=1,
        )
        db.add(log)
    else:
        if km_val < log.first_km:
            log.first_km = km_val
            log.first_edit_time = now_time
            log.first_editor = editor_name
        log.last_km = km_val
        log.last_edit_time = now_time
        log.last_editor = editor_name
        log.daily_km_diff = max(0.0, log.last_km - log.first_km)
        log.edit_count = (log.edit_count or 1) + 1
    db.commit()


# --- BAŞLANGIÇ VERİLERİ ---
def seed_initial_data():
    return None


# --- YEDEKLEME İŞLEMLERİ ---
BACKUP_DIR = os.getenv("ECOFLEET_BACKUP_DIR", os.path.abspath("./backups"))
BACKUP_INTERVAL_SECONDS = int(os.getenv("ECOFLEET_BACKUP_INTERVAL_SECONDS", str(6 * 60 * 60)))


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


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_access_token(user_id: int, tenant_id: int, session_id: int) -> str:
    payload = {
        "uid": user_id,
        "tid": tenant_id,
        "sid": session_id,
        "exp": int((datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)).timestamp()),
    }
    payload_b64 = base64.urlsafe_b64encode(json.dumps(payload).encode("utf-8")).decode("utf-8")
    sig = hmac.new(SECRET_KEY, payload_b64.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload_b64}.{sig}"


def verify_access_token(token: str) -> Optional[Dict[str, int]]:
    try:
        payload_b64, sig = token.split(".", 1)
        expected = hmac.new(SECRET_KEY, payload_b64.encode("utf-8"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        payload = json.loads(base64.urlsafe_b64decode(payload_b64.encode("utf-8")).decode("utf-8"))
        if payload.get("exp", 0) < int(datetime.utcnow().timestamp()):
            return None
        return payload
    except Exception:
        return None


def create_user_session(db: Session, user: models.User, request: Request):
    raw_refresh = secrets.token_urlsafe(48)
    now = datetime.utcnow()
    session = models.UserSession(
        tenant_id=user.tenant_id,
        user_id=user.id,
        refresh_token_hash=hash_token(raw_refresh),
        ip_address=request.client.host if request.client else "",
        user_agent=(request.headers.get("user-agent") or "")[:250],
        created_at=now,
        expires_at=now + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS),
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return session, raw_refresh


def get_current_user(authorization: Optional[str] = Header(None), db: Session = Depends(get_db)) -> Dict[str, Any]:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Oturum açmanız gerekiyor!")
    token = authorization.split(" ", 1)[1].strip()
    payload = verify_access_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail="Oturum süresi doldu veya geçersiz, lütfen tekrar giriş yapın!")

    session = db.query(models.UserSession).filter(
        models.UserSession.id == payload["sid"],
        models.UserSession.user_id == payload["uid"],
        models.UserSession.tenant_id == payload["tid"],
        models.UserSession.revoked_at.is_(None),
        models.UserSession.expires_at > datetime.utcnow(),
    ).first()
    if not session:
        raise HTTPException(status_code=401, detail="Oturum sonlandırılmış!")

    user = db.query(models.User).filter(
        models.User.id == payload["uid"],
        models.User.tenant_id == payload["tid"],
    ).first()
    if not user or not user.is_active or user.approval_status != "Approved":
        raise HTTPException(status_code=403, detail="Hesabınız aktif değil!")

    tenant = db.query(models.Tenant).filter(
        models.Tenant.id == user.tenant_id,
        models.Tenant.is_active == True,
    ).first()
    if not tenant:
        raise HTTPException(status_code=403, detail="Kurum hesabınız aktif değil veya dondurulmuştur!")

    return {
        "id": user.id,
        "username": user.username,
        "email": user.email or "",
        "phone": user.phone,
        "full_name": user.full_name,
        "role": user.role,
        "unit": user.unit,
        "title": user.title,
        "tenant_id": user.tenant_id,
        "session_id": session.id,
    }


# --- DTO ŞEMALARI ---
class TenantRestoreRequest(BaseModel):
    checksum: str
    data: Dict[str, Any]
    confirm: bool = False

class RefreshRequest(BaseModel):
    refresh_token: str


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str


class UserApprovalAction(BaseModel):
    confirm_full_name: str  # Güvenlik için kullanıcının tam adını yazma zorunluluğu
    target_role: Literal["personel", "yetkili", "admin"]
    approve: bool = True


class BulkVehiclesRequest(BaseModel):
    rows: List[Dict[str, Any]]


class ModuleRecordRequest(BaseModel):
    module_key: str
    record: Dict[str, Any]


class BulkModuleRequest(BaseModel):
    module_key: str
    rows: List[Dict[str, Any]]

class LoginRequest(BaseModel):
    identifier: str  # Kullanıcı adı, E-posta veya Telefon numarası
    password: str
    otp: Optional[str] = None
    tenant_slug: Optional[str] = None


class RegisterRequest(BaseModel):
    tenant_slug: Optional[str] = None
    username: str
    email: str
    phone: str
    password: str
    full_name: str
    unit: str
    title: Optional[str] = "Saha Personeli"
    photo: Optional[str] = ""


class TenantOnboardRequest(BaseModel):
    company_name: str
    slug: str
    admin_username: str
    admin_email: str = ""
    admin_phone: str = ""
    admin_password: str
    admin_full_name: str


# --- 1. GİRİŞ (KULLANICI ADI / E-POSTA / TELEFON), OTURUM & KAYIT BAŞVURU SİSTEMİ ---
@app.post("/api/auth/login")
def login(data: LoginRequest, request: Request, db: Session = Depends(get_db)):
    ident = data.identifier.strip()
    ident_low = ident.lower()

    raw_slug = TenantService.get_requested_slug(request, data.tenant_slug)
    tenant = None
    if raw_slug:
        tenant = TenantService.get_by_slug(db, raw_slug)
        if not tenant:
            raise HTTPException(status_code=404, detail=f"'{raw_slug}' kurumu bulunamadı!")
        if not tenant.is_active:
            raise HTTPException(status_code=403, detail="Bu kurum hesabı askıya alınmış veya dondurulmuştur!")

    user_query = db.query(models.User).filter(
        or_(
            models.User.username == ident_low,
            models.User.email == ident_low,
            models.User.phone == ident,
        )
    )
    if tenant:
        user = user_query.filter(models.User.tenant_id == tenant.id).first()
    else:
        matches = user_query.limit(2).all()
        if len(matches) > 1:
            raise HTTPException(
                status_code=400,
                detail="Bu kullanıcı bilgisi birden fazla kurumda kayıtlı. Lütfen kurum kodunu (tenant_slug) belirtin!",
            )
        user = matches[0] if matches else None

    if not user:
        raise HTTPException(status_code=401, detail="Kullanıcı adı, e-posta veya telefon numarası bulunamadı!")

    if not verify_password(data.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Hatalı şifre girdiniz!")

    if ph.check_needs_rehash(user.password_hash):
        user.password_hash = hash_password(data.password)
        db.commit()

    # Reddedilen hesap pasif de olduğu için önce 'Rejected' kontrol edilir; yoksa yanlış mesaj gösterilir
    if user.approval_status == "Rejected":
        raise HTTPException(status_code=403, detail="Kayıt başvurunuz yetkili tarafından reddedilmiştir.")

    if user.approval_status == "Pending" or not user.is_active:
        raise HTTPException(
            status_code=403,
            detail="Hesabınız henüz Admin veya Yetkili tarafından onaylanmamıştır! Onaylandıktan sonra giriş yapabilirsiniz.",
        )

    if not tenant:
        tenant = db.query(models.Tenant).filter(models.Tenant.id == user.tenant_id).first()
        if not tenant or not tenant.is_active:
            raise HTTPException(status_code=403, detail="Kurum hesabınız aktif değil veya dondurulmuştur!")

    session, refresh_token = create_user_session(db, user, request)
    access_token = create_access_token(user.id, user.tenant_id, session.id)
    user_info = {
        "id": user.id,
        "tenant_id": user.tenant_id,
        "username": user.username,
        "email": user.email or "",
        "phone": user.phone,
        "full_name": user.full_name,
        "role": user.role,
        "unit": user.unit,
        "title": user.title,
        "photo": user.photo,
    }
    save_audit(
        db,
        user.tenant_id,
        f"{user.full_name} ({user.role})",
        "GİRİŞ_YAPILDI",
        f"'{user.username}' hesabı ile oturum açıldı (IP: {session.ip_address}).",
    )
    return {
        "token": access_token,
        "access_token": access_token,
        "refresh_token": refresh_token,
        "user": user_info,
    }

@app.post("/api/auth/refresh")
def refresh_session(data: RefreshRequest, db: Session = Depends(get_db)):
    token_hash = hash_token(data.refresh_token.strip())
    session = db.query(models.UserSession).filter(
        models.UserSession.refresh_token_hash == token_hash,
        models.UserSession.revoked_at.is_(None),
        models.UserSession.expires_at > datetime.utcnow(),
    ).first()
    if not session:
        raise HTTPException(status_code=401, detail="Yenileme anahtarı geçersiz veya süresi dolmuş!")

    user = db.query(models.User).filter(
        models.User.id == session.user_id,
        models.User.tenant_id == session.tenant_id,
        models.User.is_active == True,
    ).first()
    if not user:
        raise HTTPException(status_code=403, detail="Hesabınız aktif değil!")

    # Token Rotation: Eski refresh token tek kullanımlıktır, yenisiyle değiştirilir
    new_refresh = secrets.token_urlsafe(48)
    session.refresh_token_hash = hash_token(new_refresh)
    session.expires_at = datetime.utcnow() + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
    db.commit()

    new_access = create_access_token(user.id, user.tenant_id, session.id)
    return {
        "token": new_access,
        "access_token": new_access,
        "refresh_token": new_refresh,
    }


@app.post("/api/auth/logout")
def logout(current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    session = db.query(models.UserSession).filter(
        models.UserSession.id == current_user["session_id"],
        models.UserSession.tenant_id == current_user["tenant_id"],
    ).first()
    if session and session.revoked_at is None:
        session.revoked_at = datetime.utcnow()
        db.commit()
    save_audit(db, current_user["tenant_id"], current_user["full_name"], "ÇIKIŞ_YAPILDI", "Oturum kapatıldı.")
    return {"message": "Oturumunuz güvenli şekilde kapatıldı."}


@app.post("/api/auth/logout-all")
def logout_all_devices(current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    now = datetime.utcnow()
    db.query(models.UserSession).filter(
        models.UserSession.user_id == current_user["id"],
        models.UserSession.tenant_id == current_user["tenant_id"],
        models.UserSession.revoked_at.is_(None),
    ).update({"revoked_at": now})
    db.commit()
    save_audit(db, current_user["tenant_id"], current_user["full_name"], "TÜM_OTURUMLAR_KAPATILDI", "Tüm cihazlardan çıkış yapıldı.")
    return {"message": "Tüm cihazlardaki oturumlar sonlandırıldı."}


@app.post("/api/auth/change-password")
def change_password(
    data: ChangePasswordRequest,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user = db.query(models.User).filter(
        models.User.id == current_user["id"],
        models.User.tenant_id == current_user["tenant_id"],
    ).first()
    if not user or not verify_password(data.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="Mevcut şifreniz hatalı!")

    validate_password_policy(data.new_password)
    user.password_hash = hash_password(data.new_password)

    # Şifre değişince diğer tüm cihazların oturumunu kapat (aktif cihaz hariç)
    db.query(models.UserSession).filter(
        models.UserSession.user_id == user.id,
        models.UserSession.tenant_id == user.tenant_id,
        models.UserSession.id != current_user["session_id"],
        models.UserSession.revoked_at.is_(None),
    ).update({"revoked_at": datetime.utcnow()})
    db.commit()

    save_audit(db, user.tenant_id, user.full_name, "ŞİFRE_DEĞİŞTİRİLDİ", "Kullanıcı şifresini güncelledi ve diğer oturumları kapattı.")
    return {"message": "Şifreniz güncellendi ve diğer cihazlardaki oturumlar kapatıldı."}


@app.post("/api/auth/register")
def register_account(data: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    uname = data.username.strip().lower()
    email = data.email.strip().lower() or None
    phone = data.phone.strip()
    
    # Kurum kodu zorunlu: varsayılan kurum (tenant_id=1) yoktur, başvuru yanlış kuruma düşemez
    raw_slug = TenantService.get_requested_slug(request, data.tenant_slug)
    if not raw_slug:
        raise HTTPException(status_code=400, detail="Kayıt için kurum kodu zorunludur!")
    tenant = TenantService.get_by_slug(db, raw_slug)
    if not tenant:
        raise HTTPException(status_code=404, detail="Başvuru yapılan kurum bulunamadı!")
    if not tenant.is_active:
        raise HTTPException(status_code=403, detail="Bu kurum şu anda yeni kayıt kabul etmiyor!")
    tenant_id = tenant.id

    if not uname or not data.full_name.strip():
        raise HTTPException(status_code=400, detail="Ad soyad ve kullanıcı adı zorunludur!")
    validate_password_policy(data.password)

    if db.query(models.User).filter(
        models.User.tenant_id == tenant_id,
        models.User.username == uname,
    ).first():
        raise HTTPException(status_code=400, detail=f"'{uname}' kullanıcı adı bu kurumda zaten kayıtlı!")
    if email and db.query(models.User).filter(
        models.User.tenant_id == tenant_id,
        models.User.email == email,
    ).first():
        raise HTTPException(status_code=400, detail=f"'{email}' e-posta adresi bu kurumda zaten kayıtlı!")

    new_user = models.User(
        tenant_id=tenant_id,
        username=uname,
        email=email,
        phone=phone,
        password_hash=hash_password(data.password),
        full_name=data.full_name.strip(),
        role="personel",
        unit=data.unit.strip() or "Merkez",
        title=data.title or "Saha Personeli",
        photo=data.photo or "",
        is_active=False,
        approval_status="Pending",
        approved_by="",
        created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    )
    db.add(new_user)
    db.commit()

    push_notification(
        db,
        tenant_id,
        data.full_name.strip(),
        "aday_kullanici",
        "KULLANICI_ONAY",
        f"Yeni Kayıt Başvurusu: {data.full_name.strip()}",
        f"{data.unit} biriminden {data.full_name} ({email or '-'} / {phone}) hesap onayı bekliyor.",
    )
    save_audit(
        db,
        tenant_id,
        data.full_name.strip(),
        "KAYIT_BAŞVURUSU",
        f"'{uname}' hesabı onay beklemek üzere kaydedildi.",
    )
    return {"message": "Kayıt başvurunuz alındı! Admin veya Yetkili onayından sonra giriş yapabilirsiniz."}


# --- 2. KULLANICI YÖNETİMİ (GİZLİLİK KORUMALI & İSİM DOĞRULAMALI ONAY/YETKİ) ---
@app.get("/api/users")
def list_users(current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    if current_user["role"] not in ("admin", "yetkili"):
        raise HTTPException(status_code=403, detail="Kullanıcı iletişim ve fotoğraf bilgilerini yalnızca Yetkili ve Admin görebilir!")

    users = (
        db.query(models.User)
        .filter(models.User.tenant_id == current_user["tenant_id"])
        .order_by(models.User.id.desc())
        .all()
    )
    return [
        {
            "id": u.id,
            "username": u.username,
            "email": u.email or "",
            "phone": u.phone,
            "full_name": u.full_name,
            "role": u.role,
            "unit": u.unit,
            "title": u.title,
            "photo": u.photo,
            "is_active": u.is_active,
            "approval_status": u.approval_status,
            "approved_by": u.approved_by,
            "created_at": u.created_at,
        }
        for u in users
    ]


@app.post("/api/users/{user_id}/approve-or-role")
def approve_or_change_role(
    user_id: int,
    data: UserApprovalAction,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user["role"] not in ("admin", "yetkili"):
        raise HTTPException(status_code=403, detail="Yetki verme ve onaylama işlemi sadece Admin ve Yetkililere açıktır!")

    tenant_id = current_user["tenant_id"]
    target = db.query(models.User).filter(
        models.User.id == user_id,
        models.User.tenant_id == tenant_id,
    ).first()
    if not target:
        raise HTTPException(status_code=404, detail="Kullanıcı bulunamadı!")

    if normalize_name(data.confirm_full_name) != normalize_name(target.full_name):
        raise HTTPException(
            status_code=400,
            detail=f"Güvenlik doğrulaması başarısız! İşlemi onaylamak için '{target.full_name}' adını eksiksiz yazmalısınız.",
        )

    if data.target_role == "admin" and current_user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Admin (Geliştirici) yetkisini yalnızca bir Admin verebilir!")

    # Yetkili, mevcut bir admin hesabını pasifleştiremez, reddedemez veya rolünü düşüremez
    if target.role == "admin" and current_user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Admin hesaplarını yalnızca bir Admin yönetebilir!")

    # Kurumda en az bir aktif admin kalmalı (son admin kilitlenmesini önler)
    removes_active_admin = (
        target.role == "admin"
        and target.is_active
        and target.approval_status == "Approved"
        and (not data.approve or data.target_role != "admin")
    )
    if removes_active_admin:
        other_active_admins = db.query(models.User).filter(
            models.User.tenant_id == tenant_id,
            models.User.id != target.id,
            models.User.role == "admin",
            models.User.is_active == True,
            models.User.approval_status == "Approved",
        ).count()
        if other_active_admins == 0:
            raise HTTPException(
                status_code=400,
                detail="Kurumda en az bir aktif Admin kalmalıdır; bu hesap pasifleştirilemez veya yetkisi düşürülemez!",
            )

    if not data.approve:
        target.is_active = False
        target.approval_status = "Rejected"
        db.commit()
        save_audit(db, tenant_id, current_user["full_name"], "KULLANICI_REDDEDİLDİ", f"{target.full_name} başvurusu reddedildi.")
        return {"message": f"{target.full_name} başvurusu reddedildi."}

    target.role = data.target_role
    target.is_active = True
    target.approval_status = "Approved"
    target.approved_by = current_user["full_name"]
    db.commit()

    save_audit(
        db,
        tenant_id,
        current_user["full_name"],
        "KULLANICI_ONAY_YETKİ",
        f"{target.full_name} isim doğrulamasıyla onaylandı. Yeni Yetki: {data.target_role.upper()}",
    )
    return {"message": f"{target.full_name} onaylandı ve yetkisi '{data.target_role.upper()}' olarak tanımlandı."}


@app.post("/api/users/create-direct")
def create_user_direct(
    payload: Dict[str, Any],
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user["role"] not in ("admin", "yetkili"):
        raise HTTPException(status_code=403, detail="Yetkiniz yok!")

    tenant_id = current_user["tenant_id"]
    full_name = str(payload.get("full_name", "")).strip()
    confirm_name = str(payload.get("confirm_full_name", "")).strip()
    if not full_name or normalize_name(full_name) != normalize_name(confirm_name):
        raise HTTPException(status_code=400, detail="Güvenlik için personelin Ad Soyad bilgisini doğrulama kutusuna birebir aynı yazmalısınız!")

    uname = str(payload.get("username", "")).strip().lower()
    existing_user = db.query(models.User).filter(
        models.User.tenant_id == tenant_id,
        models.User.username == uname,
    ).first()
    if not uname or existing_user:
        raise HTTPException(status_code=400, detail="Kullanıcı adı boş veya bu kurumda zaten kayıtlı!")

    email = str(payload.get("email", "")).strip().lower() or None
    if email and db.query(models.User).filter(
        models.User.tenant_id == tenant_id,
        models.User.email == email,
    ).first():
        raise HTTPException(status_code=400, detail="Bu e-posta adresi bu kurumda zaten kayıtlı!")

    role = str(payload.get("role", "personel"))
    if role not in ALLOWED_ROLES:
        raise HTTPException(status_code=400, detail="Geçersiz yetki rolü! (personel, yetkili veya admin olmalıdır)")
    if role == "admin" and current_user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Admin hesabını sadece Admin açabilir!")

    password = str(payload.get("password", ""))
    validate_password_policy(password)

    u = models.User(
        tenant_id=tenant_id,
        username=uname,
        email=email,
        phone=str(payload.get("phone", "")).strip(),
        password_hash=hash_password(password),
        full_name=full_name,
        role=role,
        unit=str(payload.get("unit", "Merkez")),
        title=str(payload.get("title", "Personel")),
        photo=str(payload.get("photo", "")),
        is_active=True,
        approval_status="Approved",
        approved_by=current_user["full_name"],
        created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    )
    db.add(u)
    db.commit()
    save_audit(db, tenant_id, current_user["full_name"], "DOĞRUDAN_HESAP_AÇILDI", f"{full_name} ({role}) hesabı oluşturuldu.")
    return {"message": f"{full_name} hesabı aktif olarak oluşturuldu."}


# --- 3. ARAÇLAR, PERSONEL ZİMMETLİ DÜZENLEME & GÜNLÜK KM HESAPLAMA ---
def vehicle_to_dict(v: models.Vehicle) -> Dict[str, Any]:
    res = {"id": v.id}
    for k in VEHICLE_KEYS:
        res[k] = getattr(v, k, "") or ""
    return res


@app.get("/api/vehicles")
def get_vehicles(current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    service = VehicleService(db=db, tenant_id=current_user["tenant_id"])
    rows = service.list_vehicles()
    return [vehicle_to_dict(r) for r in rows]


@app.get("/api/daily-km")
def get_daily_km_logs(current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    service = VehicleService(db=db, tenant_id=current_user["tenant_id"])
    rows = service.list_daily_km_logs(limit=500)
    return [
        {
            "id": r.id,
            "plate": r.plate,
            "date_str": r.date_str,
            "first_km": r.first_km,
            "last_km": r.last_km,
            "daily_km_diff": r.daily_km_diff,
            "first_edit_time": r.first_edit_time,
            "last_edit_time": r.last_edit_time,
            "first_editor": r.first_editor,
            "last_editor": r.last_editor,
            "edit_count": r.edit_count,
        }
        for r in rows
    ]


@app.post("/api/vehicles/save")
def save_vehicle(payload: Dict[str, Any], current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    vid = payload.get("id")
    role = current_user["role"]
    tenant_id = current_user["tenant_id"]
    service = VehicleService(db=db, tenant_id=tenant_id)

    # EĞER PERSONEL İSE: Sadece kendi sorumlu olduğu aracı ve sadece kısıtlı saha alanlarını düzenleyebilir!
    if role == "personel":
        if not vid:
            raise HTTPException(status_code=403, detail="Personel yeni araç kartı açamaz, yalnızca sorumlu olduğu aracı güncelleyebilir!")
        target = service.get_vehicle_by_id(vid)
        if not target:
            raise HTTPException(status_code=404, detail="Araç bulunamadı!")

        is_responsible = (
            normalize_name(target.responsible) == normalize_name(current_user["full_name"])
            or normalize_name(target.responsible) == normalize_name(current_user["username"])
            or normalize_name(target.unit) == normalize_name(current_user["unit"])
        )
        if not is_responsible:
            raise HTTPException(status_code=403, detail="Bu aracın sorumlusu siz değilsiniz! Yalnızca zimmetli araçlarınızı düzenleyebilirsiniz.")

        old_km = float(target.km or 0)
        changes = []
        for k in PERSONNEL_ALLOWED_VEHICLE_KEYS:
            if k in payload:
                new_val = str(payload.get(k, "") or "").strip()
                old_val = str(getattr(target, k, "") or "").strip()
                if new_val != old_val:
                    setattr(target, k, new_val)
                    changes.append(f"{k}: '{old_val}' -> '{new_val}'")

        new_km = float(target.km or 0)
        db.commit()
        if new_km > 0:
            record_daily_km_movement(db, tenant_id, target.plate, new_km, current_user["full_name"], baseline_km=old_km)

        change_summary = ", ".join(changes) if changes else "Saha kontrol güncellemesi"
        push_notification(
            db,
            tenant_id,
            current_user["full_name"],
            role,
            "ARAÇ_DÜZENLEME",
            f"Personel Araç Güncellemesi: {target.plate}",
            f"{current_user['full_name']} sorumlu olduğu {target.plate} aracında güncelleme yaptı: {change_summary}",
            target.plate,
        )
        save_audit(db, tenant_id, current_user["full_name"], "PERSONEL_ARAÇ_GÜNCELLEME", f"{target.plate} -> {change_summary}")
        return {"message": "Sorumlu olduğunuz araç bilgileri güncellendi ve yetkililere bildirim iletildi.", "vehicle": vehicle_to_dict(target)}

    # ADMİN VEYA YETKİLİ İSE TAM KAYIT / GÜNCELLEME
    target = None
    if vid:
        target = service.get_vehicle_by_id(vid)
        if not target:
            raise HTTPException(status_code=404, detail="Araç bulunamadı!")

    raw_plate = payload.get("plate", "")
    p_norm = normalize_plate(raw_plate)
    if not p_norm:
        raise HTTPException(status_code=400, detail="Plaka alanı zorunludur!")

    duplicate = service.get_vehicle_by_plate(p_norm)
    if duplicate and (not vid or duplicate.id != vid):
        raise HTTPException(status_code=400, detail=f"'{format_display_plate(raw_plate)}' plakası zaten kayıtlı!")

    clean_data = {k: str(payload.get(k, "") or "").strip() for k in VEHICLE_KEYS}
    clean_data["plate"] = format_display_plate(raw_plate)
    if clean_data.get("vizeDate") and not clean_data.get("inspection"):
        clean_data["inspection"] = clean_data["vizeDate"]

    new_hash = compute_dict_hash(clean_data)

    if target:
        old_km = float(target.km or 0)
        for k, val in clean_data.items():
            setattr(target, k, val)
        target.plate_norm = p_norm
        target.data_hash = new_hash
        db.commit()

        new_km = float(clean_data.get("km") or 0)
        if new_km > 0:
            record_daily_km_movement(db, tenant_id, clean_data["plate"], new_km, current_user["full_name"], baseline_km=old_km)

        push_notification(
            db,
            tenant_id,
            current_user["full_name"],
            role,
            "KM_GÜNCELLEME",
            f"{clean_data['plate']} Araç Kartı Güncellendi",
            f"Güncel KM: {clean_data['km']} | Durum: {clean_data['status']}",
            clean_data["plate"],
        )
        save_audit(db, tenant_id, current_user["full_name"], "ARAÇ_GÜNCELLENDİ", f"{clean_data['plate']} güncellendi.")
        return {"message": "Araç güncellendi.", "vehicle": vehicle_to_dict(target)}
    else:
        new_v = models.Vehicle(
            **clean_data,
            plate_norm=p_norm,
            data_hash=new_hash,
            tenant_id=tenant_id,
        )
        db.add(new_v)
        db.commit()
        db.refresh(new_v)
        new_km = float(clean_data.get("km") or 0)
        if new_km > 0:
            record_daily_km_movement(db, tenant_id, clean_data["plate"], new_km, current_user["full_name"], baseline_km=new_km)
        save_audit(db, tenant_id, current_user["full_name"], "ARAÇ_EKLENDİ", f"{clean_data['plate']} eklendi.")
        return {"message": "Yeni araç eklendi.", "vehicle": vehicle_to_dict(new_v)}


@app.post("/api/vehicles/bulk-upsert")
def bulk_upsert_vehicles(data: BulkVehiclesRequest, current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    if current_user["role"] not in ("admin", "yetkili"):
        raise HTTPException(status_code=403, detail="Toplu yükleme yetkiniz yok!")

    tenant_id = current_user["tenant_id"]
    added, updated, skipped = 0, 0, 0
    seen = set()

    service = VehicleService(db=db, tenant_id=tenant_id)
    for row in data.rows:
        raw_plate = row.get("plate", "")
        p_norm = normalize_plate(raw_plate)
        if not p_norm or p_norm in seen:
            skipped += 1
            continue
        seen.add(p_norm)

        clean_data = {k: str(row.get(k, "") or "").strip() for k in VEHICLE_KEYS}
        clean_data["plate"] = format_display_plate(raw_plate)
        row_hash = compute_dict_hash(clean_data)

        existing = service.get_vehicle_by_plate(p_norm)
        if existing:
            if existing.data_hash == row_hash:
                skipped += 1
                continue
            old_km = float(existing.km or 0)
            for k, val in clean_data.items():
                if val != "": #SADECE DOLU OLANLARI GÜNCELLE, BOŞ OLANLARI ATLA
                    setattr(existing, k, val)
            existing.data_hash = compute_dict_hash({k: getattr(existing, k, "") for k in VEHICLE_KEYS})
            new_km = float(existing.km or 0)
            if new_km > 0:
                record_daily_km_movement(db, tenant_id, existing.plate, new_km, current_user["full_name"], baseline_km=old_km)
            updated += 1
        else:
            new_v = models.Vehicle(
                **clean_data,
                tenant_id=tenant_id,
                plate_norm=p_norm,
                data_hash=row_hash,
            )
            db.add(new_v)
            new_km = float(clean_data.get("km") or 0)
            if new_km > 0:
                record_daily_km_movement(db, tenant_id, clean_data["plate"], new_km, current_user["full_name"], baseline_km=new_km)
            added += 1

    db.commit()
    push_notification(
        db,
        tenant_id,
        current_user["full_name"],
        current_user["role"],
        "TOPLU_AKTARIM",
        f"Toplu Araç Excel Aktarımı ({added} Yeni, {updated} Güncel)",
        f"Mükerrer olduğu için iptal edilen kayıt: {skipped}",
    )
    return {"added": added, "updated": updated, "skipped": skipped}


@app.delete("/api/vehicles/{vehicle_id}")
def delete_vehicle(
    vehicle_id: int,
    confirm_plate: str = "",
    reason: str = "",
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user["role"] not in ("admin", "yetkili"):
        raise HTTPException(status_code=403, detail="Araç silme yetkiniz yok!")

    tenant_id = current_user["tenant_id"]
    service = VehicleService(db=db, tenant_id=tenant_id)
    v = service.get_vehicle_by_id(vehicle_id)
    if not v:
        raise HTTPException(status_code=404, detail="Araç bulunamadı!")
    if normalize_plate(confirm_plate) != v.plate_norm:
        raise HTTPException(status_code=400, detail=f"Silmek için '{v.plate}' plakasını doğru yazmalısınız!")

    plate = v.plate
    db.query(models.ModuleRecord).filter(
        models.ModuleRecord.plate == plate,
        models.ModuleRecord.tenant_id == tenant_id,
    ).delete()
    service.delete_vehicle(vehicle_id)
    save_audit(db, tenant_id, current_user["full_name"], "ARAÇ_SİLİNDİ", f"{plate} silindi. Gerekçe: {reason}")
    return {"message": f"{plate} kalıcı olarak silindi."}


# --- 4. OPERASYONEL MODÜLLER (ARIZA, YAKIT, MUAYENE, KAZA VB.) ---
@app.get("/api/modules")
def get_all_module_records(current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    module_service = ModuleService(db=db, tenant_id=current_user["tenant_id"])
    rows = module_service.list_records()
    grouped: Dict[str, List[Dict[str, Any]]] = {
        "faults": [], "maintenance": [], "tires_battery": [], "insurance": [],
        "inspection": [], "accidents": [], "assignments": [], "usage": [], "fuel": [], "purchases": []
    }
    for r in rows:
        item = json.loads(r.payload_json)
        item["id"] = r.id
        item["_created_by"] = r.created_by
        item["_created_at"] = r.created_at
        grouped.setdefault(r.module_key, []).append(item)
    return grouped


@app.post("/api/modules/create")
def create_module_record(data: ModuleRecordRequest, current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    tenant_id = current_user["tenant_id"]
    r_hash = compute_dict_hash({"mod": data.module_key, **data.record}, ignore_keys=["id"])
    if db.query(models.ModuleRecord).filter(
        models.ModuleRecord.tenant_id == tenant_id,
        models.ModuleRecord.row_hash == r_hash,
    ).first():
        raise HTTPException(status_code=400, detail="Bu kayıt birebir aynı bilgilerle zaten girilmiş! Çift kayıt engellendi.")

    plate = format_display_plate(data.record.get("Plaka", ""))
    new_rec = models.ModuleRecord(
        tenant_id=tenant_id,
        module_key=data.module_key,
        plate=plate,
        payload_json=json.dumps(data.record, ensure_ascii=False),
        row_hash=r_hash,
        created_by=current_user["full_name"],
        created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    )
    db.add(new_rec)

    # Arıza, Yakıt, Muayene veya Kullanım girildiğinde KM ve Durum Senkronizasyonu
    if plate:
        vehicle_service = VehicleService(db=db, tenant_id=tenant_id)
        v = vehicle_service.get_vehicle_by_plate(normalize_plate(plate))
        if v:
            old_km = float(v.km or 0)
            candidates = [
                data.record.get("İlk KM"), data.record.get("Son KM"),
                data.record.get("Arıza KM"), data.record.get("Çözüm KM"),
                data.record.get("Başlangıç KM"), data.record.get("Bitiş KM"), data.record.get("KM"),
            ]
            for c_val in candidates:
                try:
                    num = float(c_val or 0)
                    if num > 0:
                        record_daily_km_movement(db, tenant_id, v.plate, num, current_user["full_name"], baseline_km=old_km)
                        if num > float(v.km or 0):
                            v.km = str(int(num))
                except ValueError:
                    pass

            if data.module_key == "faults":
                durum = data.record.get("Durum", "")
                if "Onarıldı" in durum:
                    v.status = "Aktif"
                elif "Serviste" in durum or "Parça" in durum:
                    v.status = "Serviste"
                else:
                    v.status = "Arızalı"

            if data.module_key == "inspection" and data.record.get("Son Tarih (Geçerlilik Sonu)"):
                v.vizeDate = data.record["Son Tarih (Geçerlilik Sonu)"]
                v.inspection = data.record["Son Tarih (Geçerlilik Sonu)"]

    db.commit()

    push_notification(
        db,
        tenant_id,
        current_user["full_name"],
        current_user["role"],
        data.module_key.upper(),
        f"Yeni {data.module_key.upper()} Kaydı: {plate or 'Genel'}",
        f"{current_user['full_name']} tarafından {plate or 'sisteme'} yeni kayıt eklendi.",
        plate,
    )
    return {"message": "Kayıt başarıyla eklendi ve bildirim oluşturuldu."}


@app.post("/api/modules/bulk-import")
def bulk_import_module(data: BulkModuleRequest, current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    tenant_id = current_user["tenant_id"]
    existing_hashes = {
        r[0]
        for r in db.query(models.ModuleRecord.row_hash).filter(
            models.ModuleRecord.tenant_id == tenant_id,
            models.ModuleRecord.module_key == data.module_key,
        ).all()
    }
    added, skipped = 0, 0
    batch = []
    now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    for row in data.rows:
        r_hash = compute_dict_hash({"mod": data.module_key, **row}, ignore_keys=["id"])
        if r_hash in existing_hashes:
            skipped += 1
            continue
        existing_hashes.add(r_hash)
        plate = format_display_plate(row.get("Plaka", ""))
        batch.append(
            models.ModuleRecord(
                tenant_id=tenant_id,
                module_key=data.module_key,
                plate=plate,
                payload_json=json.dumps(row, ensure_ascii=False),
                row_hash=r_hash,
                created_by=current_user["full_name"],
                created_at=now_s,
            )
        )
        added += 1
    if batch:
        db.bulk_save_objects(batch)
        db.commit()
    push_notification(
        db,
        tenant_id,
        current_user["full_name"],
        current_user["role"],
        f"{data.module_key.upper()}_EXCEL",
        f"Toplu Excel Aktarımı ({data.module_key.upper()}): +{added} Kayıt",
        f"Mükerrer olduğu için iptal edilen satır: {skipped}",
    )
    return {"added": added, "skipped": skipped}


@app.delete("/api/modules/{record_id}")
def delete_module_record(record_id: int, current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    if current_user["role"] not in ("admin", "yetkili"):
        raise HTTPException(status_code=403, detail="Silme yetkiniz yok!")
    module_service = ModuleService(db=db, tenant_id=current_user["tenant_id"])
    deleted = module_service.delete_record(record_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Kayıt bulunamadı!")
    return {"message": "Silindi."}


# --- 5. OKUNDU / OKUNMADI TİKLİ BİLDİRİM MERKEZİ ENDPOINTLERİ ---
@app.get("/api/notifications")
def get_notifications(current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(models.NotificationLog)
        .filter(models.NotificationLog.tenant_id == current_user["tenant_id"])
        .order_by(models.NotificationLog.id.desc())
        .limit(200)
        .all()
    )
    return [
        {
            "id": r.id,
            "timestamp": r.timestamp,
            "actor_user": r.actor_user,
            "actor_role": r.actor_role,
            "category": r.category,
            "plate": r.plate,
            "title": r.title,
            "details": r.details,
            "is_read": r.is_read,
            "read_by": r.read_by,
            "read_at": r.read_at,
        }
        for r in rows
    ]


@app.post("/api/notifications/{notif_id}/toggle-read")
def toggle_notification_read(notif_id: int, current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    if current_user["role"] not in ("admin", "yetkili"):
        raise HTTPException(status_code=403, detail="Bildirimleri okundu işaretleme yetkisi Yetkili ve Adminlere aittir!")
    n = db.query(models.NotificationLog).filter(
        models.NotificationLog.id == notif_id,
        models.NotificationLog.tenant_id == current_user["tenant_id"],
    ).first()
    if not n:
        raise HTTPException(status_code=404, detail="Bildirim bulunamadı!")
    n.is_read = not n.is_read
    n.read_by = current_user["full_name"] if n.is_read else ""
    n.read_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S") if n.is_read else ""
    db.commit()
    return {"is_read": n.is_read, "read_by": n.read_by}


@app.post("/api/notifications/mark-all-read")
def mark_all_notifications_read(current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    if current_user["role"] not in ("admin", "yetkili"):
        raise HTTPException(status_code=403, detail="Yetkiniz yok!")
    now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    db.query(models.NotificationLog).filter(
        models.NotificationLog.tenant_id == current_user["tenant_id"],
        models.NotificationLog.is_read == False,
    ).update({"is_read": True, "read_by": current_user["full_name"], "read_at": now_s})
    db.commit()
    return {"message": "Tüm bildirimler okundu olarak işaretlendi."}


@app.get("/api/logs/audit")
def get_audit_logs(current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    if current_user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Denetim izini yalnızca Admin görebilir!")
    return (
        db.query(models.AuditLog)
        .filter(models.AuditLog.tenant_id == current_user["tenant_id"])
        .order_by(models.AuditLog.id.desc())
        .limit(250)
        .all()
    )


@app.post("/api/admin/backup-database")
def create_database_backup(current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    if current_user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Bu işlem sadece admin yetkisine sahip kullanıcılar içindir!")
    try:
        target = backup_database(BACKUP_DIR)
        save_audit(db, current_user["tenant_id"], current_user["full_name"], "VERİTABANI_YEDEĞİ", str(target))
        return {"message": "Veritabanı yedeği oluşturuldu.", "file": str(target)}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Yedek alınamadı: {exc}")

@app.get("/api/tenant/backup")
def export_tenant_backup(
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Kurum yedeğini yalnızca Admin alabilir!")
    service = TenantBackupService(db=db, tenant_id=current_user["tenant_id"])
    backup_payload = service.export_backup()
    save_audit(
        db,
        current_user["tenant_id"],
        current_user["full_name"],
        "KURUM_YEDEĞİ_ALINDI",
        f"Yedek dışa aktarıldı: {backup_payload['counts']}",
    )
    return backup_payload


@app.post("/api/tenant/restore")
def restore_tenant_backup(
    payload: TenantRestoreRequest,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Geri yükleme işlemini yalnızca Admin yapabilir!")
    if not payload.confirm: 
        raise HTTPException(
            status_code=400,
            detail="Geri yükleme mevcut kurum verilerinin üzerine yazar; devam etmek için confirm=true gönderilmelidir!",
        )

    service = TenantBackupService(db=db, tenant_id=current_user["tenant_id"])
    try:
        counts = service.restore_backup(
            checksum=payload.checksum,
            data=payload.data,
            snapshot_dir=BACKUP_DIR,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    save_audit(
        db,
        current_user["tenant_id"],
        current_user["full_name"],
        "KURUM_YEDEĞİ_GERİ_YÜKLENDİ",
        f"Geri yüklenen kayıtlar: {counts}",
    )
    return {"message": "Kurum yedeği başarıyla geri yüklendi.", "restored": counts}

# --- 6. KURUM YÖNETİMİ (ONBOARDING & SUBDOMAIN ÇÖZÜMLEME) ---
@app.post("/api/tenants/onboard")
def onboard_tenant(
    data: TenantOnboardRequest,
    x_platform_key: Optional[str] = Header(None, alias="X-Platform-Key"),
    db: Session = Depends(get_db),
):
    # Kurum açma yalnızca platform yöneticisine aittir. Anahtar tanımlı değilse uç nokta kapalıdır.
    if not PLATFORM_ADMIN_KEY:
        raise HTTPException(status_code=404, detail="Bulunamadı.")
    if not x_platform_key or not hmac.compare_digest(
        x_platform_key.encode("utf-8"), PLATFORM_ADMIN_KEY.encode("utf-8")
    ):
        raise HTTPException(status_code=403, detail="Platform yetkisi gerekli!")

    validate_password_policy(data.admin_password)
    try:
        tenant, admin_user = TenantService.onboard_tenant(
            db=db,
            company_name=data.company_name,
            slug=data.slug,
            admin_username=data.admin_username,
            admin_email=data.admin_email,
            admin_phone=data.admin_phone,
            admin_password=data.admin_password,
            admin_full_name=data.admin_full_name,
            hash_password_fn=hash_password,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    save_audit(
        db,
        tenant.id,
        admin_user.full_name,
        "KURUM_OLUŞTURULDU",
        f"'{tenant.name}' (slug: {tenant.slug}) kurumu oluşturuldu.",
    )
    return {
        "message": "Kurum ve yönetici hesabı başarıyla oluşturuldu.",
        "tenant": {
            "id": tenant.id,
            "name": tenant.name,
            "slug": tenant.slug,
            "plan": tenant.plan,
            "is_active": tenant.is_active,
        },
        "admin_username": admin_user.username,
    }


@app.get("/api/tenants/resolve/{slug}")
def resolve_tenant_public(slug: str, db: Session = Depends(get_db)):
    tenant = TenantService.get_by_slug(db, slug)
    if not tenant or not tenant.is_active:
        raise HTTPException(status_code=404, detail="Aktif kurum bulunamadı!")
    return {"name": tenant.name, "slug": tenant.slug, "plan": tenant.plan}


@app.get("/api/tenants/current")
def get_current_tenant(current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    tenant = db.query(models.Tenant).filter(models.Tenant.id == current_user["tenant_id"]).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Kurum bulunamadı!")
    return {
        "id": tenant.id,
        "name": tenant.name,
        "slug": tenant.slug,
        "plan": tenant.plan,
        "is_active": tenant.is_active,
    }

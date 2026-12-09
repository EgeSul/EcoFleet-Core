import os
import sys
import json
import hashlib
import secrets
import hmac
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
from contextlib import asynccontextmanager
import asyncio
import smtplib
from email.message import EmailMessage
from pathlib import Path

from fastapi import FastAPI, HTTPException, Depends, Header, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from loguru import logger
from sqlalchemy.orm import Session
from sqlalchemy import or_

sys.path.append(os.path.abspath("./EcoFleet.API"))
from database import engine, get_db, SessionLocal, backup_database
import models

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

def hash_password(password: str) -> str:
    return hashlib.sha256(f"MUSKI_SALT_{password}".encode("utf-8")).hexdigest()

def normalize_plate(plate: str) -> str:
    return "".join(ch for ch in str(plate or "").upper() if ch.isalnum())

def normalize_name(name: str) -> str:
    return " ".join(str(name or "").strip().lower().split())

def format_display_plate(plate: str) -> str:
    return " ".join(str(plate or "").strip().upper().split())

def compute_dict_hash(data: Dict[str, Any], ignore_keys: List[str] = None) -> str:
    ignore = set(ignore_keys or [])
    clean_items = {
        str(k).strip().lower(): str(v or "").strip().lower()
        for k, v in sorted(data.items())
        if k not in ignore
    }
    raw = json.dumps(clean_items, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()

def save_audit(db: Session, user: str, action: str, details: str):
    log = models.AuditLog(
        timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        user=user,
        action=action,
        details=details
    )
    db.add(log)
    db.commit()

def push_notification(
    db: Session,
    actor_user: str,
    actor_role: str,
    category: str,
    title: str,
    details: str,
    plate: str = ""
):
    notif = models.NotificationLog(
        timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        actor_user=actor_user,
        actor_role=actor_role,
        category=category,
        plate=plate,
        title=title,
        details=details,
        is_read=False
    )
    db.add(notif)
    db.commit()

def record_daily_km_movement(db: Session, plate: str, km_val: float, editor_name: str, baseline_km: Optional[float] = None):
    """Gün içerisinde yapılan ilk KM ve son KM düzenlemesini takip eder ve günlük farkı hesaplar."""
    if km_val <= 0:
        return
    p_disp = format_display_plate(plate)
    today_str = datetime.now().strftime("%Y-%m-%d")
    now_time = datetime.now().strftime("%H:%M:%S")

    log = db.query(models.DailyKmLog).filter(
        models.DailyKmLog.plate == p_disp,
        models.DailyKmLog.date_str == today_str
    ).first()

    if not log:
        start_km = baseline_km if (baseline_km is not None and baseline_km > 0 and baseline_km <= km_val) else km_val
        diff = max(0.0, km_val - start_km)
        log = models.DailyKmLog(
            plate=p_disp,
            date_str=today_str,
            first_km=start_km,
            last_km=km_val,
            daily_km_diff=diff,
            first_edit_time=now_time,
            last_edit_time=now_time,
            first_editor=editor_name,
            last_editor=editor_name,
            edit_count=1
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

# --- BAŞLANGIÇ VERİLERİ (IT BİRİMİ 3 ÖZEL HESAP & ZENGİN ÖRNEK VERİ) ---
# Demo seed kaldırıldı; bu fonksiyon kullanıcı verisi oluşturmaz.
def seed_initial_data():
    return None

# Demo verileri kaynaktan çıkarılmıştır. Boş veritabanında kayıtlar kullanıcı işlemleriyle oluşturulur.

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

allowed_origins = [origin.strip() for origin in os.getenv("ECOFLEET_CORS_ORIGINS", "http://127.0.0.1:5173,http://localhost:5173,http://127.0.0.1:5174,http://localhost:5174").split(",") if origin.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

_secret = os.getenv("ECOFLEET_SECRET_KEY")
if not _secret:
    _secret = secrets.token_hex(32)
SECRET_KEY = _secret.encode("utf-8")

def create_signed_token(user_id: int) -> str:
    sig = hmac.new(SECRET_KEY, str(user_id).encode(), hashlib.sha256).hexdigest()
    return f"{user_id}.{sig}"

def verify_signed_token(token: str) -> Optional[int]:
    try:
        uid_str, sig = token.split(".", 1)
        expected = hmac.new(SECRET_KEY, uid_str.encode(), hashlib.sha256).hexdigest()
        return int(uid_str) if hmac.compare_digest(sig, expected) else None
    except Exception:
        return None
# --- KULLANICI KİMLİK DOĞRULAMA bootstrap-admin ---
def get_current_user(authorization: Optional[str] = Header(None), db: Session = Depends(get_db)) -> Dict[str, Any]:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Oturum açmanız gerekiyor!")
    token = authorization.split(" ", 1)[1].strip()
    user_id = verify_signed_token(token)
    if not user_id:
        raise HTTPException(status_code=401, detail="Oturum geçersiz, lütfen tekrar giriş yapın!")
    user = db.query(models.User).filter(models.User.id == user_id).first()
    if not user or not user.is_active or user.approval_status != "Approved":
        raise HTTPException(status_code=403, detail="Hesabınız aktif değil!")
    return {
        "id": user.id, "username": user.username, "email": user.email, "phone": user.phone,
        "full_name": user.full_name, "role": user.role, "unit": user.unit, "title": user.title,
        "tenant_id": getattr(user, "tenant_id", 1), "photo": user.photo
    }

# --- DTO ŞEMALARI ---
class LoginRequest(BaseModel):
    identifier: str  # Kullanıcı adı, E-posta veya Telefon numarası
    password: str
    otp: Optional[str] = None

class RegisterRequest(BaseModel):
    username: str
    email: str
    phone: str
    password: str
    full_name: str
    unit: str
    title: Optional[str] = "Saha Personeli"
    photo: Optional[str] = ""

class UserApprovalAction(BaseModel):
    confirm_full_name: str  # Güvenlik için kullanıcının tam adını yazma zorunluluğu
    target_role: str        # 'personel', 'yetkili', 'admin'
    approve: bool = True

class BulkVehiclesRequest(BaseModel):
    rows: List[Dict[str, Any]]

class ModuleRecordRequest(BaseModel):
    module_key: str
    record: Dict[str, Any]

class BulkModuleRequest(BaseModel):
    module_key: str
    rows: List[Dict[str, Any]]

class BootstrapAdminRequest(BaseModel):
    bootstrap_key: str
    username: str
    email: str
    phone: str
    password: str
    full_name: str
    unit: str = "Bilgi İşlem Dairesi Başkanlığı"
    title: str = "IT Sistem Mimarı"

class RestoreDatabaseRequest(BaseModel):
    backup_file: str

# --- 1. BOOTSTRAP, GİRİŞ & KAYIT BAŞVURU SİSTEMİ ---
@app.post("/api/auth/bootstrap-admin")
def bootstrap_admin(data: BootstrapAdminRequest, db: Session = Depends(get_db)):
    """Veritabanı ilk kez kurulurken tekil başlangıç adminini oluşturur."""
    configured_key = os.getenv("ECOFLEET_BOOTSTRAP_KEY", "")
    if not configured_key:
        raise HTTPException(status_code=503, detail="Bootstrap anahtarı sunucu ortamında tanımlı değil!")
    if not secrets.compare_digest(str(data.bootstrap_key), configured_key):
        raise HTTPException(status_code=403, detail="Bootstrap anahtarı geçersiz!")

    if db.query(models.User).filter(models.User.role == "admin").first():
        raise HTTPException(status_code=409, detail="Sistemde zaten bir admin hesabı bulunuyor!")

    username = data.username.strip().lower()
    email = data.email.strip().lower()
    if len(username) < 3 or len(data.full_name.strip()) < 3 or len(data.password) < 8:
        raise HTTPException(status_code=400, detail="Kullanıcı adı, ad soyad ve en az 8 karakterlik şifre zorunludur!")
    if db.query(models.User).filter(or_(models.User.username == username, models.User.email == email)).first():
        raise HTTPException(status_code=409, detail="Bu kullanıcı adı veya e-posta zaten kullanımda!")

    admin = models.User(
        username=username,
        email=email,
        phone=data.phone.strip(),
        password_hash=hash_password(data.password),
        full_name=data.full_name.strip(),
        role="admin",
        unit=data.unit.strip() or "Bilgi İşlem Dairesi Başkanlığı",
        title=data.title.strip() or "IT Sistem Mimarı",
        is_active=True,
        approval_status="Approved",
        approved_by="SYSTEM_BOOTSTRAP",
        created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        tenant_id=1
    )
    db.add(admin)
    db.commit()
    db.refresh(admin)
    save_audit(db, admin.full_name, "BOOTSTRAP_ADMIN", f"İlk admin '{admin.username}' tek-seferlik bootstrap ile oluşturuldu.")
    return {"message": "İlk admin hesabı oluşturuldu.", "username": admin.username, "role": admin.role}

@app.post("/api/auth/login")
def login(data: LoginRequest, http_request: Request, db: Session = Depends(get_db)):
    ident = data.identifier.strip()
    ident_low = ident.lower()
    ip_address = http_request.client.host if http_request.client else "unknown"

    user = db.query(models.User).filter(
        or_(models.User.username == ident_low, models.User.email == ident_low, models.User.phone == ident)
    ).first()

    if not user:
        db.add(models.SecurityEvent(
            tenant_id=getattr(user, "tenant_id", 1), ip_address=ip_address, username=ident,
            event_type="FAILED_LOGIN_UNKNOWN_USER", risk_score=35, blocked=False,
            details="Bilinmeyen kullanıcı denemesi", created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        ))
        db.commit()
        raise HTTPException(status_code=401, detail="Kullanıcı adı, e-posta veya telefon numarası bulunamadı!")

    tenant_id = getattr(user, "tenant_id", 1)
    if getattr(user, "locked_until", ""):
        try:
            locked_until = datetime.strptime(user.locked_until, "%Y-%m-%d %H:%M:%S")
            if locked_until > datetime.now():
                db.add(models.SecurityEvent(tenant_id=tenant_id, ip_address=ip_address, username=user.username,
                    event_type="LOCKOUT_BLOCK", risk_score=100, blocked=True,
                    details="Kilitleme süresince giriş engellendi", created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
                db.commit()
                raise HTTPException(status_code=423, detail="Hesap geçici olarak kilitlendi. Biraz sonra tekrar deneyin.")
        except ValueError:
            user.locked_until = ""

    if user.password_hash != hash_password(data.password):
        user.failed_login_attempts = (getattr(user, "failed_login_attempts", 0) or 0) + 1
        risk_score = min(100, user.failed_login_attempts * 20)
        blocked = user.failed_login_attempts >= 5
        if blocked:
            user.locked_until = (datetime.now() + timedelta(minutes=15)).strftime("%Y-%m-%d %H:%M:%S")
        db.add(models.SecurityEvent(tenant_id=tenant_id, ip_address=ip_address, username=user.username,
            event_type="FAILED_LOGIN", risk_score=risk_score, blocked=blocked,
            details=f"{user.failed_login_attempts}. hatalı parola denemesi", created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
        db.commit()
        if blocked:
            raise HTTPException(status_code=423, detail="5 hatalı deneme nedeniyle hesap 15 dakika kilitlendi.")
        raise HTTPException(status_code=401, detail="Hatalı şifre girdiniz!")

    user.failed_login_attempts = 0
    user.locked_until = ""

    if user.approval_status == "Pending" or not user.is_active:
        db.commit()
        raise HTTPException(status_code=403, detail="Hesabınız henüz Admin veya Yetkili tarafından onaylanmamıştır!")
    if user.approval_status == "Rejected":
        db.commit()
        raise HTTPException(status_code=403, detail="Kayıt başvurunuz yetkili tarafından reddedilmiştir.")

    require_otp = os.getenv("ECOFLEET_REQUIRE_EMAIL_OTP", "1") == "1"
    if require_otp:
        now = datetime.now()
        code_valid = False
        if getattr(user, "verification_expires", ""):
            try:
                code_valid = datetime.strptime(user.verification_expires, "%Y-%m-%d %H:%M:%S") > now
            except ValueError:
                code_valid = False

        if not data.otp:
            code = f"{secrets.randbelow(1000000):06d}"
            user.verification_code = hash_password(code)
            user.verification_expires = (now + timedelta(minutes=10)).strftime("%Y-%m-%d %H:%M:%S")
            db.commit()
            db.add(models.SecurityEvent(tenant_id=tenant_id, ip_address=ip_address, username=user.username,
                event_type="OTP_SENT", risk_score=10, blocked=False,
                details="E-posta doğrulama kodu oluşturuldu", created_at=now.strftime("%Y-%m-%d %H:%M:%S")))
            db.commit()
            try:
                send_email_otp(user.email, code)
            except Exception as exc:
                db.add(models.SecurityEvent(tenant_id=tenant_id, ip_address=ip_address, username=user.username,
                    event_type="OTP_EMAIL_FAILED", risk_score=45, blocked=False,
                    details=str(exc), created_at=now.strftime("%Y-%m-%d %H:%M:%S")))
                db.commit()
            response = {"otp_required": True, "message": "E-posta doğrulama kodu gönderildi."}
            if os.getenv("ECOFLEET_EMAIL_OTP_MODE", "demo") == "demo":
                response["demo_code"] = code
            return response

        if not code_valid or user.verification_code != hash_password(str(data.otp).strip()):
            db.add(models.SecurityEvent(tenant_id=tenant_id, ip_address=ip_address, username=user.username,
                event_type="INVALID_OTP", risk_score=55, blocked=False,
                details="Geçersiz veya süresi dolmuş OTP", created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
            db.commit()
            raise HTTPException(status_code=401, detail="E-posta doğrulama kodu geçersiz veya süresi dolmuş!")

        user.email_verified = True
        user.verification_code = ""
        user.verification_expires = ""

    db.commit()
    token = create_signed_token(user.id)
    user_info = {"id": user.id, "username": user.username, "email": user.email, "phone": user.phone,
        "full_name": user.full_name, "role": user.role, "unit": user.unit, "title": user.title, "photo": user.photo}
    db.add(models.SecurityEvent(tenant_id=tenant_id, ip_address=ip_address, username=user.username,
        event_type="LOGIN_SUCCESS", risk_score=0, blocked=False,
        details="Başarılı giriş", created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
    save_audit(db, f"{user.full_name} ({user.role})", "GİRİŞ_YAPILDI", f"'{user.username}' hesabı ile oturum açıldı.")
    db.commit()
    return {"token": token, "user": user_info}

@app.post("/api/auth/register")
def register_account(data: RegisterRequest, db: Session = Depends(get_db)):
    uname = data.username.strip().lower()
    email = data.email.strip().lower()
    phone = data.phone.strip()

    if not uname or not data.full_name.strip() or len(data.password) < 4:
        raise HTTPException(status_code=400, detail="Ad soyad, kullanıcı adı ve en az 4 haneli şifre zorunludur!")

    if db.query(models.User).filter(models.User.username == uname).first():
        raise HTTPException(status_code=400, detail=f"'{uname}' kullanıcı adı zaten kayıtlı!")
    if email and db.query(models.User).filter(models.User.email == email).first():
        raise HTTPException(status_code=400, detail=f"'{email}' e-posta adresi zaten sistemde kayıtlı!")

    new_user = models.User(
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
        created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    )
    db.add(new_user)
    db.commit()

    push_notification(
        db, data.full_name.strip(), "aday_kullanici", "KULLANICI_ONAY",
        f"Yeni Kayıt Başvurusu: {data.full_name.strip()}",
        f"{data.unit} biriminden {data.full_name} adlı kullanıcının hesap onayı bekliyor."
    )
    save_audit(db, data.full_name.strip(), "KAYIT_BAŞVURUSU", f"'{uname}' hesabı onay beklemek üzere kaydedildi.")
    return {"message": "Kayıt başvurunuz alındı! Admin veya Yetkili onayından sonra giriş yapabilirsiniz."}

# --- 2. KULLANICI YÖNETİMİ (GİZLİLİK KORUMALI & İSİM DOĞRULAMALI ONAY/YETKİ) ---
@app.get("/api/users")
def list_users(current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    # Personeller kullanıcıların telefon, fotoğraf ve hesap listesini GÖREMEZ!
    if current_user["role"] not in ("admin", "yetkili"):
        raise HTTPException(status_code=403, detail="Kullanıcı iletişim ve fotoğraf bilgilerini yalnızca Yetkili ve Admin görebilir!")

    users = db.query(models.User).filter(models.User.tenant_id == current_user.get("tenant_id", 1)).order_by(models.User.id.desc()).all()
    return [
        {
            "id": u.id, "username": u.username, "email": u.email, "phone": u.phone,
            "full_name": u.full_name, "role": u.role, "unit": u.unit, "title": u.title,
            "photo": u.photo, "is_active": u.is_active, "approval_status": u.approval_status,
            "approved_by": u.approved_by, "created_at": u.created_at
        }
        for u in users
    ]

@app.post("/api/users/{user_id}/approve-or-role")
def approve_or_change_role(
    user_id: int,
    data: UserApprovalAction,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if current_user["role"] not in ("admin", "yetkili"):
        raise HTTPException(status_code=403, detail="Yetki verme ve onaylama işlemi sadece Admin ve Yetkililere açıktır!")

    target = db.query(models.User).filter(models.User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Kullanıcı bulunamadı!")

    # GÜVENLİK KURALI: Kişinin tam adını yazmadan onaylama veya yetki değişimi yapılamaz!
    if normalize_name(data.confirm_full_name) != normalize_name(target.full_name):
        raise HTTPException(
            status_code=400,
            detail=f"Güvenlik doğrulaması başarısız! İşlemi onaylamak için '{target.full_name}' adını eksiksiz yazmalısınız."
        )

    if data.target_role == "admin" and current_user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Admin (Geliştirici) yetkisini yalnızca bir Admin verebilir!")

    if not data.approve:
        target.is_active = False
        target.approval_status = "Rejected"
        db.commit()
        save_audit(db, current_user["full_name"], "KULLANICI_REDDEDİLDİ", f"{target.full_name} başvurusu reddedildi.")
        return {"message": f"{target.full_name} başvurusu reddedildi."}

    target.role = data.target_role
    target.is_active = True
    target.approval_status = "Approved"
    target.approved_by = current_user["full_name"]
    db.commit()

    save_audit(
        db, current_user["full_name"], "KULLANICI_ONAY_YETKİ",
        f"{target.full_name} isim doğrulamasıyla onaylandı. Yeni Yetki: {data.target_role.upper()}"
    )
    return {"message": f"{target.full_name} onaylandı ve yetkisi '{data.target_role.upper()}' olarak tanımlandı."}

@app.post("/api/users/create-direct")
def create_user_direct(
    payload: Dict[str, Any],
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if current_user["role"] not in ("admin", "yetkili"):
        raise HTTPException(status_code=403, detail="Yetkiniz yok!")

    full_name = str(payload.get("full_name", "")).strip()
    confirm_name = str(payload.get("confirm_full_name", "")).strip()
    if not full_name or normalize_name(full_name) != normalize_name(confirm_name):
        raise HTTPException(status_code=400, detail="Güvenlik için personelin Ad Soyad bilgisini doğrulama kutusuna birebir aynı yazmalısınız!")

    uname = str(payload.get("username", "")).strip().lower()
    if not uname or db.query(models.User).filter(models.User.username == uname).first():
        raise HTTPException(status_code=400, detail="Kullanıcı adı boş veya zaten kayıtlı!")

    role = str(payload.get("role", "personel"))
    if role == "admin" and current_user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Admin hesabını sadece Admin açabilir!")

    password = str(payload.get("password", ""))
    if len(password) < 4:
        raise HTTPException(status_code=400, detail="Şifre en az 4 karakter olmalıdır!")

    u = models.User(
        username=uname,
        email=str(payload.get("email", "")).strip().lower(),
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
        created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    )
    db.add(u)
    db.commit()
    save_audit(db, current_user["full_name"], "DOĞRUDAN_HESAP_AÇILDI", f"{full_name} ({role}) hesabı oluşturuldu.")
    return {"message": f"{full_name} hesabı aktif olarak oluşturuldu."}

# --- 3. ARAÇLAR, PERSONEL ZİMMETLİ DÜZENLEME & GÜNLÜK KM HESAPLAMA ---
def vehicle_to_dict(v: models.Vehicle) -> Dict[str, Any]:
    res = {"id": v.id}
    for k in VEHICLE_KEYS:
        res[k] = getattr(v, k, "") or ""
    return res

@app.get("/api/vehicles")
def get_vehicles(current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(models.Vehicle).filter(models.Vehicle.tenant_id == current_user.get("tenant_id", 1)).order_by(models.Vehicle.id.desc()).all()
    return [vehicle_to_dict(r) for r in rows]

@app.get("/api/daily-km")
def get_daily_km_logs(current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(models.DailyKmLog).filter(models.DailyKmLog.tenant_id == current_user.get("tenant_id", 1)).order_by(models.DailyKmLog.id.desc()).limit(500).all()
    return [
        {
            "id": r.id, "plate": r.plate, "date_str": r.date_str,
            "first_km": r.first_km, "last_km": r.last_km, "daily_km_diff": r.daily_km_diff,
            "first_edit_time": r.first_edit_time, "last_edit_time": r.last_edit_time,
            "first_editor": r.first_editor, "last_editor": r.last_editor, "edit_count": r.edit_count
        }
        for r in rows
    ]
 # ARAÇ DÜZENLEME İKİYE AYRILDIĞI İÇİN PERSONEL VE YETKİLİ/ADMİN AYRI KONTROL
@app.post("/api/vehicles/save")
def save_vehicle(payload: Dict[str, Any], current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    vid = payload.get("id")
    role = current_user["role"]

    # EĞER PERSONEL İSE: Sadece kendi sorumlu olduğu aracı ve sadece kısıtlı saha alanlarını düzenleyebilir!
    if role == "personel":
        if not vid:
            raise HTTPException(status_code=403, detail="Personel yeni araç kartı açamaz, yalnızca sorumlu olduğu aracı güncelleyebilir!")
        target = db.query(models.Vehicle).filter(models.Vehicle.id == vid).first()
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
            record_daily_km_movement(db, target.plate, new_km, current_user["full_name"], baseline_km=old_km)

        change_summary = ", ".join(changes) if changes else "Saha kontrol güncellemesi"
        push_notification(
            db, current_user["full_name"], role, "ARAÇ_DÜZENLEME",
            f"Personel Araç Güncellemesi: {target.plate}",
            f"{current_user['full_name']} sorumlu olduğu {target.plate} aracında güncelleme yaptı: {change_summary}",
            target.plate
        )
        save_audit(db, current_user["full_name"], "PERSONEL_ARAÇ_GÜNCELLEME", f"{target.plate} -> {change_summary}")
        return {"message": "Sorumlu olduğunuz araç bilgileri güncellendi ve yetkililere bildirim iletildi.", "vehicle": vehicle_to_dict(target)}

    # ADMİN VEYA YETKİLİ İSE TAM KAYIT / GÜNCELLEME
    raw_plate = payload.get("plate", "")
    p_norm = normalize_plate(raw_plate)
    if not p_norm:
        raise HTTPException(status_code=400, detail="Plaka alanı zorunludur!")

    duplicate = db.query(models.Vehicle).filter(models.Vehicle.plate_norm == p_norm).first()
    if duplicate and (not vid or duplicate.id != vid):
        raise HTTPException(status_code=400, detail=f"'{format_display_plate(raw_plate)}' plakası zaten kayıtlı!")

    clean_data = {k: str(payload.get(k, "") or "").strip() for k in VEHICLE_KEYS}
    clean_data["plate"] = format_display_plate(raw_plate)
    if clean_data.get("vizeDate") and not clean_data.get("inspection"):
        clean_data["inspection"] = clean_data["vizeDate"]

    new_hash = compute_dict_hash(clean_data)

    if vid:
        target = db.query(models.Vehicle).filter(models.Vehicle.id == vid).first()
        if not target:
            raise HTTPException(status_code=404, detail="Araç bulunamadı!")
        old_km = float(target.km or 0) #Bu şu demek: Aynı birimde çalışan A personeli, kendi zimmetinde olmayan ama aynı birimde görünen B personelinin aracını da düzenleyebilir. Eğer amaç "birim içi herkes kendi biriminin araçlarına müdahale edebilsin" ise doğru; ama "sadece bizzat zimmetli kişi düzenlesin" istiyorsan o 3. satır istenmeyen bir kapı açıyor olabilir.
        for k, val in clean_data.items():
            setattr(target, k, val)
        target.plate_norm = p_norm
        target.data_hash = new_hash
        db.commit()

        new_km = float(clean_data.get("km") or 0)
        if new_km > 0:
            record_daily_km_movement(db, clean_data["plate"], new_km, current_user["full_name"], baseline_km=old_km)

        push_notification(
            db, current_user["full_name"], role, "KM_GÜNCELLEME",
            f"{clean_data['plate']} Araç Kartı Güncellendi",
            f"Güncel KM: {clean_data['km']} | Durum: {clean_data['status']}",
            clean_data["plate"]
        )
        save_audit(db, current_user["full_name"], "ARAÇ_GÜNCELLENDİ", f"{clean_data['plate']} güncellendi.")
        return {"message": "Araç güncellendi.", "vehicle": vehicle_to_dict(target)}
    else:
        new_v = models.Vehicle(**clean_data, plate_norm=p_norm, data_hash=new_hash)
        db.add(new_v)
        db.commit()
        db.refresh(new_v)
        new_km = float(clean_data.get("km") or 0)
        if new_km > 0:
            record_daily_km_movement(db, clean_data["plate"], new_km, current_user["full_name"], baseline_km=new_km)
        save_audit(db, current_user["full_name"], "ARAÇ_EKLENDİ", f"{clean_data['plate']} eklendi.")
        return {"message": "Yeni araç eklendi.", "vehicle": vehicle_to_dict(new_v)}

@app.post("/api/vehicles/bulk-upsert")
def bulk_upsert_vehicles(data: BulkVehiclesRequest, current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    if current_user["role"] not in ("admin", "yetkili"):
        raise HTTPException(status_code=403, detail="Toplu yükleme yetkiniz yok!")

    added, updated, skipped = 0, 0, 0
    seen = set()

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

        existing = db.query(models.Vehicle).filter(models.Vehicle.plate_norm == p_norm).first()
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
                record_daily_km_movement(db, existing.plate, new_km, current_user["full_name"], baseline_km=old_km)
            updated += 1
        else:
            new_v = models.Vehicle(**clean_data, plate_norm=p_norm, data_hash=row_hash)
            db.add(new_v)
            new_km = float(clean_data.get("km") or 0)
            if new_km > 0:
                record_daily_km_movement(db, clean_data["plate"], new_km, current_user["full_name"], baseline_km=new_km)
            added += 1

    db.commit()
    push_notification(
        db, current_user["full_name"], current_user["role"], "TOPLU_AKTARIM",
        f"Toplu Araç Excel Aktarımı ({added} Yeni, {updated} Güncel)",
        f"Mükerrer olduğu için iptal edilen kayıt: {skipped}"
    )
    return {"added": added, "updated": updated, "skipped": skipped}

@app.delete("/api/vehicles/{vehicle_id}")
def delete_vehicle(
    vehicle_id: int,
    confirm_plate: str = "",
    reason: str = "",
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if current_user["role"] not in ("admin", "yetkili"):
        raise HTTPException(status_code=403, detail="Araç silme yetkiniz yok!")
    v = db.query(models.Vehicle).filter(models.Vehicle.id == vehicle_id).first()
    if not v:
        raise HTTPException(status_code=404, detail="Araç bulunamadı!")
    if normalize_plate(confirm_plate) != v.plate_norm:
        raise HTTPException(status_code=400, detail=f"Silmek için '{v.plate}' plakasını eksiksiz girmelisiniz!")

    plate = v.plate
    db.query(models.ModuleRecord).filter(models.ModuleRecord.plate == plate).delete()
    db.delete(v)
    db.commit()
    save_audit(db, current_user["full_name"], "ARAÇ_SİLİNDİ", f"{plate} silindi. Gerekçe: {reason}")
    return {"message": f"{plate} kalıcı olarak silindi."}

# --- 4. OPERASYONEL MODÜLLER (ARIZA, YAKIT, MUAYENE, KAZA VB.) ---
@app.get("/api/modules")
def get_all_module_records(current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(models.ModuleRecord).filter(models.ModuleRecord.tenant_id == getattr(current_user, "tenant_id", 1)).order_by(models.ModuleRecord.id.desc()).all()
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

@app.post("/api/modules/create")#Tekil Modül Kaydı Ekleme
def create_module_record(data: ModuleRecordRequest, current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    r_hash = compute_dict_hash({"mod": data.module_key, **data.record}, ignore_keys=["id"])
    if db.query(models.ModuleRecord).filter(models.ModuleRecord.row_hash == r_hash).first():
        raise HTTPException(status_code=400, detail="Bu kayıt birebir aynı bilgilerle zaten girilmiş! Çift kayıt engellendi.")

    plate = format_display_plate(data.record.get("Plaka", ""))
    new_rec = models.ModuleRecord(
        module_key=data.module_key,
        plate=plate,
        payload_json=json.dumps(data.record, ensure_ascii=False),
        row_hash=r_hash,
        created_by=current_user["full_name"],
        created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    )
    db.add(new_rec)

    # Arıza, Yakıt, Muayene veya Kullanım girildiğinde KM ve Durum Senkronizasyonu
    if plate:
        v = db.query(models.Vehicle).filter(models.Vehicle.plate_norm == normalize_plate(plate)).first()
        if v:
            old_km = float(v.km or 0)
            candidates = [
                data.record.get("İlk KM"), data.record.get("Son KM"),
                data.record.get("Arıza KM"), data.record.get("Çözüm KM"),
                data.record.get("Başlangıç KM"), data.record.get("Bitiş KM"), data.record.get("KM")
            ]
            for c_val in candidates:
                try:
                    num = float(c_val or 0)
                    if num > 0:
                        record_daily_km_movement(db, v.plate, num, current_user["full_name"], baseline_km=old_km)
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
        db, current_user["full_name"], current_user["role"], data.module_key.upper(),
        f"Yeni {data.module_key.upper()} Kaydı: {plate or 'Genel'}",
        f"{current_user['full_name']} tarafından {plate or 'sisteme'} yeni kayıt eklendi.",
        plate
    )
    return {"message": "Kayıt başarıyla eklendi ve bildirim oluşturuldu."}
#excel'den taşıma portu
@app.post("/api/modules/bulk-import")
def bulk_import_module(data: BulkModuleRequest, current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    if current_user["role"] not in ("admin", "yetkili"):
        raise HTTPException(status_code=403, detail="Toplu modül yükleme yetkiniz yok!")

    existing_hashes = {
        r[0] for r in db.query(models.ModuleRecord.row_hash)
        .filter(models.ModuleRecord.module_key == data.module_key).all()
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
        batch.append(models.ModuleRecord(
            module_key=data.module_key,
            plate=plate,
            payload_json=json.dumps(row, ensure_ascii=False),
            row_hash=r_hash,
            created_by=current_user["full_name"],
            created_at=now_s
        ))
        added += 1
    if batch:
        db.bulk_save_objects(batch)
        db.commit()
    push_notification(
        db, current_user["full_name"], current_user["role"], f"{data.module_key.upper()}_EXCEL",
        f"Toplu Excel Aktarımı ({data.module_key.upper()}): +{added} Kayıt",
        f"Mükerrer olduğu için iptal edilen satır: {skipped}"
    )
    return {"added": added, "skipped": skipped}

@app.delete("/api/modules/{record_id}")
def delete_module_record(record_id: int, current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    if current_user["role"] not in ("admin", "yetkili"):
        raise HTTPException(status_code=403, detail="Silme yetkiniz yok!")
    rec = db.query(models.ModuleRecord).filter(models.ModuleRecord.id == record_id).first()
    if rec:
        db.delete(rec)
        db.commit()
    return {"message": "Silindi."}

# --- 5. OKUNDU / OKUNMADI TİKLİ BİLDİRİM MERKEZİ ENDPOINTLERİ ---
@app.get("/api/notifications")
def get_notifications(current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    if current_user["role"] not in ("admin", "yetkili"):
        raise HTTPException(status_code=403, detail="Bildirim merkezini yalnızca Yetkili ve Admin görebilir!")
    rows = db.query(models.NotificationLog).filter(models.NotificationLog.tenant_id == current_user.get("tenant_id", 1)).order_by(models.NotificationLog.id.desc()).limit(200).all()
    return [
        {
            "id": r.id, "timestamp": r.timestamp, "actor_user": r.actor_user,
            "actor_role": r.actor_role, "category": r.category, "plate": r.plate,
            "title": r.title, "details": r.details, "is_read": r.is_read,
            "read_by": r.read_by, "read_at": r.read_at
        }
        for r in rows
    ]

@app.post("/api/notifications/{notif_id}/toggle-read")
def toggle_notification_read(notif_id: int, current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    if current_user["role"] not in ("admin", "yetkili"):
        raise HTTPException(status_code=403, detail="Bildirimleri okundu işaretleme yetkisi Yetkili ve Adminlere aittir!")
    n = db.query(models.NotificationLog).filter(models.NotificationLog.id == notif_id).first()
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
    db.query(models.NotificationLog).filter(models.NotificationLog.is_read == False).update(
        {"is_read": True, "read_by": current_user["full_name"], "read_at": now_s}
    )
    db.commit()
    return {"message": "Tüm bildirimler okundu olarak işaretlendi."}

@app.get("/api/logs/audit")
def get_audit_logs(current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    if current_user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Denetim izini yalnızca Admin görebilir!")
    return db.query(models.AuditLog).order_by(models.AuditLog.id.desc()).limit(250).all()

@app.post("/api/admin/backup-database")
def create_database_backup(current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    if current_user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Bu işlem sadece admin yetkisine sahip kullanıcılar içindir!")
    try:
        target = backup_database(BACKUP_DIR)
        save_audit(db=db, user=current_user["full_name"], action="VERİTABANI_YEDEĞİ", details=str(target))
        return {"message": "Veritabanı yedeği oluşturuldu.", "file": str(target)}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Yedek alınamadı: {exc}")

def send_email_otp(to_email: str, code: str):
    smtp_host = os.getenv("SMTP_HOST", "")
    smtp_port = int(os.getenv("SMTP_PORT", "587") or "587")
    smtp_user = os.getenv("SMTP_USER", "")
    smtp_password = os.getenv("SMTP_PASSWORD", "")
    smtp_sender = os.getenv("SMTP_FROM", smtp_user)
    if not smtp_host or not smtp_sender or not to_email:
        return False

    message = EmailMessage()
    message["Subject"] = "EcoFleet giriş doğrulama kodu"
    message["From"] = smtp_sender
    message["To"] = to_email
    message.set_content(f"Giriş doğrulama kodunuz: {code}\nKod 10 dakika geçerlidir.")

    with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
        server.ehlo()
        server.starttls()
        if smtp_user:
            server.login(smtp_user, smtp_password)
        server.send_message(message)
    return True

@app.post("/api/admin/restore-database")
def restore_database(data: RestoreDatabaseRequest, current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    if current_user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Yedek geri yükleme sadece adminedir!")

    backup_dir = Path(BACKUP_DIR).resolve()
    requested = (backup_dir / data.backup_file).resolve()
    if not str(requested).startswith(str(backup_dir)) or not requested.is_file():
        raise HTTPException(status_code=400, detail="Yedek dosyası bulunamadı veya klasör dışına erişim engellendi!")

    try:
        payload = json.loads(requested.read_text(encoding="utf-8"))
        if payload.get("format") != "ecofleet-json-backup":
            raise HTTPException(status_code=400, detail="Geçersiz EcoFleet yedek formatı!")

        tables = payload.get("tables", {})
        table_order = ["security_events", "login_challenges", "audit_logs", "notifications", "module_records", "daily_km_logs", "vehicles", "users", "tenants"]
        with engine.begin() as connection:
            from sqlalchemy import text
            for table_name in table_order:
                rows = tables.get(table_name, [])
                if not rows:
                    continue
                connection.execute(text(f'DELETE FROM {table_name}'))
                for row in rows:
                    columns = [k for k in row.keys()]
                    if not columns:
                        continue
                    column_sql = ', '.join(f'"{col}"' for col in columns)
                    value_sql = ', '.join(f':{col}' for col in columns)
                    connection.execute(text(f'INSERT INTO {table_name} ({column_sql}) VALUES ({value_sql})'), row)

        save_audit(db, current_user["full_name"], "VERİTABANI_GERİ_YÜKLENDİ", str(requested))
        return {"message": "Veritabanı yedeği geri yüklendi.", "file": str(requested)}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Yedek geri yükleme hatası: {exc}")
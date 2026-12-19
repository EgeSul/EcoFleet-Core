from core.clock import utcnow
import secrets
from datetime import datetime, timedelta

from loguru import logger

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import or_
from sqlalchemy.orm import Session

import models
from database import get_db
from services.tenant_service import TenantService
from core import config as app_config
from core.scope import TenantScope
from core.deps import create_user_session, get_current_user
from core import mailer
from core.helpers import enforce_user_seat, push_notification, revoke_user_sessions, save_audit
from core.throttle import login_limiter, reset_limiter
from core.schemas import (
    ChangePasswordRequest, InvitationAccept, LoginRequest, PasswordResetConfirm, PasswordResetRequest,
    RefreshRequest, RegisterRequest,
)
from core.security import (
    create_access_token, hash_password, hash_token, ph, validate_password_policy, verify_password,
)

router = APIRouter()

GENERIC_LOGIN_ERROR = "Kullanıcı adı veya şifre hatalı!"
THROTTLE_MESSAGE = "Çok fazla deneme yapıldı. Lütfen bir süre sonra tekrar deneyin."


def _rate_limited(limiter, key: str, window_seconds: int) -> HTTPException:
    """Hız sınırı aşıldığında 429 üretir; Retry-After ile istemciye ne kadar bekleyeceği söylenir.

    Yalnızca istemcinin kendi denemelerini sınırlayan limitlerde kullanılır (kimlik + IP).
    Hesap kilidinde kullanılmaz: kilit süresi bilgisi hesap varlığını açığa çıkarabilir.
    """
    return HTTPException(
        status_code=429,
        detail=THROTTLE_MESSAGE,
        headers={"Retry-After": str(limiter.retry_after(key, window_seconds))},
    )
GENERIC_RESET_MESSAGE = "Bu bilgilerle eşleşen bir hesap varsa, parola sıfırlama bağlantısı gönderildi."
DUMMY_HASH = ph.hash(secrets.token_urlsafe(16))  # kullanıcı yokken de aynı süre harcanır (zamanlama sızıntısı yok)


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _parse_locked_until(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def _register_failed_attempt(db: Session, user, client_ip: str, now: datetime) -> None:
    user.failed_login_attempts = (user.failed_login_attempts or 0) + 1
    minutes = None
    if user.failed_login_attempts >= app_config.ACCOUNT_LOCK_THRESHOLD:
        steps = user.failed_login_attempts - app_config.ACCOUNT_LOCK_THRESHOLD
        minutes = min(app_config.ACCOUNT_LOCK_MAX_MINUTES, 2 ** steps)
        user.locked_until = (now + timedelta(minutes=minutes)).isoformat()
    db.commit()
    save_audit(db, user.tenant_id, user.full_name, "BASARISIZ_GIRIS",
               f"'{user.username}' için hatalı parola (IP: {client_ip}).")
    if minutes is not None:
        save_audit(db, user.tenant_id, user.full_name, "HESAP_KILITLENDI",
                   f"'{user.username}' {minutes} dakika kilitlendi (IP: {client_ip}).")


# --- 1. GİRİŞ (KULLANICI ADI / E-POSTA / TELEFON), OTURUM & KAYIT BAŞVURU SİSTEMİ ---
@router.post("/api/auth/login")
def login(data: LoginRequest, request: Request, db: Session = Depends(get_db)):
    ident = data.identifier.strip()
    ident_low = ident.lower()
    client_ip = _client_ip(request)

    # Kimlik + IP başına hız sınırı: kimlik var olsun ya da olmasın aynı kurallar uygulanır
    login_key = f"login|{client_ip}|{ident_low}"
    if not login_limiter.hit(login_key, app_config.LOGIN_MAX_ATTEMPTS, app_config.LOGIN_WINDOW_SECONDS):
        raise _rate_limited(login_limiter, login_key, app_config.LOGIN_WINDOW_SECONDS)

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
        verify_password(data.password, DUMMY_HASH)  # zamanlama eşitleme
        logger.warning(f"Başarısız giriş: bilinmeyen kimlik (IP {client_ip})")
        raise HTTPException(status_code=401, detail=GENERIC_LOGIN_ERROR)

    now = utcnow()
    locked_until = _parse_locked_until(user.locked_until)
    if locked_until and locked_until > now:
        # Kilit süresinde parola doğrulanmaz; yanıt kilit durumunu da açığa çıkarmaz
        raise HTTPException(status_code=429, detail=THROTTLE_MESSAGE)

    if not verify_password(data.password, user.password_hash):
        _register_failed_attempt(db, user, client_ip, now)
        raise HTTPException(status_code=401, detail=GENERIC_LOGIN_ERROR)

    # Başarılı doğrulama: sayaçlar sıfırlanır
    if user.failed_login_attempts or user.locked_until:
        user.failed_login_attempts = 0
        user.locked_until = ""
        db.commit()
    login_limiter.reset(f"login|{client_ip}|{ident_low}")

    if ph.check_needs_rehash(user.password_hash):
        user.password_hash = hash_password(data.password)
        db.commit()

    # Reddedilen hesap pasif de olduğu için önce 'Rejected' kontrol edilir; yoksa yanlış mesaj gösterilir
    if user.approval_status == "Rejected":
        raise HTTPException(status_code=403, detail="Kayıt başvurunuz yetkili tarafından reddedilmiştir.")

    if user.approval_status == "Pending":
        raise HTTPException(
            status_code=403,
            detail="Hesabınız henüz Admin veya Yetkili tarafından onaylanmamıştır! Onaylandıktan sonra giriş yapabilirsiniz.",
        )
    if user.deactivated_at:
        raise HTTPException(status_code=403, detail="Hesabınız pasif durumdadır. Yönetici ile iletişime geçin.")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Hesabınız askıya alınmıştır. Yönetici ile iletişime geçin.")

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


@router.post("/api/auth/refresh")
def refresh_session(data: RefreshRequest, db: Session = Depends(get_db)):
    now = utcnow()
    token_hash = hash_token(data.refresh_token.strip())
    session = db.query(models.UserSession).filter(
        models.UserSession.refresh_token_hash == token_hash,
        models.UserSession.revoked_at.is_(None),
        models.UserSession.expires_at > now,
        models.UserSession.absolute_expires_at > now,
    ).first()
    if not session:
        # Daha önce döndürülmüş bir refresh token geri geldiyse: çalınma belirtisi, oturum tamamen kapatılır
        reused = db.query(models.UserSession).filter(
            models.UserSession.previous_refresh_hash == token_hash,
            models.UserSession.revoked_at.is_(None),
        ).first()
        if reused:
            reused.revoked_at = now
            owner = db.query(models.User).filter(models.User.id == reused.user_id).first()
            db.commit()
            save_audit(db, reused.tenant_id, owner.full_name if owner else "bilinmeyen", "YENIDEN_KULLANIM_TESPITI",
                       f"Oturum #{reused.id} eski yenileme anahtarıyla tekrar kullanıldı; oturum kapatıldı.")
            raise HTTPException(status_code=401, detail="Yenileme anahtarı yeniden kullanıldı; güvenlik nedeniyle oturum kapatıldı.")
        raise HTTPException(status_code=401, detail="Yenileme anahtarı geçersiz veya süresi dolmuş!")

    user = db.query(models.User).filter(
        models.User.id == session.user_id,
        models.User.tenant_id == session.tenant_id,
        models.User.is_active == True,
    ).first()
    if not user:
        raise HTTPException(status_code=403, detail="Hesabınız aktif değil!")
    tenant = db.query(models.Tenant).filter(models.Tenant.id == session.tenant_id).first()
    if not tenant or not tenant.is_active:
        raise HTTPException(status_code=403, detail="Kurum hesabınız aktif değil veya dondurulmuştur!")

    # Döndürme: eski hash yeniden kullanım tespiti için saklanır; mutlak ömür UZATILMAZ
    new_refresh = secrets.token_urlsafe(48)
    session.previous_refresh_hash = session.refresh_token_hash
    session.refresh_token_hash = hash_token(new_refresh)
    session.last_used_at = now
    session.expires_at = min(now + timedelta(hours=app_config.SESSION_IDLE_HOURS), session.absolute_expires_at)
    db.commit()

    new_access = create_access_token(user.id, user.tenant_id, session.id)
    return {
        "token": new_access,
        "access_token": new_access,
        "refresh_token": new_refresh,
    }


@router.post("/api/auth/logout")
def logout(current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    scope = TenantScope(db, current_user["tenant_id"])
    session = scope.query(models.UserSession).filter(
        models.UserSession.id == current_user["session_id"],
        models.UserSession.tenant_id == current_user["tenant_id"],
    ).first()
    if session and session.revoked_at is None:
        session.revoked_at = utcnow()
        db.commit()
    save_audit(db, current_user["tenant_id"], current_user["full_name"], "ÇIKIŞ_YAPILDI", "Oturum kapatıldı.")
    return {"message": "Oturumunuz güvenli şekilde kapatıldı."}


@router.post("/api/auth/logout-all")
def logout_all_devices(current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    scope = TenantScope(db, current_user["tenant_id"])
    now = utcnow()
    scope.query(models.UserSession).filter(
        models.UserSession.user_id == current_user["id"],
        models.UserSession.tenant_id == current_user["tenant_id"],
        models.UserSession.revoked_at.is_(None),
    ).update({"revoked_at": now})
    db.commit()
    save_audit(db, current_user["tenant_id"], current_user["full_name"], "TÜM_OTURUMLAR_KAPATILDI", "Tüm cihazlardan çıkış yapıldı.")
    return {"message": "Tüm cihazlardaki oturumlar sonlandırıldı."}


@router.post("/api/auth/change-password")
def change_password(
    data: ChangePasswordRequest,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope = TenantScope(db, current_user["tenant_id"])
    user = scope.query(models.User).filter(
        models.User.id == current_user["id"],
        models.User.tenant_id == current_user["tenant_id"],
    ).first()
    if not user or not verify_password(data.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="Mevcut şifreniz hatalı!")

    if verify_password(data.new_password, user.password_hash):
        raise HTTPException(status_code=400, detail="Yeni şifre mevcut şifrenizle aynı olamaz!")
    validate_password_policy(data.new_password, username=user.username, email=user.email or "")
    user.password_hash = hash_password(data.new_password)

    # Şifre değişince diğer tüm cihazların oturumunu kapat (aktif cihaz hariç)
    scope.query(models.UserSession).filter(
        models.UserSession.user_id == user.id,
        models.UserSession.tenant_id == user.tenant_id,
        models.UserSession.id != current_user["session_id"],
        models.UserSession.revoked_at.is_(None),
    ).update({"revoked_at": utcnow()})
    db.commit()

    save_audit(db, user.tenant_id, user.full_name, "ŞİFRE_DEĞİŞTİRİLDİ", "Kullanıcı şifresini güncelledi ve diğer oturumları kapattı.")
    return {"message": "Şifreniz güncellendi ve diğer cihazlardaki oturumlar kapatıldı."}


@router.post("/api/auth/register")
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
    scope = TenantScope(db, tenant_id)

    if not uname or not data.full_name.strip():
        raise HTTPException(status_code=400, detail="Ad soyad ve kullanıcı adı zorunludur!")
    validate_password_policy(data.password, username=uname, email=email or "")

    if scope.query(models.User).filter(
        models.User.tenant_id == tenant_id,
        models.User.username == uname,
    ).first():
        raise HTTPException(status_code=400, detail=f"'{uname}' kullanıcı adı bu kurumda zaten kayıtlı!")
    if email and scope.query(models.User).filter(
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


@router.post("/api/auth/invitations/accept")
def accept_invitation(data: InvitationAccept, db: Session = Depends(get_db)):
    now = utcnow()
    token_hash = hash_token(data.token.strip())
    invitation = db.query(models.UserInvitation).filter(
        models.UserInvitation.token_hash == token_hash,
        models.UserInvitation.used_at.is_(None),
        models.UserInvitation.expires_at > now,
    ).first()
    if not invitation:
        raise HTTPException(status_code=400, detail="Davet bağlantısı geçersiz, kullanılmış veya süresi dolmuş!")

    tenant = db.query(models.Tenant).filter(models.Tenant.id == invitation.tenant_id).first()
    if not tenant or not tenant.is_active or tenant.archived_at:
        raise HTTPException(status_code=403, detail="Bu kurum şu anda yeni kullanıcı kabul etmiyor!")

    uname = data.username.strip().lower()
    if not uname:
        raise HTTPException(status_code=400, detail="Kullanıcı adı zorunludur!")
    validate_password_policy(data.password, username=uname, email=invitation.email)

    scope = TenantScope(db, invitation.tenant_id)
    if scope.query(models.User).filter(models.User.username == uname).first():
        raise HTTPException(status_code=400, detail=f"'{uname}' kullanıcı adı bu kurumda zaten kayıtlı!")
    if scope.query(models.User).filter(models.User.email == invitation.email).first():
        raise HTTPException(status_code=400, detail="Bu e-posta adresi bu kurumda zaten kayıtlı!")
    enforce_user_seat(db, invitation.tenant_id)

    # Tek kullanımlık: koşullu güncelleme ile aynı davetin iki kez kabulü engellenir
    claimed = db.query(models.UserInvitation).filter(
        models.UserInvitation.id == invitation.id,
        models.UserInvitation.used_at.is_(None),
    ).update({"used_at": now}, synchronize_session=False)
    if claimed != 1:
        db.rollback()
        raise HTTPException(status_code=400, detail="Davet bağlantısı kullanılmış!")

    user = models.User(
        tenant_id=invitation.tenant_id,
        username=uname,
        email=invitation.email,
        phone=data.phone.strip(),
        password_hash=hash_password(data.password),
        full_name=invitation.full_name,
        role=invitation.role,
        unit=invitation.unit or "Merkez",
        title=invitation.title or "Saha Personeli",
        photo="",
        is_active=True,
        approval_status="Approved",
        approved_by=f"davet:{invitation.created_by}",
        created_at=now.strftime("%Y-%m-%d %H:%M:%S"),
    )
    db.add(user)
    db.commit()
    save_audit(db, invitation.tenant_id, user.full_name, "DAVET_KABUL_EDILDI", f"'{uname}' davet ile hesap oluşturdu.")
    return {"message": "Hesabınız oluşturuldu. Giriş yapabilirsiniz."}


@router.get("/api/auth/sessions")
def list_sessions(current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    """Kullanıcının kendi açık oturumları (cihaz bilgisi ve son kullanım)."""
    now = utcnow()
    rows = TenantScope(db, current_user["tenant_id"]).query(models.UserSession).filter(
        models.UserSession.user_id == current_user["id"],
        models.UserSession.revoked_at.is_(None),
        models.UserSession.expires_at > now,
        models.UserSession.absolute_expires_at > now,
    ).order_by(models.UserSession.last_used_at.desc()).all()
    return [
        {
            "id": row.id,
            "ip_address": row.ip_address,
            "user_agent": row.user_agent,
            "created_at": row.created_at.isoformat(),
            "last_used_at": row.last_used_at.isoformat(),
            "is_current": row.id == current_user["session_id"],
        }
        for row in rows
    ]


@router.delete("/api/auth/sessions/{session_id}")
def revoke_session(session_id: int, current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    """Yalnızca kendi oturumlarını kapatabilir; başkasının oturumu 404 döner."""
    session = TenantScope(db, current_user["tenant_id"]).query(models.UserSession).filter(
        models.UserSession.id == session_id,
        models.UserSession.user_id == current_user["id"],
        models.UserSession.revoked_at.is_(None),
    ).first()
    if not session:
        raise HTTPException(status_code=404, detail="Oturum bulunamadı!")
    session.revoked_at = utcnow()
    db.commit()
    save_audit(db, current_user["tenant_id"], current_user["full_name"], "OTURUM_KAPATILDI", f"Oturum #{session_id} kapatıldı.")
    return {"message": "Seçilen oturum kapatıldı."}


@router.post("/api/auth/password-reset/request")
def request_password_reset(data: PasswordResetRequest, request: Request, db: Session = Depends(get_db)):
    """Her durumda aynı yanıt döner; hesap var/yok bilgisi sızmaz."""
    ident_low = data.identifier.strip().lower()
    client_ip = _client_ip(request)
    reset_key = f"reset|{client_ip}|{ident_low}"
    if not reset_limiter.hit(reset_key, app_config.RESET_REQUEST_LIMIT, app_config.LOGIN_WINDOW_SECONDS):
        raise _rate_limited(reset_limiter, reset_key, app_config.LOGIN_WINDOW_SECONDS)

    raw_slug = TenantService.get_requested_slug(request, data.tenant_slug)
    query = db.query(models.User).filter(
        or_(models.User.username == ident_low, models.User.email == ident_low)
    )
    if raw_slug:
        tenant_row = TenantService.get_by_slug(db, raw_slug)
        user = query.filter(models.User.tenant_id == tenant_row.id).first() if tenant_row else None
    else:
        matches = query.limit(2).all()
        user = matches[0] if len(matches) == 1 else None

    if user and user.email and user.approval_status == "Approved" and user.is_active and not user.deactivated_at:
        tenant = db.query(models.Tenant).filter(models.Tenant.id == user.tenant_id).first()
        if tenant and tenant.is_active and not tenant.archived_at:
            now = utcnow()
            scope = TenantScope(db, user.tenant_id)
            # Önceki bekleyen bağlantılar geçersiz kılınır: aynı anda tek geçerli bağlantı
            scope.query(models.PasswordResetToken).filter(
                models.PasswordResetToken.user_id == user.id,
                models.PasswordResetToken.used_at.is_(None),
            ).update({"used_at": now}, synchronize_session=False)
            raw = secrets.token_urlsafe(32)
            token = models.PasswordResetToken(
                tenant_id=user.tenant_id,
                user_id=user.id,
                token_hash=hash_token(raw),
                created_at=now,
                expires_at=now + timedelta(minutes=app_config.RESET_TOKEN_MINUTES),
            )
            db.add(token)
            db.commit()
            link = f"{app_config.PUBLIC_URL}/?reset_token={raw}"
            if not mailer.send_password_reset(user.email, user.username, link):
                # Bağlantı kullanıcıya ulaşamadıysa kullanılamaz hale getirilir
                token.used_at = now
                db.commit()
            save_audit(db, user.tenant_id, user.full_name, "PAROLA_SIFIRLAMA_ISTENDI",
                       f"'{user.username}' için sıfırlama bağlantısı istendi (IP: {client_ip}).")
    return {"message": GENERIC_RESET_MESSAGE}


@router.post("/api/auth/password-reset/confirm")
def confirm_password_reset(data: PasswordResetConfirm, db: Session = Depends(get_db)):
    now = utcnow()
    invalid = "Sıfırlama bağlantısı geçersiz, kullanılmış veya süresi dolmuş!"
    row = db.query(models.PasswordResetToken).filter(
        models.PasswordResetToken.token_hash == hash_token(data.token.strip()),
        models.PasswordResetToken.used_at.is_(None),
        models.PasswordResetToken.expires_at > now,
    ).first()
    if not row:
        raise HTTPException(status_code=400, detail=invalid)

    user = db.query(models.User).filter(
        models.User.id == row.user_id,
        models.User.tenant_id == row.tenant_id,
    ).first()
    tenant = db.query(models.Tenant).filter(models.Tenant.id == row.tenant_id).first()
    if (not user or not tenant or not tenant.is_active or tenant.archived_at
            or user.deactivated_at or user.approval_status != "Approved"):
        raise HTTPException(status_code=400, detail=invalid)

    # Politika ihlali bağlantıyı tüketmez; kullanıcı düzeltip tekrar deneyebilir
    validate_password_policy(data.new_password, username=user.username, email=user.email or "")
    if verify_password(data.new_password, user.password_hash):
        raise HTTPException(status_code=400, detail="Yeni şifre eskisiyle aynı olamaz!")

    claimed = db.query(models.PasswordResetToken).filter(
        models.PasswordResetToken.id == row.id,
        models.PasswordResetToken.used_at.is_(None),
    ).update({"used_at": now}, synchronize_session=False)
    if claimed != 1:
        db.rollback()
        raise HTTPException(status_code=400, detail=invalid)

    user.password_hash = hash_password(data.new_password)
    user.failed_login_attempts = 0
    user.locked_until = ""
    revoke_user_sessions(db, user.tenant_id, user.id)
    db.commit()
    save_audit(db, user.tenant_id, user.full_name, "PAROLA_SIFIRLANDI",
               "Parola sıfırlama bağlantısıyla değiştirildi; tüm oturumlar kapatıldı.")
    return {"message": "Parolanız güncellendi. Yeni parolanızla giriş yapabilirsiniz."}

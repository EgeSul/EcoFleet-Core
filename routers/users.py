import secrets
from datetime import datetime, timedelta
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

import models
from database import get_db
from core.scope import TenantScope
from core.deps import get_current_user
from core.helpers import (
    ALLOWED_ROLES, enforce_user_seat, normalize_name, revoke_user_sessions, save_audit,
)
from core.schemas import InvitationCreate, UserApprovalAction, UserStatusAction
from core.security import hash_password, hash_token, validate_password_policy

router = APIRouter()


# --- 2. KULLANICI YÖNETİMİ (GİZLİLİK KORUMALI & İSİM DOĞRULAMALI ONAY/YETKİ) ---
@router.get("/api/users")
def list_users(current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    scope = TenantScope(db, current_user["tenant_id"])
    if current_user["role"] not in ("admin", "yetkili"):
        raise HTTPException(status_code=403, detail="Kullanıcı iletişim ve fotoğraf bilgilerini yalnızca Yetkili ve Admin görebilir!")

    users = (
        scope.query(models.User)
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


@router.post("/api/users/{user_id}/approve-or-role")
def approve_or_change_role(
    user_id: int,
    data: UserApprovalAction,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope = TenantScope(db, current_user["tenant_id"])
    if current_user["role"] not in ("admin", "yetkili"):
        raise HTTPException(status_code=403, detail="Yetki verme ve onaylama işlemi sadece Admin ve Yetkililere açıktır!")

    tenant_id = current_user["tenant_id"]
    target = scope.query(models.User).filter(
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
        other_active_admins = scope.query(models.User).filter(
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

    if target.deactivated_at:
        raise HTTPException(status_code=400, detail="Pasif hesap yeniden onaylanamaz; yeni bir davet gerekir.")
    if target.approval_status != "Approved":
        # Beklemedeki veya reddedilmiş hesap onaylanıyor: koltuk kotası kontrol edilir
        enforce_user_seat(db, tenant_id)
        target.is_active = True
    # Onaylı ve askıdaki hesabın rolü değişir ama askı durumu korunur
    target.role = data.target_role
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


@router.post("/api/users/create-direct")
def create_user_direct(
    payload: Dict[str, Any],
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    scope = TenantScope(db, current_user["tenant_id"])
    if current_user["role"] not in ("admin", "yetkili"):
        raise HTTPException(status_code=403, detail="Yetkiniz yok!")

    tenant_id = current_user["tenant_id"]
    full_name = str(payload.get("full_name", "")).strip()
    confirm_name = str(payload.get("confirm_full_name", "")).strip()
    if not full_name or normalize_name(full_name) != normalize_name(confirm_name):
        raise HTTPException(status_code=400, detail="Güvenlik için personelin Ad Soyad bilgisini doğrulama kutusuna birebir aynı yazmalısınız!")

    uname = str(payload.get("username", "")).strip().lower()
    existing_user = scope.query(models.User).filter(
        models.User.tenant_id == tenant_id,
        models.User.username == uname,
    ).first()
    if not uname or existing_user:
        raise HTTPException(status_code=400, detail="Kullanıcı adı boş veya bu kurumda zaten kayıtlı!")

    email = str(payload.get("email", "")).strip().lower() or None
    if email and scope.query(models.User).filter(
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
    enforce_user_seat(db, tenant_id)
    db.add(u)
    db.commit()
    save_audit(db, tenant_id, current_user["full_name"], "DOĞRUDAN_HESAP_AÇILDI", f"{full_name} ({role}) hesabı oluşturuldu.")
    return {"message": f"{full_name} hesabı aktif olarak oluşturuldu."}


def _other_active_admins(scope: TenantScope, target_id: int) -> int:
    return scope.query(models.User).filter(
        models.User.id != target_id,
        models.User.role == "admin",
        models.User.is_active == True,
        models.User.approval_status == "Approved",
    ).count()


# --- KULLANICI YAŞAM DÖNGÜSÜ: askıya alma, etkinleştirme, pasifleştirme ---
@router.post("/api/users/{user_id}/status")
def change_user_status(
    user_id: int,
    data: UserStatusAction,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user["role"] not in ("admin", "yetkili"):
        raise HTTPException(status_code=403, detail="Kullanıcı durumunu yalnızca Admin ve Yetkili değiştirebilir!")

    tenant_id = current_user["tenant_id"]
    scope = TenantScope(db, tenant_id)
    target = scope.query(models.User).filter(models.User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Kullanıcı bulunamadı!")
    if normalize_name(data.confirm_full_name) != normalize_name(target.full_name):
        raise HTTPException(
            status_code=400,
            detail=f"Güvenlik doğrulaması başarısız! İşlemi onaylamak için '{target.full_name}' adını eksiksiz yazmalısınız.",
        )
    if target.role == "admin" and current_user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Admin hesaplarını yalnızca bir Admin yönetebilir!")
    if target.id == current_user["id"] and data.action != "reactivate":
        raise HTTPException(status_code=400, detail="Kendi hesabınızı askıya alamaz veya pasifleştiremezsiniz.")

    if data.action in ("suspend", "deactivate"):
        if target.approval_status != "Approved" or target.deactivated_at or not target.is_active:
            raise HTTPException(status_code=400, detail="Yalnızca aktif kullanıcılar askıya alınabilir veya pasifleştirilebilir.")
        if target.role == "admin" and _other_active_admins(scope, target.id) == 0:
            raise HTTPException(status_code=400, detail="Kurumda en az bir aktif Admin kalmalıdır!")
        target.is_active = False
        if data.action == "deactivate":
            target.deactivated_at = datetime.utcnow()
        new_status = "pasif" if data.action == "deactivate" else "askıda"
        revoke_user_sessions(db, tenant_id, target.id)
    else:
        if target.deactivated_at:
            raise HTTPException(status_code=400, detail="Pasif kullanıcı yeniden etkinleştirilemez; yeni bir davet gerekir.")
        if target.approval_status != "Approved" or target.is_active:
            raise HTTPException(status_code=400, detail="Yalnızca askıdaki kullanıcılar etkinleştirilebilir.")
        target.is_active = True
        new_status = "aktif"

    db.commit()
    save_audit(db, tenant_id, current_user["full_name"], "KULLANICI_DURUMU", f"{target.full_name}: {data.action} -> {new_status}")
    return {"message": f"{target.full_name} hesabı: {new_status}.", "status": new_status}


# --- KULLANICI DAVETİ: token yalnızca bir kez gösterilir, veritabanında hash olarak tutulur ---
@router.post("/api/users/invitations")
def create_invitation(
    data: InvitationCreate,
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user["role"] not in ("admin", "yetkili"):
        raise HTTPException(status_code=403, detail="Davet yalnızca Admin ve Yetkili tarafından oluşturulabilir!")
    if data.role == "admin" and current_user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Admin rolünde davet yalnızca bir Admin tarafından oluşturulabilir!")

    tenant_id = current_user["tenant_id"]
    scope = TenantScope(db, tenant_id)
    email = data.email.strip().lower()
    if "@" not in email or not data.full_name.strip():
        raise HTTPException(status_code=400, detail="Geçerli bir e-posta adresi ve ad soyad zorunludur!")
    if scope.query(models.User).filter(models.User.email == email).first():
        raise HTTPException(status_code=400, detail="Bu e-posta adresi bu kurumda zaten kayıtlı!")
    enforce_user_seat(db, tenant_id)

    token = secrets.token_urlsafe(32)
    now = datetime.utcnow()
    expires = now + timedelta(hours=72)
    db.add(models.UserInvitation(
        tenant_id=tenant_id,
        email=email,
        full_name=data.full_name.strip(),
        role=data.role,
        unit=data.unit.strip() or "Merkez",
        title=data.title.strip() or "Saha Personeli",
        token_hash=hash_token(token),
        created_by=current_user["full_name"],
        created_at=now,
        expires_at=expires,
    ))
    db.commit()
    save_audit(db, tenant_id, current_user["full_name"], "DAVET_OLUSTURULDU", f"{email} ({data.role}) için davet oluşturuldu.")
    return {
        "message": "Davet oluşturuldu. Bağlantı yalnızca bu yanıtta gösterilir ve 72 saat geçerlidir.",
        "invite_token": token,
        "expires_at": expires.isoformat(),
    }

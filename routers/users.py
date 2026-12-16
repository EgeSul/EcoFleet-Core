from datetime import datetime
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

import models
from database import get_db
from core.scope import TenantScope
from core.deps import get_current_user
from core.helpers import ALLOWED_ROLES, normalize_name, save_audit
from core.schemas import UserApprovalAction
from core.security import hash_password, validate_password_policy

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
    db.add(u)
    db.commit()
    save_audit(db, tenant_id, current_user["full_name"], "DOĞRUDAN_HESAP_AÇILDI", f"{full_name} ({role}) hesabı oluşturuldu.")
    return {"message": f"{full_name} hesabı aktif olarak oluşturuldu."}

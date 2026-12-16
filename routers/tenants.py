from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session
import hmac

import models
from database import get_db
from services.tenant_service import TenantService
from core.deps import get_current_user
from core.scope import TenantScope
from core.helpers import save_audit
from core.schemas import TenantOnboardRequest
from core.security import hash_password, validate_password_policy
from core.config import PLATFORM_ADMIN_KEY

router = APIRouter()


# --- 6. KURUM YÖNETİMİ (ONBOARDING & SUBDOMAIN ÇÖZÜMLEME) ---
@router.post("/api/tenants/onboard")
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


@router.get("/api/tenants/resolve/{slug}")
def resolve_tenant_public(slug: str, db: Session = Depends(get_db)):
    tenant = TenantService.get_by_slug(db, slug)
    if not tenant or not tenant.is_active:
        raise HTTPException(status_code=404, detail="Aktif kurum bulunamadı!")
    return {"name": tenant.name, "slug": tenant.slug, "plan": tenant.plan}


@router.get("/api/tenants/current")
def get_current_tenant(current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    scope = TenantScope(db, current_user["tenant_id"])
    tenant = scope.tenant()
    if not tenant:
        raise HTTPException(status_code=404, detail="Kurum bulunamadı!")
    return {
        "id": tenant.id,
        "name": tenant.name,
        "slug": tenant.slug,
        "plan": tenant.plan,
        "is_active": tenant.is_active,
    }

from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from services.tenant_service import TenantService
from core.permissions import (
    TENANT_READ, require_permission,
)
from core.scope import TenantScope
from core.helpers import save_audit
from core.schemas import TenantOnboardRequest
from core.security import hash_password, require_platform_key, validate_password_policy

router = APIRouter()


# --- 6. KURUM YÖNETİMİ (ONBOARDING & SUBDOMAIN ÇÖZÜMLEME) ---
@router.post("/api/tenants/onboard")
def onboard_tenant(
    data: TenantOnboardRequest,
    x_platform_key: Optional[str] = Header(None, alias="X-Platform-Key"),
    db: Session = Depends(get_db),
):
    # Kurum açma yalnızca platform yöneticisine aittir (anahtar yoksa uç nokta kapalıdır)
    require_platform_key(x_platform_key)

    validate_password_policy(data.admin_password, username=data.admin_username, email=data.admin_email)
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
        raise HTTPException(status_code=400, detail=str(exc)) from exc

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
def get_current_tenant(current_user: dict = Depends(require_permission(TENANT_READ)), db: Session = Depends(get_db)):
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

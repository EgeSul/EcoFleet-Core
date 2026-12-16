import re
from datetime import datetime, timezone
from typing import Callable, Optional, Tuple

from fastapi import Request
from sqlalchemy.orm import Session
import models

SLUG_PATTERN = re.compile(r"^[a-z0-9](?:[a-z0-9-]{1,38}[a-z0-9])?$")
RESERVED_SLUGS = {"www", "api", "admin", "app", "mail", "static", "cdn", "auth", "status", "support"}


class TenantService:
    @staticmethod
    def normalize_slug(raw_slug: str) -> str:
        return str(raw_slug or "").strip().lower()

    @staticmethod
    def validate_slug(slug: str) -> str:
        clean = TenantService.normalize_slug(slug)
        if not SLUG_PATTERN.match(clean):
            raise ValueError("Kurum kodu (slug) 3-40 karakter olmalı; yalnızca küçük harf, rakam ve '-' içermelidir!")
        if clean in RESERVED_SLUGS:
            raise ValueError(f"'{clean}' sistem tarafından ayrılmış bir kurum kodudur!")
        return clean

    @staticmethod
    def extract_subdomain(host_header: str) -> Optional[str]:
        host = (host_header or "").split(":")[0].strip().lower()
        if not host or host in ("localhost", "testserver"):
            return None
        parts = [p for p in host.split(".") if p]
        if all(p.isdigit() for p in parts):
            return None
        if len(parts) == 2 and parts[1] == "localhost":
            sub = parts[0]
        elif len(parts) >= 3:
            sub = parts[0]
        else:
            return None
        return None if sub in RESERVED_SLUGS else sub

    @staticmethod
    def get_requested_slug(request: Request, explicit_slug: Optional[str] = None) -> Optional[str]:
        if explicit_slug and explicit_slug.strip():
            return TenantService.normalize_slug(explicit_slug)
        header_slug = request.headers.get("x-tenant-slug")
        if header_slug and header_slug.strip():
            return TenantService.normalize_slug(header_slug)
        return TenantService.extract_subdomain(request.headers.get("host", ""))

    @staticmethod
    def get_by_slug(db: Session, slug: str) -> Optional[models.Tenant]:
        return db.query(models.Tenant).filter(models.Tenant.slug == TenantService.normalize_slug(slug)).first()

    @staticmethod
    def onboard_tenant(
        db: Session,
        company_name: str,
        slug: str,
        admin_username: str,
        admin_email: str,
        admin_phone: str,
        admin_password: str,
        admin_full_name: str,
        hash_password_fn: Callable[[str], str],
        plan: str = "demo",
    ) -> Tuple[models.Tenant, models.User]:
        clean_name = company_name.strip()
        if len(clean_name) < 2:
            raise ValueError("Kurum adı en az 2 karakter olmalıdır!")

        clean_slug = TenantService.validate_slug(slug)
        if TenantService.get_by_slug(db, clean_slug):
            raise ValueError(f"'{clean_slug}' kurum kodu zaten kullanımda!")

        uname = admin_username.strip().lower()
        email = admin_email.strip().lower() or None
        full_name = admin_full_name.strip()
        if not uname or not full_name:
            raise ValueError("Yönetici kullanıcı adı ve ad soyad zorunludur!")

        now = datetime.now(timezone.utc).replace(tzinfo=None)
        try:
            tenant = models.Tenant(
                name=clean_name,
                slug=clean_slug,
                plan=plan,
                is_active=True,
                created_at=now,
            )
            db.add(tenant)
            db.flush()  # tenant.id üretilir, hata olursa commit edilmeden geri alınır

            admin_user = models.User(
                tenant_id=tenant.id,
                username=uname,
                email=email,
                phone=admin_phone.strip(),
                password_hash=hash_password_fn(admin_password),
                full_name=full_name,
                role="admin",
                unit="Merkez",
                title="Kurum Sahibi",
                photo="",
                is_active=True,
                approval_status="Approved",
                approved_by="onboarding",
                created_at=now.strftime("%Y-%m-%d %H:%M:%S"),
            )
            db.add(admin_user)
            db.commit()
            db.refresh(tenant)
            db.refresh(admin_user)
            return tenant, admin_user
        except Exception:
            db.rollback()
            raise
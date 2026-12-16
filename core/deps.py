import secrets
from datetime import datetime, timedelta
from typing import Any, Dict, Optional

from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session

import models
from database import get_db
from core.config import REFRESH_TOKEN_EXPIRE_DAYS
from services.tenant_service import TenantService
from core.security import hash_token, verify_access_token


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


def get_current_user(
    request: Request,
    authorization: Optional[str] = Header(None),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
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

    # İstek belirli bir kurum adresine (subdomain veya x-tenant-slug) geliyorsa, token'daki kurumla aynı olmalı
    requested_slug = TenantService.get_requested_slug(request)
    if requested_slug and requested_slug != tenant.slug:
        raise HTTPException(status_code=403, detail="Bu oturum istenen kuruma ait değil!")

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

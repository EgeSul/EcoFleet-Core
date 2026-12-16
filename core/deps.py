import secrets
from datetime import datetime, timedelta
from typing import Any, Dict, Optional

from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session

import models
from database import get_db
from core import config as app_config
from core.scope import TenantScope
from services.tenant_service import TenantService
from core.security import hash_token, verify_access_token


def _enforce_session_limit(db: Session, user: models.User, now: datetime) -> None:
    """Eşzamanlı oturum sınırı: yeni oturum açılmadan önce en eski geçerli oturumlar kapatılır."""
    active = (
        TenantScope(db, user.tenant_id).query(models.UserSession)
        .filter(
            models.UserSession.user_id == user.id,
            models.UserSession.revoked_at.is_(None),
            models.UserSession.expires_at > now,
            models.UserSession.absolute_expires_at > now,
        )
        .order_by(models.UserSession.created_at.asc(), models.UserSession.id.asc())
        .all()
    )
    excess = len(active) - (app_config.MAX_ACTIVE_SESSIONS - 1)
    for old in active[:max(0, excess)]:
        old.revoked_at = now


def create_user_session(db: Session, user: models.User, request: Request):
    raw_refresh = secrets.token_urlsafe(48)
    now = datetime.utcnow()
    _enforce_session_limit(db, user, now)
    session = models.UserSession(
        tenant_id=user.tenant_id,
        user_id=user.id,
        refresh_token_hash=hash_token(raw_refresh),
        ip_address=request.client.host if request.client else "",
        user_agent=(request.headers.get("user-agent") or "")[:250],
        created_at=now,
        last_used_at=now,
        expires_at=now + timedelta(hours=app_config.SESSION_IDLE_HOURS),
        absolute_expires_at=now + timedelta(days=app_config.SESSION_ABSOLUTE_DAYS),
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return session, raw_refresh


def touch_session(db: Session, session: models.UserSession, now: datetime) -> None:
    """Etkinlik kaydı: hareketsizlik süresini uzatır; yazmalar en fazla SESSION_TOUCH_SECONDS aralıkla yapılır."""
    if (now - session.last_used_at).total_seconds() < app_config.SESSION_TOUCH_SECONDS:
        return
    session.last_used_at = now
    session.expires_at = min(now + timedelta(hours=app_config.SESSION_IDLE_HOURS), session.absolute_expires_at)
    db.commit()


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
        models.UserSession.absolute_expires_at > datetime.utcnow(),
    ).first()
    if not session:
        raise HTTPException(status_code=401, detail="Oturum sonlandırılmış!")
    touch_session(db, session, datetime.utcnow())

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

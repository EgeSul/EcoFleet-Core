from datetime import datetime

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

import models
from database import get_db
from core.helpers import paginate
from core.scope import TenantScope
from core.permissions import (
    NOTIFICATION_MANAGE, NOTIFICATION_READ, require_permission,
)

router = APIRouter()


# --- 5. OKUNDU / OKUNMADI TİKLİ BİLDİRİM MERKEZİ ENDPOINTLERİ ---
@router.get("/api/notifications")
def get_notifications(
    response: Response,
    limit: Optional[int] = Query(None, ge=1, le=5000),
    offset: int = Query(0, ge=0),
    current_user: dict = Depends(require_permission(NOTIFICATION_READ)),
    db: Session = Depends(get_db),
):
    scope = TenantScope(db, current_user["tenant_id"])
    query = scope.query(models.NotificationLog).order_by(models.NotificationLog.id.desc())
    rows = paginate(query, response, limit, offset, default_limit=200)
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


@router.post("/api/notifications/{notif_id}/toggle-read")
def toggle_notification_read(notif_id: int, current_user: dict = Depends(require_permission(NOTIFICATION_MANAGE)), db: Session = Depends(get_db)):
    scope = TenantScope(db, current_user["tenant_id"])
    n = scope.query(models.NotificationLog).filter(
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


@router.post("/api/notifications/mark-all-read")
def mark_all_notifications_read(current_user: dict = Depends(require_permission(NOTIFICATION_MANAGE)), db: Session = Depends(get_db)):
    scope = TenantScope(db, current_user["tenant_id"])
    now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    scope.query(models.NotificationLog).filter(
        models.NotificationLog.tenant_id == current_user["tenant_id"],
        models.NotificationLog.is_read == False,
    ).update({"is_read": True, "read_by": current_user["full_name"], "read_at": now_s})
    db.commit()
    return {"message": "Tüm bildirimler okundu olarak işaretlendi."}

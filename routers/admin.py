from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

import models
from database import DATABASE_URL, get_db
from core.backup import write_backup
from services.backup_service import TenantBackupService
from core.config import BACKUP_DIR, OFFSITE_DIR
from core.scope import TenantScope
from core.permissions import (
    AUDIT_READ, BACKUP_CREATE, BACKUP_EXPORT, BACKUP_RESTORE, require_permission,
)
from core.helpers import paginate, save_audit
from core.schemas import TenantRestoreRequest

router = APIRouter()


@router.get("/api/logs/audit")
def get_audit_logs(
    response: Response,
    limit: Optional[int] = Query(None, ge=1, le=5000),
    offset: int = Query(0, ge=0),
    current_user: dict = Depends(require_permission(AUDIT_READ)),
    db: Session = Depends(get_db),
):
    scope = TenantScope(db, current_user["tenant_id"])
    query = scope.query(models.AuditLog).order_by(models.AuditLog.id.desc())
    return paginate(query, response, limit, offset, default_limit=250)


@router.post("/api/admin/backup-database")
def create_database_backup(
    current_user: dict = Depends(require_permission(BACKUP_CREATE)),
    db: Session = Depends(get_db),
):
    try:
        manifest = write_backup(DATABASE_URL, BACKUP_DIR, OFFSITE_DIR)
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=f"Yedek alınamadı: {exc}") from exc
    save_audit(db, current_user["tenant_id"], current_user["full_name"], "VERİTABANI_YEDEĞİ", manifest["file"])
    return {"message": "Şifreli veritabanı yedeği oluşturuldu.", "file": manifest["file"],
            "offsite": manifest["offsite"]["status"]}

@router.get("/api/tenant/backup")
def export_tenant_backup(
    current_user: dict = Depends(require_permission(BACKUP_EXPORT)),
    db: Session = Depends(get_db),
):
    service = TenantBackupService(db=db, tenant_id=current_user["tenant_id"])
    backup_payload = service.export_backup()
    save_audit(
        db,
        current_user["tenant_id"],
        current_user["full_name"],
        "KURUM_YEDEĞİ_ALINDI",
        f"Yedek dışa aktarıldı: {backup_payload['counts']}",
    )
    return backup_payload


@router.post("/api/tenant/restore")
def restore_tenant_backup(
    payload: TenantRestoreRequest,
    current_user: dict = Depends(require_permission(BACKUP_RESTORE)),
    db: Session = Depends(get_db),
):
    if not payload.confirm: 
        raise HTTPException(
            status_code=400,
            detail="Geri yükleme mevcut kurum verilerinin üzerine yazar; devam etmek için confirm=true gönderilmelidir!",
        )

    service = TenantBackupService(db=db, tenant_id=current_user["tenant_id"])
    try:
        counts = service.restore_backup(
            checksum=payload.checksum,
            data=payload.data,
            snapshot_dir=BACKUP_DIR,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    save_audit(
        db,
        current_user["tenant_id"],
        current_user["full_name"],
        "KURUM_YEDEĞİ_GERİ_YÜKLENDİ",
        f"Geri yüklenen kayıtlar: {counts}",
    )
    return {"message": "Kurum yedeği başarıyla geri yüklendi.", "restored": counts}

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

import models
from database import backup_database, get_db
from services.backup_service import TenantBackupService
from core.config import BACKUP_DIR
from core.scope import TenantScope
from core.permissions import (
    AUDIT_READ, BACKUP_CREATE, BACKUP_EXPORT, BACKUP_RESTORE, require_permission,
)
from core.helpers import save_audit
from core.schemas import TenantRestoreRequest

router = APIRouter()


@router.get("/api/logs/audit")
def get_audit_logs(current_user: dict = Depends(require_permission(AUDIT_READ)), db: Session = Depends(get_db)):
    scope = TenantScope(db, current_user["tenant_id"])
    return (
        scope.query(models.AuditLog)
        .filter(models.AuditLog.tenant_id == current_user["tenant_id"])
        .order_by(models.AuditLog.id.desc())
        .limit(250)
        .all()
    )


@router.post("/api/admin/backup-database")
def create_database_backup(current_user: dict = Depends(require_permission(BACKUP_CREATE)), db: Session = Depends(get_db)):
    try:
        target = backup_database(BACKUP_DIR)
        save_audit(db, current_user["tenant_id"], current_user["full_name"], "VERİTABANI_YEDEĞİ", str(target))
        return {"message": "Veritabanı yedeği oluşturuldu.", "file": str(target)}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Yedek alınamadı: {exc}")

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
        raise HTTPException(status_code=400, detail=str(exc))

    save_audit(
        db,
        current_user["tenant_id"],
        current_user["full_name"],
        "KURUM_YEDEĞİ_GERİ_YÜKLENDİ",
        f"Geri yüklenen kayıtlar: {counts}",
    )
    return {"message": "Kurum yedeği başarıyla geri yüklendi.", "restored": counts}

import os
from pathlib import Path
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session

import models
from database import get_db
from core import config as app_config
from core.backup import write_encrypted_json
from core.schemas import PurgeRequest
from core.security import require_platform_key

# Arşiv dosyasına hiçbir zaman yazılmayacak gizli sütunlar
SECRET_COLUMNS = {"password_hash", "verification_code", "refresh_token_hash", "token_hash"}

router = APIRouter()


def _status(tenant) -> str:
    if tenant.archived_at:
        return "arşivlendi"
    if not tenant.is_active:
        return "askıda"
    return "aktif"


def _tenant_or_404(db: Session, tenant_id: int):
    tenant = db.query(models.Tenant).filter(models.Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Kurum bulunamadı!")
    return tenant


def _platform_audit(db: Session, action: str, tenant_id: int, details: str) -> None:
    db.add(models.PlatformAuditLog(
        timestamp=datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"),
        action=action,
        target_tenant_id=tenant_id,
        details=details,
    ))
    db.commit()


def _export_tenant_archive(db: Session, tenant) -> str:
    """Kalıcı silmeden önce kurumun tüm kiracıya bağlı verisini JSON arşivine yazar."""
    tables = {}
    for table in models.Base.metadata.sorted_tables:
        if "tenant_id" not in table.c.keys():
            continue
        rows = db.execute(table.select().where(table.c.tenant_id == tenant.id)).mappings().all()
        tables[table.name] = [
            {k: v for k, v in dict(row).items() if k not in SECRET_COLUMNS} for row in rows
        ]
    payload = {
        "format": "ecofleet-tenant-archive",
        "schema_version": 1,
        "exported_at": datetime.utcnow().isoformat(),
        "tenant": {
            "id": tenant.id,
            "name": tenant.name,
            "slug": tenant.slug,
            "plan": tenant.plan,
            "archived_at": tenant.archived_at.isoformat() if tenant.archived_at else None,
        },
        "tables": tables,
    }
    directory = os.path.join(app_config.BACKUP_DIR, "archives")
    os.makedirs(directory, exist_ok=True)
    stamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    path = os.path.join(directory, f"tenant_{tenant.id}_{tenant.slug}_{stamp}.json.enc")
    write_encrypted_json(Path(path), payload)  # şifreli: kişisel veri düz metin saklanmaz
    return path


def _purge_tenant_rows(db: Session, tenant_id: int) -> dict:
    """Çocuk tablolardan başlayarak (bağımlılık sırasının tersi) kurumun tüm satırlarını siler."""
    counts = {}
    for table in reversed(models.Base.metadata.sorted_tables):
        if table.name == "tenants" or "tenant_id" not in table.c.keys():
            continue
        result = db.execute(table.delete().where(table.c.tenant_id == tenant_id))
        counts[table.name] = result.rowcount
    tenants = models.Tenant.__table__
    db.execute(tenants.delete().where(tenants.c.id == tenant_id))
    return counts


@router.get("/api/platform/tenants")
def list_tenants(x_platform_key: Optional[str] = Header(None, alias="X-Platform-Key"), db: Session = Depends(get_db)):
    require_platform_key(x_platform_key)
    return [
        {
            "id": t.id,
            "name": t.name,
            "slug": t.slug,
            "plan": t.plan,
            "status": _status(t),
            "archived_at": t.archived_at.isoformat() if t.archived_at else None,
        }
        for t in db.query(models.Tenant).order_by(models.Tenant.id).all()
    ]


@router.post("/api/platform/tenants/{tenant_id}/suspend")
def suspend_tenant(tenant_id: int, x_platform_key: Optional[str] = Header(None, alias="X-Platform-Key"), db: Session = Depends(get_db)):
    require_platform_key(x_platform_key)
    tenant = _tenant_or_404(db, tenant_id)
    if tenant.archived_at:
        raise HTTPException(status_code=400, detail="Arşivlenmiş kurum askıya alınamaz.")
    if not tenant.is_active:
        raise HTTPException(status_code=400, detail="Kurum zaten askıda.")
    tenant.is_active = False
    db.commit()
    _platform_audit(db, "KURUM_ASKIYA_ALINDI", tenant.id, f"{tenant.slug} askıya alındı.")
    return {"message": "Kurum askıya alındı.", "status": _status(tenant)}


@router.post("/api/platform/tenants/{tenant_id}/reactivate")
def reactivate_tenant(tenant_id: int, x_platform_key: Optional[str] = Header(None, alias="X-Platform-Key"), db: Session = Depends(get_db)):
    require_platform_key(x_platform_key)
    tenant = _tenant_or_404(db, tenant_id)
    if tenant.archived_at:
        raise HTTPException(status_code=400, detail="Arşivlenmiş kurum yeniden etkinleştirilemez.")
    if tenant.is_active:
        raise HTTPException(status_code=400, detail="Kurum zaten aktif.")
    tenant.is_active = True
    db.commit()
    _platform_audit(db, "KURUM_ETKINLESTIRILDI", tenant.id, f"{tenant.slug} yeniden etkinleştirildi.")
    return {"message": "Kurum yeniden etkinleştirildi.", "status": _status(tenant)}


@router.post("/api/platform/tenants/{tenant_id}/archive")
def archive_tenant(tenant_id: int, x_platform_key: Optional[str] = Header(None, alias="X-Platform-Key"), db: Session = Depends(get_db)):
    require_platform_key(x_platform_key)
    tenant = _tenant_or_404(db, tenant_id)
    if tenant.archived_at:
        raise HTTPException(status_code=400, detail="Kurum zaten arşivlenmiş.")
    tenant.is_active = False
    tenant.archived_at = datetime.utcnow()
    db.commit()
    _platform_audit(db, "KURUM_ARSIVLENDI", tenant.id, f"{tenant.slug} arşivlendi.")
    return {"message": "Kurum arşivlendi. Kalıcı silme için bekleme süresi başlamıştır.", "status": _status(tenant)}


@router.post("/api/platform/tenants/{tenant_id}/purge")
def purge_tenant(
    tenant_id: int,
    data: PurgeRequest,
    x_platform_key: Optional[str] = Header(None, alias="X-Platform-Key"),
    db: Session = Depends(get_db),
):
    require_platform_key(x_platform_key)
    tenant = _tenant_or_404(db, tenant_id)
    if not tenant.archived_at:
        raise HTTPException(status_code=400, detail="Kalıcı silme için önce kurum arşivlenmelidir.")
    now = datetime.utcnow()
    eligible_at = tenant.archived_at + timedelta(days=app_config.PURGE_RETENTION_DAYS)
    if now < eligible_at:
        remaining = (eligible_at - now).days + 1
        raise HTTPException(status_code=400, detail=f"Bekleme süresi dolmadı; {remaining} gün sonra silinebilir.")
    if data.confirm_slug.strip().lower() != tenant.slug:
        raise HTTPException(status_code=400, detail="Onay kodu kurum kodu ile eşleşmiyor.")

    # Önce arşiv yazılır; arşiv yazılamazsa veri silinmez. Silmeden sonra ORM nesnesine erişilmez.
    slug = tenant.slug
    archive_path = _export_tenant_archive(db, tenant)
    try:
        deleted = _purge_tenant_rows(db, tenant.id)
        db.commit()
    except Exception:
        db.rollback()
        raise
    _platform_audit(db, "KURUM_KALICI_SILINDI", tenant_id, f"{slug} kalıcı olarak silindi. Arşiv: {archive_path}")
    return {"message": "Kurum kalıcı olarak silindi.", "archive_file": archive_path, "deleted_rows": deleted}

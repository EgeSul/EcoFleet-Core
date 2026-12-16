from pathlib import Path

from core.backup import write_encrypted_json
import hashlib
import hmac
import json
import os
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session
import models


class TenantBackupService:
    def __init__(self, db: Session, tenant_id: int):
        if not tenant_id:
            raise ValueError("Tenant ID zorunludur")
        self.db = db
        self.tenant_id = tenant_id

    @staticmethod
    def _serialize_row(obj: Any) -> Dict[str, Any]:
        return {
            col.name: getattr(obj, col.name)
            for col in obj.__table__.columns
            if col.name not in ("id", "tenant_id")
        }

    @staticmethod
    def _compute_checksum(data: Dict[str, Any]) -> str:
        raw = json.dumps(data, sort_keys=True, ensure_ascii=False).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    def export_backup(self) -> Dict[str, Any]:
        vehicles = (
            self.db.query(models.Vehicle)
            .filter(models.Vehicle.tenant_id == self.tenant_id)
            .all()
        )
        km_logs = (
            self.db.query(models.DailyKmLog)
            .filter(models.DailyKmLog.tenant_id == self.tenant_id)
            .all()
        )
        modules = (
            self.db.query(models.ModuleRecord)
            .filter(models.ModuleRecord.tenant_id == self.tenant_id)
            .all()
        )

        data = {
            "vehicles": [self._serialize_row(v) for v in vehicles],
            "daily_km_logs": [self._serialize_row(k) for k in km_logs],
            "module_records": [self._serialize_row(m) for m in modules],
        }
        return {
            "schema_version": "1.0",
            "tenant_id": self.tenant_id,
            "exported_at": datetime.now(timezone.utc).isoformat(),
            "checksum": self._compute_checksum(data),
            "counts": {
                "vehicles": len(data["vehicles"]),
                "daily_km_logs": len(data["daily_km_logs"]),
                "module_records": len(data["module_records"]),
            },
            "data": data,
        }

    def restore_backup(
        self,
        checksum: str,
        data: Dict[str, Any],
        snapshot_dir: Optional[str] = None,
    ) -> Dict[str, int]:
        expected = self._compute_checksum(data)
        if not hmac.compare_digest(checksum.strip(), expected):
            raise ValueError("Yedek doğrulama hatası: Checksum uyuşmuyor!")

        # Geri yükleme öncesi mevcut verinin otomatik güvenlik snapshot'ı
        if snapshot_dir:
            os.makedirs(snapshot_dir, exist_ok=True)
            ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
            snap_path = os.path.join(snapshot_dir, f"pre_restore_tenant_{self.tenant_id}_{ts}.json.enc")
            write_encrypted_json(Path(snap_path), self.export_backup())

        model_map = [
            ("vehicles", models.Vehicle),
            ("daily_km_logs", models.DailyKmLog),
            ("module_records", models.ModuleRecord),
        ]

        try:
            # Sadece bu kiracının verilerini temizle
            for _, model_cls in reversed(model_map):
                self.db.query(model_cls).filter(
                    model_cls.tenant_id == self.tenant_id
                ).delete()

            restored_counts: Dict[str, int] = {}
            for key, model_cls in model_map:
                rows = data.get(key, [])
                valid_cols = {
                    col.name
                    for col in model_cls.__table__.columns
                    if col.name not in ("id", "tenant_id")
                }
                for row in rows:
                    clean_row = {k: v for k, v in row.items() if k in valid_cols}
                    self.db.add(model_cls(tenant_id=self.tenant_id, **clean_row))
                restored_counts[key] = len(rows)

            self.db.commit()
            return restored_counts
        except Exception:
            self.db.rollback()
            raise
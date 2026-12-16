from sqlalchemy.orm import Session
import models


class ModuleService:
    def __init__(self, db: Session, tenant_id: int):
        if not tenant_id:
            raise ValueError("Tenant ID zorunludur")
        self.db = db
        self.tenant_id = tenant_id

    def list_records(self, module_key: str | None = None):
        q = self.db.query(models.ModuleRecord).filter(
            models.ModuleRecord.tenant_id == self.tenant_id
        )
        if module_key:
            q = q.filter(models.ModuleRecord.module_key == module_key)
        return q.order_by(models.ModuleRecord.id.desc()).all()

    def get_by_id(self, record_id: int):
        return (
            self.db.query(models.ModuleRecord)
            .filter(
                models.ModuleRecord.id == record_id,
                models.ModuleRecord.tenant_id == self.tenant_id,
            )
            .first()
        )

    def delete_record(self, record_id: int) -> bool:
        rec = self.get_by_id(record_id)
        if not rec:
            return False
        self.db.delete(rec)
        self.db.commit()
        return True
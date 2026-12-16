from sqlalchemy.orm import Session

import models


class TenantScope:
    """Tenant'a bağlı tüm sorguların geçtiği tek kapı.

    tenant_id her zaman oturum token'ından (current_user) verilmelidir; istek gövdesinden asla.
    tenant_id alanı olmayan bir model sorgulanmaya çalışılırsa hata verir.
    """

    def __init__(self, db: Session, tenant_id: int):
        if not tenant_id:
            raise ValueError("Tenant ID zorunludur")
        self.db = db
        self.tenant_id = tenant_id

    def query(self, model):
        if not hasattr(model, "tenant_id"):
            raise TypeError(f"{model.__name__} tenant kapsamlı değil; scope.tenant() kullanın")
        return self.db.query(model).filter(model.tenant_id == self.tenant_id)

    def tenant(self):
        return self.db.query(models.Tenant).filter(models.Tenant.id == self.tenant_id).first()

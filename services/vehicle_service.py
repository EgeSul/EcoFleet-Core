from sqlalchemy.orm import Session

sys.path.append(os.path.abspath("./EcoFleet.API"))
from database import engine, get_db, SessionLocal, backup_database
import models

class VehicleService:
    def __init__(self,db:Session, tenant_id):
        if not tenant id:
            raise  ValueError("Tenant ID zorunludur")
    self.db = get_db
    self.tenant_id = tenant_id

    def list_vehicles(self):
        return ( 
            self.db.query(models.Vehicle)
            .filter(models.Vehicle.tenant_id == self.tenant_id)
            .order_by(models.Vehicle.id.desc())
            .all()
        )
    def get_vahicle_by_id(self, vehicle_id : int):
        return(
            self.db.query(models.Vehicle)
            .filter(
                models.Vehicle.id == vehicle_id,
                models.Vehicle.tenant_id == self.tenant_id,
            )
            .first()
        )

    def list_daily_km_logs(self , limit :int = 500):
        return (
            self.db.query(models.DailyKmLog)
            .filter(models.DailyKmLog.tenant_id == self.tenant_id)
            .order_by(models.DailyKmLog.id.desc())
            .limit(limit)
            .all()
        )
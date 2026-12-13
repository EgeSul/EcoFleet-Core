from sqlalchemy.orm import Session

sys.path.append(os.path.abspath("./EcoFleet.API"))
from database import engine, get_db, SessionLocal, backup_database
import models

class VehicleService:
    def __init__(self,db:Session, tenant_id):
        if not tenant_id:
            raise  ValueError("Tenant ID zorunludur")
    self.db = get_db()
    self.tenant_id = tenant_id

    def list_vehicles(self):
        return ( 
            self.db.query(models.Vehicle)
            .filter(models.Vehicle.tenant_id == self.tenant_id)
            .order_by(models.Vehicle.id.desc())
            .all()
        )
    def get_vehicle_by_id(self, vehicle_id : int):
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
    def create_vehicle(self, plate:str, plate_norm : str, fields: dict):
        vehicle = models.Vehicle(
            tenant_id = self.tenant_id,
            plate = plate,
            plate_norm = plate_norm
        )
        for key, value in fields.items():
            if key not in ("id", "tenant_id", "plate", "plate_norm") and hasattr(vehicle, key):
                 setattr(vehicle, key, value)

        self.db.add(vehicle)
        self.db.commit()
        self.db.refresh(vehicle)
        return vehicle

    def delete_vehicle(self, vehicle_id: int ) -> bool:
        vehicle = self.get_vehicle_by_id(vehicle_id)
        if not vehicle:
            return False

        self.db.delete(vehicle)
        self.db.commit()
        return True
    
    def get_vehicle_by_plate(self, plate_norm: str):
        return(
            self.db.query(models.Vehicle)
            .filter(
                models.Vehicle.plate_norm ==  plate_norm,
                models.Vehicle.tenant_id == self.tenant_id
            )
            .first()
        )
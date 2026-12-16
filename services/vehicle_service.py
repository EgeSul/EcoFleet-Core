from sqlalchemy.orm import Session
import models


class VehicleService:
    def __init__(self, db: Session, tenant_id: int):
        if not tenant_id:
            raise ValueError("Tenant ID zorunludur")
        self.db = db
        self.tenant_id = tenant_id

    def list_vehicles(self):
        return (
            self.db.query(models.Vehicle)
            .filter(models.Vehicle.tenant_id == self.tenant_id)
            .order_by(models.Vehicle.id.desc())
            .all()
        )

    def get_vehicle_by_id(self, vehicle_id: int):
        return (
            self.db.query(models.Vehicle)
            .filter(
                models.Vehicle.id == vehicle_id,
                models.Vehicle.tenant_id == self.tenant_id,
            )
            .first()
        )

    def get_vehicle_by_plate(self, plate_norm: str):
        return (
            self.db.query(models.Vehicle)
            .filter(
                models.Vehicle.plate_norm == plate_norm,
                models.Vehicle.tenant_id == self.tenant_id,
            )
            .first()
        )

    def list_daily_km_logs(self, limit: int = 500):
        return (
            self.db.query(models.DailyKmLog)
            .filter(models.DailyKmLog.tenant_id == self.tenant_id)
            .order_by(models.DailyKmLog.id.desc())
            .limit(limit)
            .all()
        )

    def delete_vehicle(self, vehicle_id: int) -> bool:
        vehicle = self.get_vehicle_by_id(vehicle_id)
        if not vehicle:
            return False
        self.db.delete(vehicle)
        self.db.commit()
        return True
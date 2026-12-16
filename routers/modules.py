import json
from datetime import datetime
from typing import Optional, Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

import models
from database import get_db
from services.module_service import ModuleService
from services.vehicle_service import VehicleService
from core.scope import TenantScope
from core.permissions import (
    MODULE_BULK_IMPORT, MODULE_CREATE, MODULE_DELETE, MODULE_READ, require_permission,
)
from core.helpers import (
    compute_dict_hash, format_display_plate, normalize_plate, paginate, push_notification, record_daily_km_movement, to_number,
)
from core.schemas import BulkModuleRequest, ModuleRecordRequest

router = APIRouter()


# --- 4. OPERASYONEL MODÜLLER (ARIZA, YAKIT, MUAYENE, KAZA VB.) ---
@router.get("/api/modules")
def get_all_module_records(
    response: Response,
    module_key: Optional[str] = Query(None),
    limit: Optional[int] = Query(None, ge=1, le=5000),
    offset: int = Query(0, ge=0),
    current_user: dict = Depends(require_permission(MODULE_READ)),
    db: Session = Depends(get_db),
):
    scope = TenantScope(db, current_user["tenant_id"])
    query = scope.query(models.ModuleRecord)
    if module_key:
        query = query.filter(models.ModuleRecord.module_key == module_key)
    rows = paginate(query.order_by(models.ModuleRecord.id.desc()), response, limit, offset)
    grouped: Dict[str, List[Dict[str, Any]]] = {
        "faults": [], "maintenance": [], "tires_battery": [], "insurance": [],
        "inspection": [], "accidents": [], "assignments": [], "usage": [], "fuel": [], "purchases": []
    }
    for r in rows:
        item = json.loads(r.payload_json)
        item["id"] = r.id
        item["_created_by"] = r.created_by
        item["_created_at"] = r.created_at
        grouped.setdefault(r.module_key, []).append(item)
    return grouped


@router.post("/api/modules/create")
def create_module_record(data: ModuleRecordRequest, current_user: dict = Depends(require_permission(MODULE_CREATE)), db: Session = Depends(get_db)):
    scope = TenantScope(db, current_user["tenant_id"])
    tenant_id = current_user["tenant_id"]
    r_hash = compute_dict_hash({"mod": data.module_key, **data.record}, ignore_keys=["id"])
    if scope.query(models.ModuleRecord).filter(
        models.ModuleRecord.tenant_id == tenant_id,
        models.ModuleRecord.row_hash == r_hash,
    ).first():
        raise HTTPException(status_code=400, detail="Bu kayıt birebir aynı bilgilerle zaten girilmiş! Çift kayıt engellendi.")

    plate = format_display_plate(data.record.get("Plaka", ""))
    new_rec = models.ModuleRecord(
        tenant_id=tenant_id,
        module_key=data.module_key,
        plate=plate,
        payload_json=json.dumps(data.record, ensure_ascii=False),
        row_hash=r_hash,
        created_by=current_user["full_name"],
        created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    )
    db.add(new_rec)

    # Arıza, Yakıt, Muayene veya Kullanım girildiğinde KM ve Durum Senkronizasyonu
    if plate:
        vehicle_service = VehicleService(db=db, tenant_id=tenant_id)
        v = vehicle_service.get_vehicle_by_plate(normalize_plate(plate))
        if v:
            old_km = to_number(v.km)
            candidates = [
                data.record.get("İlk KM"), data.record.get("Son KM"),
                data.record.get("Arıza KM"), data.record.get("Çözüm KM"),
                data.record.get("Başlangıç KM"), data.record.get("Bitiş KM"), data.record.get("KM"),
            ]
            for c_val in candidates:
                try:
                    num = float(c_val or 0)
                    if num > 0:
                        record_daily_km_movement(db, tenant_id, v.plate, num, current_user["full_name"], baseline_km=old_km, commit=False)
                        if num > to_number(v.km):
                            v.km = str(int(num))
                except ValueError:
                    pass

            if data.module_key == "faults":
                durum = data.record.get("Durum", "")
                if "Onarıldı" in durum:
                    v.status = "Aktif"
                elif "Serviste" in durum or "Parça" in durum:
                    v.status = "Serviste"
                else:
                    v.status = "Arızalı"

            if data.module_key == "inspection" and data.record.get("Son Tarih (Geçerlilik Sonu)"):
                v.vizeDate = data.record["Son Tarih (Geçerlilik Sonu)"]
                v.inspection = data.record["Son Tarih (Geçerlilik Sonu)"]

    db.commit()

    push_notification(
        db,
        tenant_id,
        current_user["full_name"],
        current_user["role"],
        data.module_key.upper(),
        f"Yeni {data.module_key.upper()} Kaydı: {plate or 'Genel'}",
        f"{current_user['full_name']} tarafından {plate or 'sisteme'} yeni kayıt eklendi.",
        plate,
    )
    return {"message": "Kayıt başarıyla eklendi ve bildirim oluşturuldu."}


@router.post("/api/modules/bulk-import")
def bulk_import_module(data: BulkModuleRequest, current_user: dict = Depends(require_permission(MODULE_BULK_IMPORT)), db: Session = Depends(get_db)):
    scope = TenantScope(db, current_user["tenant_id"])
    tenant_id = current_user["tenant_id"]
    existing_hashes = {
        r[0]
        for r in scope.query(models.ModuleRecord.row_hash).filter(
            models.ModuleRecord.tenant_id == tenant_id,
            models.ModuleRecord.module_key == data.module_key,
        ).all()
    }
    added, skipped = 0, 0
    batch = []
    now_s = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    for row in data.rows:
        r_hash = compute_dict_hash({"mod": data.module_key, **row}, ignore_keys=["id"])
        if r_hash in existing_hashes:
            skipped += 1
            continue
        existing_hashes.add(r_hash)
        plate = format_display_plate(row.get("Plaka", ""))
        batch.append(
            models.ModuleRecord(
                tenant_id=tenant_id,
                module_key=data.module_key,
                plate=plate,
                payload_json=json.dumps(row, ensure_ascii=False),
                row_hash=r_hash,
                created_by=current_user["full_name"],
                created_at=now_s,
            )
        )
        added += 1
    if batch:
        db.bulk_save_objects(batch)
        db.commit()
    push_notification(
        db,
        tenant_id,
        current_user["full_name"],
        current_user["role"],
        f"{data.module_key.upper()}_EXCEL",
        f"Toplu Excel Aktarımı ({data.module_key.upper()}): +{added} Kayıt",
        f"Mükerrer olduğu için iptal edilen satır: {skipped}",
    )
    return {"added": added, "skipped": skipped}


@router.delete("/api/modules/{record_id}")
def delete_module_record(record_id: int, current_user: dict = Depends(require_permission(MODULE_DELETE)), db: Session = Depends(get_db)):
    module_service = ModuleService(db=db, tenant_id=current_user["tenant_id"])
    deleted = module_service.delete_record(record_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Kayıt bulunamadı!")
    return {"message": "Silindi."}

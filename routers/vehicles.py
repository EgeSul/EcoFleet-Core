from typing import Any, Dict

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

import models
from database import get_db
from services.vehicle_service import VehicleService
from core.scope import TenantScope
from core.permissions import (
    DAILY_KM_READ, VEHICLE_CREATE, VEHICLE_DELETE, VEHICLE_READ, VEHICLE_UPDATE, VEHICLE_UPDATE_OWN_FIELDS, ensure_permission, has_permission, require_any_permission, require_permission,
)
from core.helpers import (
    PERSONNEL_ALLOWED_VEHICLE_KEYS, VEHICLE_KEYS, VEHICLE_NUMERIC_FIELDS, compute_dict_hash, enforce_vehicle_quota, format_display_plate, normalize_name, normalize_plate, normalize_vehicle_numbers, paginate, parse_non_negative_number, push_notification, record_daily_km_movement, save_audit, to_number,
)
from core.schemas import BulkVehiclesRequest

router = APIRouter()


# --- 3. ARAÇLAR, PERSONEL ZİMMETLİ DÜZENLEME & GÜNLÜK KM HESAPLAMA ---
def vehicle_to_dict(v: models.Vehicle) -> Dict[str, Any]:
    res = {"id": v.id}
    for k in VEHICLE_KEYS:
        res[k] = getattr(v, k, "") or ""
    return res


@router.get("/api/vehicles")
def get_vehicles(
    response: Response,
    limit: Optional[int] = Query(None, ge=1, le=5000),
    offset: int = Query(0, ge=0),
    current_user: dict = Depends(require_permission(VEHICLE_READ)),
    db: Session = Depends(get_db),
):
    query = TenantScope(db, current_user["tenant_id"]).query(models.Vehicle).order_by(models.Vehicle.id.desc())
    rows = paginate(query, response, limit, offset)
    return [vehicle_to_dict(r) for r in rows]


@router.get("/api/daily-km")
def get_daily_km_logs(
    response: Response,
    limit: Optional[int] = Query(None, ge=1, le=5000),
    offset: int = Query(0, ge=0),
    current_user: dict = Depends(require_permission(DAILY_KM_READ)),
    db: Session = Depends(get_db),
):
    query = TenantScope(db, current_user["tenant_id"]).query(models.DailyKmLog).order_by(models.DailyKmLog.id.desc())
    rows = paginate(query, response, limit, offset, default_limit=500)
    return [
        {
            "id": r.id,
            "plate": r.plate,
            "date_str": r.date_str,
            "first_km": r.first_km,
            "last_km": r.last_km,
            "daily_km_diff": r.daily_km_diff,
            "first_edit_time": r.first_edit_time,
            "last_edit_time": r.last_edit_time,
            "first_editor": r.first_editor,
            "last_editor": r.last_editor,
            "edit_count": r.edit_count,
        }
        for r in rows
    ]


@router.post("/api/vehicles/save")
def save_vehicle(payload: Dict[str, Any], current_user: dict = Depends(require_any_permission([VEHICLE_CREATE, VEHICLE_UPDATE, VEHICLE_UPDATE_OWN_FIELDS])), db: Session = Depends(get_db)):
    vid = payload.get("id")
    role = current_user["role"]
    tenant_id = current_user["tenant_id"]
    service = VehicleService(db=db, tenant_id=tenant_id)

    # EĞER PERSONEL İSE: Sadece kendi sorumlu olduğu aracı ve sadece kısıtlı saha alanlarını düzenleyebilir!
    if not has_permission(role, VEHICLE_UPDATE):
        if not vid:
            raise HTTPException(status_code=403, detail="Personel yeni araç kartı açamaz, yalnızca sorumlu olduğu aracı güncelleyebilir!")
        target = service.get_vehicle_by_id(vid)
        if not target:
            raise HTTPException(status_code=404, detail="Araç bulunamadı!")

        is_responsible = (
            normalize_name(target.responsible) == normalize_name(current_user["full_name"])
            or normalize_name(target.responsible) == normalize_name(current_user["username"])
            or normalize_name(target.unit) == normalize_name(current_user["unit"])
        )
        if not is_responsible:
            raise HTTPException(status_code=403, detail="Bu aracın sorumlusu siz değilsiniz! Yalnızca zimmetli araçlarınızı düzenleyebilirsiniz.")

        old_km = to_number(target.km)
        changes = []
        for k in PERSONNEL_ALLOWED_VEHICLE_KEYS:
            if k in payload:
                new_val = str(payload.get(k, "") or "").strip()
                if k in VEHICLE_NUMERIC_FIELDS:
                    new_val = parse_non_negative_number(VEHICLE_NUMERIC_FIELDS[k], new_val)
                old_val = str(getattr(target, k, "") or "").strip()
                if new_val != old_val:
                    setattr(target, k, new_val)
                    changes.append(f"{k}: '{old_val}' -> '{new_val}'")

        new_km = to_number(target.km)
        db.commit()
        if new_km > 0:
            record_daily_km_movement(db, tenant_id, target.plate, new_km, current_user["full_name"], baseline_km=old_km)

        change_summary = ", ".join(changes) if changes else "Saha kontrol güncellemesi"
        push_notification(
            db,
            tenant_id,
            current_user["full_name"],
            role,
            "ARAÇ_DÜZENLEME",
            f"Personel Araç Güncellemesi: {target.plate}",
            f"{current_user['full_name']} sorumlu olduğu {target.plate} aracında güncelleme yaptı: {change_summary}",
            target.plate,
        )
        save_audit(db, tenant_id, current_user["full_name"], "PERSONEL_ARAÇ_GÜNCELLEME", f"{target.plate} -> {change_summary}")
        return {"message": "Sorumlu olduğunuz araç bilgileri güncellendi ve yetkililere bildirim iletildi.", "vehicle": vehicle_to_dict(target)}

    # ADMİN VEYA YETKİLİ İSE TAM KAYIT / GÜNCELLEME
    target = None
    if vid:
        target = service.get_vehicle_by_id(vid)
        if not target:
            raise HTTPException(status_code=404, detail="Araç bulunamadı!")

    raw_plate = payload.get("plate", "")
    p_norm = normalize_plate(raw_plate)
    if not p_norm:
        raise HTTPException(status_code=400, detail="Plaka alanı zorunludur!")

    duplicate = service.get_vehicle_by_plate(p_norm)
    if duplicate and (not vid or duplicate.id != vid):
        raise HTTPException(status_code=400, detail=f"'{format_display_plate(raw_plate)}' plakası zaten kayıtlı!")

    if not vid:
        ensure_permission(current_user, VEHICLE_CREATE)
        enforce_vehicle_quota(db, tenant_id, 1)

    clean_data = {k: str(payload.get(k, "") or "").strip() for k in VEHICLE_KEYS}
    normalize_vehicle_numbers(clean_data)
    clean_data["plate"] = format_display_plate(raw_plate)
    if clean_data.get("vizeDate") and not clean_data.get("inspection"):
        clean_data["inspection"] = clean_data["vizeDate"]

    new_hash = compute_dict_hash(clean_data)

    if target:
        old_km = to_number(target.km)
        for k, val in clean_data.items():
            setattr(target, k, val)
        target.plate_norm = p_norm
        target.data_hash = new_hash
        db.commit()

        new_km = to_number(clean_data.get("km"))
        if new_km > 0:
            record_daily_km_movement(db, tenant_id, clean_data["plate"], new_km, current_user["full_name"], baseline_km=old_km)

        push_notification(
            db,
            tenant_id,
            current_user["full_name"],
            role,
            "KM_GÜNCELLEME",
            f"{clean_data['plate']} Araç Kartı Güncellendi",
            f"Güncel KM: {clean_data['km']} | Durum: {clean_data['status']}",
            clean_data["plate"],
        )
        save_audit(db, tenant_id, current_user["full_name"], "ARAÇ_GÜNCELLENDİ", f"{clean_data['plate']} güncellendi.")
        return {"message": "Araç güncellendi.", "vehicle": vehicle_to_dict(target)}
    else:
        new_v = models.Vehicle(
            **clean_data,
            plate_norm=p_norm,
            data_hash=new_hash,
            tenant_id=tenant_id,
        )
        db.add(new_v)
        db.commit()
        db.refresh(new_v)
        new_km = to_number(clean_data.get("km"))
        if new_km > 0:
            record_daily_km_movement(db, tenant_id, clean_data["plate"], new_km, current_user["full_name"], baseline_km=new_km)
        save_audit(db, tenant_id, current_user["full_name"], "ARAÇ_EKLENDİ", f"{clean_data['plate']} eklendi.")
        return {"message": "Yeni araç eklendi.", "vehicle": vehicle_to_dict(new_v)}


@router.post("/api/vehicles/bulk-upsert")
def bulk_upsert_vehicles(data: BulkVehiclesRequest, current_user: dict = Depends(require_permission(VEHICLE_UPDATE)), db: Session = Depends(get_db)):

    tenant_id = current_user["tenant_id"]
    added, updated, skipped = 0, 0, 0
    seen = set()

    service = VehicleService(db=db, tenant_id=tenant_id)
    existing_plates = {v.plate_norm for v in VehicleService(db=db, tenant_id=tenant_id).list_vehicles()}
    new_rows = sum(
        1 for row in data.rows
        if normalize_plate(row.get("plate", "")) and normalize_plate(row.get("plate", "")) not in existing_plates
    )
    enforce_vehicle_quota(db, tenant_id, new_rows)

    for index, row in enumerate(data.rows, start=1):
        probe = {k: str(row.get(k, "") or "").strip() for k in VEHICLE_KEYS}
        try:
            normalize_vehicle_numbers(probe)
        except HTTPException as exc:
            raise HTTPException(status_code=400, detail=f"{index}. satır: {exc.detail}") from exc

    for row in data.rows:
        raw_plate = row.get("plate", "")
        p_norm = normalize_plate(raw_plate)
        if not p_norm or p_norm in seen:
            skipped += 1
            continue
        seen.add(p_norm)

        clean_data = {k: str(row.get(k, "") or "").strip() for k in VEHICLE_KEYS}
        normalize_vehicle_numbers(clean_data)
        clean_data["plate"] = format_display_plate(raw_plate)
        row_hash = compute_dict_hash(clean_data)

        existing = service.get_vehicle_by_plate(p_norm)
        if existing:
            if existing.data_hash == row_hash:
                skipped += 1
                continue
            old_km = to_number(existing.km)
            for k, val in clean_data.items():
                if val != "": #SADECE DOLU OLANLARI GÜNCELLE, BOŞ OLANLARI ATLA
                    setattr(existing, k, val)
            existing.data_hash = compute_dict_hash({k: getattr(existing, k, "") for k in VEHICLE_KEYS})
            new_km = to_number(existing.km)
            if new_km > 0:
                record_daily_km_movement(db, tenant_id, existing.plate, new_km, current_user["full_name"], baseline_km=old_km, commit=False)
            updated += 1
        else:
            new_v = models.Vehicle(
                **clean_data,
                tenant_id=tenant_id,
                plate_norm=p_norm,
                data_hash=row_hash,
            )
            db.add(new_v)
            new_km = to_number(clean_data.get("km"))
            if new_km > 0:
                record_daily_km_movement(db, tenant_id, clean_data["plate"], new_km, current_user["full_name"], baseline_km=new_km, commit=False)
            added += 1

    db.commit()
    push_notification(
        db,
        tenant_id,
        current_user["full_name"],
        current_user["role"],
        "TOPLU_AKTARIM",
        f"Toplu Araç Excel Aktarımı ({added} Yeni, {updated} Güncel)",
        f"Mükerrer olduğu için iptal edilen kayıt: {skipped}",
    )
    return {"added": added, "updated": updated, "skipped": skipped}


@router.delete("/api/vehicles/{vehicle_id}")
def delete_vehicle(
    vehicle_id: int,
    confirm_plate: str = "",
    reason: str = "",
    current_user: dict = Depends(require_permission(VEHICLE_DELETE)),
    db: Session = Depends(get_db),
):
    scope = TenantScope(db, current_user["tenant_id"])

    tenant_id = current_user["tenant_id"]
    service = VehicleService(db=db, tenant_id=tenant_id)
    v = service.get_vehicle_by_id(vehicle_id)
    if not v:
        raise HTTPException(status_code=404, detail="Araç bulunamadı!")
    if normalize_plate(confirm_plate) != v.plate_norm:
        raise HTTPException(status_code=400, detail=f"Silmek için '{v.plate}' plakasını doğru yazmalısınız!")

    plate = v.plate
    scope.query(models.ModuleRecord).filter(
        models.ModuleRecord.plate == plate,
        models.ModuleRecord.tenant_id == tenant_id,
    ).delete()
    service.delete_vehicle(vehicle_id)
    save_audit(db, tenant_id, current_user["full_name"], "ARAÇ_SİLİNDİ", f"{plate} silindi. Gerekçe: {reason}")
    return {"message": f"{plate} kalıcı olarak silindi."}

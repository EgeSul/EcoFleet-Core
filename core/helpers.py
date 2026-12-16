import hashlib
import json
from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session
import models


VEHICLE_KEYS = [
    "plate", "code", "ownership", "unit", "subunit", "responsible", "assignment",
    "status", "purpose", "vehicle_category", "type", "brand", "model", "year", "fuel", "km", "chassis",
    "engine", "color", "engineSize", "power", "transmission", "tire", "garage", "gps",
    "registration", "vizeDate", "exhaustVize", "inspection", "insurance", "casco",
    "mtv1", "mtv2", "mtvAmount", "license", "purchaseDate", "purchasePrice", "invoice",
    "purchaseNo", "warranty", "service", "rentalCompany", "contract", "rentalStart",
    "rentalEnd", "monthlyRent", "totalRent", "rentalKmLimit", "excessKm", "replacement",
    "photo", "doc", "note"
]

# Personelin kendi zimmetli aracında değiştirebileceği güvenli saha alanları
PERSONNEL_ALLOWED_VEHICLE_KEYS = {"km", "status", "garage", "tire", "note", "photo"}

# Sistemde tanımlı tek roller (rol değerleri bu kümeyle sınırlıdır)
ALLOWED_ROLES = ("personel", "yetkili", "admin")

def normalize_plate(plate: str) -> str:
    return "".join(ch for ch in str(plate or "").upper() if ch.isalnum())


def normalize_name(name: str) -> str:
    return " ".join(str(name or "").strip().lower().split())


def format_display_plate(plate: str) -> str:
    return " ".join(str(plate or "").strip().upper().split())


def compute_dict_hash(data: Dict[str, Any], ignore_keys: Optional[List[str]] = None) -> str:
    ignore = set(ignore_keys or [])
    clean_items = {
        str(k).strip().lower(): str(v or "").strip().lower()
        for k, v in sorted(data.items())
        if k not in ignore
    }
    raw = json.dumps(clean_items, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def save_audit(db: Session, tenant_id: int, user: str, action: str, details: str):
    log = models.AuditLog(
        tenant_id=tenant_id,
        timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        user=user,
        action=action,
        details=details,
    )
    db.add(log)
    db.commit()


def push_notification(
    db: Session,
    tenant_id: int,
    actor_user: str,
    actor_role: str,
    category: str,
    title: str,
    details: str,
    plate: str = "",
):
    notif = models.NotificationLog(
        tenant_id=tenant_id,
        timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        actor_user=actor_user,
        actor_role=actor_role,
        category=category,
        plate=plate,
        title=title,
        details=details,
        is_read=False,
    )
    db.add(notif)
    db.commit()


def record_daily_km_movement(
    db: Session,
    tenant_id: int,
    plate: str,
    km_val: float,
    editor_name: str,
    baseline_km: Optional[float] = None,
):
    """Gün içerisinde yapılan ilk KM ve son KM düzenlemesini takip eder ve günlük farkı hesaplar."""
    if km_val <= 0:
        return
    p_disp = format_display_plate(plate)
    today_str = datetime.now().strftime("%Y-%m-%d")
    now_time = datetime.now().strftime("%H:%M:%S")

    log = db.query(models.DailyKmLog).filter(
        models.DailyKmLog.tenant_id == tenant_id,
        models.DailyKmLog.plate == p_disp,
        models.DailyKmLog.date_str == today_str,
    ).first()

    if not log:
        start_km = baseline_km if (baseline_km is not None and baseline_km > 0 and baseline_km <= km_val) else km_val
        diff = max(0.0, km_val - start_km)
        log = models.DailyKmLog(
            tenant_id=tenant_id,
            plate=p_disp,
            date_str=today_str,
            first_km=start_km,
            last_km=km_val,
            daily_km_diff=diff,
            first_edit_time=now_time,
            last_edit_time=now_time,
            first_editor=editor_name,
            last_editor=editor_name,
            edit_count=1,
        )
        db.add(log)
    else:
        if km_val < log.first_km:
            log.first_km = km_val
            log.first_edit_time = now_time
            log.first_editor = editor_name
        log.last_km = km_val
        log.last_edit_time = now_time
        log.last_editor = editor_name
        log.daily_km_diff = max(0.0, log.last_km - log.first_km)
        log.edit_count = (log.edit_count or 1) + 1
    db.commit()

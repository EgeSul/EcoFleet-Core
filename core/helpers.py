from core.clock import utcnow
import hashlib
import json
import math
from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, Response
from sqlalchemy.orm import Session

import models
from core.plans import PLAN_LIMITS
from core.scope import TenantScope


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
# Sayısal tutulan araç alanları (veritabanında metin olarak saklanır, yazmadan önce doğrulanır)
VEHICLE_NUMERIC_FIELDS = {
    "km": "KM",
    "mtvAmount": "MTV tutarı",
    "purchasePrice": "Satın alma bedeli",
    "monthlyRent": "Aylık kira",
    "totalRent": "Toplam kira",
}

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


def _finish(db: Session, commit: bool) -> None:
    """commit=True: işlemi kapatır. commit=False: yalnızca gönderir (aynı istekteki sonraki sorgular görür)."""
    if commit:
        db.commit()
    else:
        db.flush()


def save_audit(db: Session, tenant_id: int, user: str, action: str, details: str, commit: bool = True):
    log = models.AuditLog(
        tenant_id=tenant_id,
        timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        user=user,
        action=action,
        details=details,
    )
    db.add(log)
    _finish(db, commit)


def push_notification(
    db: Session,
    tenant_id: int,
    actor_user: str,
    actor_role: str,
    category: str,
    title: str,
    details: str,
    plate: str = "",
    commit: bool = True,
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
    _finish(db, commit)


def record_daily_km_movement(
    db: Session,
    tenant_id: int,
    plate: str,
    km_val: float,
    editor_name: str,
    baseline_km: Optional[float] = None,
    commit: bool = True,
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
    _finish(db, commit)


def to_number(raw) -> float:
    """Kayıtlı bir değeri sayıya çevirir. Geçersiz (eski, bozuk) değerlerde 0 döner; istek 500 ile düşmez."""
    try:
        return float(str(raw or "0").strip().replace(",", "."))
    except ValueError:
        return 0.0


def parse_non_negative_number(label: str, raw) -> str:
    """Kullanıcı girdisini doğrular ve normalize eder. Boş değer olduğu gibi kalır; geçersiz veya negatif girdi 400 döner.

    Türkçe biçimler kabul edilir: '1.234,5' ve '1234,5' -> 1234.5
    """
    text = str(raw or "").strip()
    if text == "":
        return ""
    if "," in text and "." in text:
        text = text.replace(".", "").replace(",", ".")
    elif "," in text:
        text = text.replace(",", ".")
    try:
        value = float(text)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"{label} sayısal olmalıdır!") from None
    if not math.isfinite(value) or value < 0:
        raise HTTPException(status_code=400, detail=f"{label} negatif veya geçersiz olamaz!")
    return str(int(value)) if value.is_integer() else repr(value)


def normalize_vehicle_numbers(data: Dict[str, Any]) -> None:
    """Sayısal araç alanlarını yerinde doğrular ve normalize eder."""
    for field, label in VEHICLE_NUMERIC_FIELDS.items():
        if field in data:
            data[field] = parse_non_negative_number(label, data[field])


def _plan_limits(db: Session, tenant_id: int) -> Dict[str, Any]:
    tenant = TenantScope(db, tenant_id).tenant()
    if not tenant:
        raise HTTPException(status_code=404, detail="Kurum bulunamadı!")
    return PLAN_LIMITS.get(tenant.plan, PLAN_LIMITS["demo"])


def count_seats(db: Session, tenant_id: int) -> int:
    """Kullanıcı koltuğu: onaylı ve pasif olmayan hesaplar (askıdakiler de koltuk tutar)."""
    return (
        TenantScope(db, tenant_id).query(models.User)
        .filter(models.User.approval_status == "Approved", models.User.deactivated_at.is_(None))
        .count()
    )


def enforce_user_seat(db: Session, tenant_id: int) -> None:
    limit = _plan_limits(db, tenant_id)["users"]
    if limit is None:
        return
    if count_seats(db, tenant_id) >= limit:
        raise HTTPException(
            status_code=403,
            detail=f"Kullanıcı kotası doldu ({limit} kullanıcı). Planınızı yükseltin veya pasif kullanıcı kaldırın.",
        )


def enforce_vehicle_quota(db: Session, tenant_id: int, additional: int) -> None:
    if additional <= 0:
        return
    limit = _plan_limits(db, tenant_id)["vehicles"]
    if limit is None:
        return
    current = TenantScope(db, tenant_id).query(models.Vehicle).count()
    if current + additional > limit:
        raise HTTPException(
            status_code=403,
            detail=f"Araç kotası aşılıyor (limit {limit}, mevcut {current}, eklenecek {additional}).",
        )


def revoke_user_sessions(db: Session, tenant_id: int, user_id: int) -> int:
    """Kullanıcının tüm açık oturumlarını kapatır (askıya alma ve pasifleştirmede)."""
    return (
        TenantScope(db, tenant_id).query(models.UserSession)
        .filter(models.UserSession.user_id == user_id, models.UserSession.revoked_at.is_(None))
        .update({"revoked_at": utcnow()}, synchronize_session=False)
    )


def paginate(query, response: Response, limit, offset: int, default_limit=None) -> list:
    """Sıralı bir sorguyu sayfalar. Toplam kayıt sayısı X-Total-Count başlığında döner.

    limit verilmezse default_limit uygulanır (None: sınırsız). Üst sınır 5000'dir.
    """
    total = query.order_by(None).count()
    response.headers["X-Total-Count"] = str(total)
    effective = limit if limit is not None else default_limit
    if offset:
        query = query.offset(offset)
    if effective is not None:
        query = query.limit(effective)
    return query.all()

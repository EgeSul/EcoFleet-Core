"""Rol -> izin matrisi ve uç koruma bağımlılıkları.

Tüm rol kararları bu dosyadan geçer. Bir uç yalnızca bir izin bağımlılığı
(require_permission / require_any_permission) ile korunur; bu, test tarafından zorlanır.
Hedef hesaba bağlı kurallar (ör. yetkili bir admin hesabına dokunamaz, son aktif admin)
izin değil, router içindeki policy kontrolleridir.
"""
from typing import Callable, Dict, FrozenSet, Iterable, List

from fastapi import Depends, HTTPException

from core.deps import get_current_user

# --- İzin kataloğu ---
VEHICLE_READ = "vehicle:read"
VEHICLE_CREATE = "vehicle:create"
VEHICLE_UPDATE = "vehicle:update"
VEHICLE_UPDATE_OWN_FIELDS = "vehicle:update_own_fields"  # yalnızca zimmetli araç ve izinli alanlar
VEHICLE_DELETE = "vehicle:delete"
DAILY_KM_READ = "daily_km:read"
MODULE_READ = "module:read"
MODULE_CREATE = "module:create"
MODULE_BULK_IMPORT = "module:bulk_import"
MODULE_DELETE = "module:delete"
NOTIFICATION_READ = "notification:read"
NOTIFICATION_MANAGE = "notification:manage"
USER_READ = "user:read"
USER_APPROVE = "user:approve"
USER_CREATE_DIRECT = "user:create_direct"
USER_MANAGE_STATUS = "user:manage_status"
USER_INVITE = "user:invite"
USER_ASSIGN_ADMIN = "user:assign_admin"  # admin rolü atama ve admin hesaplarını yönetme
AUDIT_READ = "audit:read"
BACKUP_CREATE = "backup:create"
BACKUP_EXPORT = "backup:export"
BACKUP_RESTORE = "backup:restore"
TENANT_READ = "tenant:read"

ALL_PERMISSIONS: FrozenSet[str] = frozenset({
    VEHICLE_READ, VEHICLE_CREATE, VEHICLE_UPDATE, VEHICLE_UPDATE_OWN_FIELDS, VEHICLE_DELETE, DAILY_KM_READ,
    MODULE_READ, MODULE_CREATE, MODULE_BULK_IMPORT, MODULE_DELETE,
    NOTIFICATION_READ, NOTIFICATION_MANAGE,
    USER_READ, USER_APPROVE, USER_CREATE_DIRECT, USER_MANAGE_STATUS, USER_INVITE, USER_ASSIGN_ADMIN,
    AUDIT_READ, BACKUP_CREATE, BACKUP_EXPORT, BACKUP_RESTORE, TENANT_READ,
})

# --- Rol -> izin matrisi (sistem rolleri; salt okunur) ---
PERSONEL_PERMISSIONS: FrozenSet[str] = frozenset({
    VEHICLE_READ, VEHICLE_UPDATE_OWN_FIELDS, DAILY_KM_READ, MODULE_READ, MODULE_CREATE, TENANT_READ,
})
YETKILI_PERMISSIONS: FrozenSet[str] = PERSONEL_PERMISSIONS | frozenset({
    VEHICLE_CREATE, VEHICLE_UPDATE, VEHICLE_DELETE, MODULE_BULK_IMPORT, MODULE_DELETE,
    NOTIFICATION_READ, NOTIFICATION_MANAGE,
    USER_READ, USER_APPROVE, USER_CREATE_DIRECT, USER_MANAGE_STATUS, USER_INVITE,
})
ADMIN_PERMISSIONS: FrozenSet[str] = ALL_PERMISSIONS

ROLE_PERMISSIONS: Dict[str, FrozenSet[str]] = {
    "personel": PERSONEL_PERMISSIONS,
    "yetkili": YETKILI_PERMISSIONS,
    "admin": ADMIN_PERMISSIONS,
}

ROLE_LABELS = {"personel": "Personel", "yetkili": "Yetkili", "admin": "Admin"}


def has_permission(role: str, permission: str) -> bool:
    return permission in ROLE_PERMISSIONS.get(role, frozenset())


def ensure_permission(current_user: dict, permission: str) -> None:
    """Handler içinde koşullu kontrol için (ör. admin rolü atama)."""
    if not has_permission(current_user["role"], permission):
        raise HTTPException(status_code=403, detail="Bu işlem için yetkiniz yok!")


def require_permission(permission: str) -> Callable[..., dict]:
    def dependency(current_user: dict = Depends(get_current_user)) -> dict:
        ensure_permission(current_user, permission)
        return current_user

    vars(dependency)["required_permissions"] = frozenset({permission})
    return dependency


def require_any_permission(permissions: Iterable[str]) -> Callable[..., dict]:
    required = frozenset(permissions)

    def dependency(current_user: dict = Depends(get_current_user)) -> dict:
        if not any(has_permission(current_user["role"], p) for p in required):
            raise HTTPException(status_code=403, detail="Bu işlem için yetkiniz yok!")
        return current_user

    vars(dependency)["required_permissions"] = required
    return dependency


def render_matrix_markdown() -> str:
    """docs/YETKI_MATRISI.md dosyasının kaynağı; kod ile belge arasındaki sapmayı testler yakalar."""
    rows: List[str] = []
    for permission in sorted(ALL_PERMISSIONS):
        cells = ["✓" if has_permission(role, permission) else "–" for role in ("personel", "yetkili", "admin")]
        rows.append(f"| `{permission}` | {cells[0]} | {cells[1]} | {cells[2]} |")
    header = [
        "# EcoFleet Yetki Matrisi",
        "",
        "Bu dosya `core/permissions.py` içinden üretilir ve testle doğrulanır.",
        "Hedefe bağlı kurallar (ör. yetkili bir admin hesabına dokunamaz, son aktif admin korunur) bu matrise dahil değildir.",
        "",
        "| İzin | Personel | Yetkili | Admin |",
        "|---|:---:|:---:|:---:|",
    ]
    return "\n".join(header + rows) + "\n"

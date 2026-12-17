from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

# Tek istekte en fazla toplu satır: büyük ama mantıklı yüklemelere (1000+ araç) izin verir, sınırsız payload'ı engeller
MAX_BULK_ROWS = 5000


# --- DTO ŞEMALARI ---
class TenantRestoreRequest(BaseModel):
    checksum: str
    data: Dict[str, Any]
    confirm: bool = False

class RefreshRequest(BaseModel):
    refresh_token: str


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str


class UserApprovalAction(BaseModel):
    confirm_full_name: str  # Güvenlik için kullanıcının tam adını yazma zorunluluğu
    target_role: Literal["personel", "yetkili", "admin"]
    approve: bool = True


class BulkVehiclesRequest(BaseModel):
    rows: List[Dict[str, Any]] = Field(max_length=MAX_BULK_ROWS)


class ModuleRecordRequest(BaseModel):
    module_key: str
    record: Dict[str, Any]


class BulkModuleRequest(BaseModel):
    module_key: str
    rows: List[Dict[str, Any]] = Field(max_length=MAX_BULK_ROWS)

class LoginRequest(BaseModel):
    identifier: str  # Kullanıcı adı, E-posta veya Telefon numarası
    password: str
    tenant_slug: Optional[str] = None


class RegisterRequest(BaseModel):
    tenant_slug: Optional[str] = None
    username: str
    email: str
    phone: str
    password: str
    full_name: str
    unit: str
    title: Optional[str] = "Saha Personeli"
    photo: Optional[str] = ""


class TenantOnboardRequest(BaseModel):
    company_name: str
    slug: str
    admin_username: str
    admin_email: str = ""
    admin_phone: str = ""
    admin_password: str
    admin_full_name: str


class UserStatusAction(BaseModel):
    action: Literal["suspend", "reactivate", "deactivate"]
    confirm_full_name: str


class InvitationCreate(BaseModel):
    email: str
    full_name: str
    role: Literal["personel", "yetkili", "admin"]
    unit: str = "Merkez"
    title: str = "Saha Personeli"


class InvitationAccept(BaseModel):
    token: str
    username: str
    password: str
    phone: str = ""


class PurgeRequest(BaseModel):
    confirm_slug: str


class PasswordResetRequest(BaseModel):
    identifier: str
    tenant_slug: Optional[str] = None


class PasswordResetConfirm(BaseModel):
    token: str
    new_password: str

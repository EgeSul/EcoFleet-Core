from sqlalchemy import Column, Integer, String, Boolean, Text, Float
from database import Base

# 1. KULLANICI HESAPLARI VE ONAY SİSTEMİ
class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    username = Column(String, unique=True, index=True, nullable=False)
    email = Column(String, unique=True, index=True, default="")
    phone = Column(String, index=True, default="")
    password_hash = Column(String, nullable=False)
    full_name = Column(String, nullable=False)
    role = Column(String, nullable=False, default="personel")  # 'admin', 'yetkili', 'personel'
    unit = Column(String, default="Merkez")
    title = Column(String, default="Saha Personeli")
    photo = Column(Text, default="")
    is_active = Column(Boolean, default=False)
    approval_status = Column(String, default="Pending")  # 'Approved', 'Pending', 'Rejected'
    approved_by = Column(String, default="")
    created_at = Column(String)
    tenant_id = Column(Integer, index=True, default=1)
    failed_login_attempts = Column(Integer, default=0)
    locked_until = Column(String, default="")
    email_verified = Column(Boolean, default=False)
    verification_code = Column(String, default="")
    verification_expires = Column(String, default="")


# 2. MUSKİ 52 ALANLI ARAÇ ENVANTER TABLOSU
class Vehicle(Base):
    __tablename__ = "vehicles"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    plate = Column(String, unique=True, index=True, nullable=False)
    plate_norm = Column(String, unique=True, index=True, nullable=False)
    code = Column(String, default="")
    ownership = Column(String, default="Resmî")
    unit = Column(String, default="")
    subunit = Column(String, default="")
    responsible = Column(String, default="")
    assignment = Column(String, default="")
    status = Column(String, default="Aktif")
    purpose = Column(String, default="")
    type = Column(String, default="")
    brand = Column(String, default="")
    model = Column(String, default="")
    year = Column(String, default="")
    fuel = Column(String, default="Dizel")
    km = Column(String, default="0")
    chassis = Column(String, default="")
    engine = Column(String, default="")
    color = Column(String, default="")
    engineSize = Column(String, default="")
    power = Column(String, default="")
    transmission = Column(String, default="")
    tire = Column(String, default="")
    garage = Column(String, default="")
    gps = Column(String, default="")
    registration = Column(String, default="")
    vizeDate = Column(String, default="")
    exhaustVize = Column(String, default="")
    inspection = Column(String, default="")
    insurance = Column(String, default="")
    casco = Column(String, default="")
    mtv1 = Column(String, default="")
    mtv2 = Column(String, default="")
    mtvAmount = Column(String, default="0")
    license = Column(String, default="")
    purchaseDate = Column(String, default="")
    purchasePrice = Column(String, default="0")
    invoice = Column(String, default="")
    purchaseNo = Column(String, default="")
    warranty = Column(String, default="")
    service = Column(String, default="")
    rentalCompany = Column(String, default="")
    contract = Column(String, default="")
    rentalStart = Column(String, default="")
    rentalEnd = Column(String, default="")
    monthlyRent = Column(String, default="0")
    totalRent = Column(String, default="0")
    rentalKmLimit = Column(String, default="")
    excessKm = Column(String, default="")
    replacement = Column(String, default="")
    photo = Column(Text, default="")
    doc = Column(String, default="")
    note = Column(Text, default="")
    data_hash = Column(String, index=True)
    tenant_id = Column(Integer, index=True, default=1)
    vehicle_category = Column(String, index=True, default="")


# 3. GÜNLÜK İLK VE SON DÜZENLEME KM HESAPLAMA TABLOSU
class DailyKmLog(Base):
    __tablename__ = "daily_km_logs"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    plate = Column(String, index=True, nullable=False)
    date_str = Column(String, index=True, nullable=False)  # YYYY-MM-DD
    first_km = Column(Float, default=0)
    last_km = Column(Float, default=0)
    daily_km_diff = Column(Float, default=0)  # Son KM - İlk KM
    first_edit_time = Column(String, default="")
    last_edit_time = Column(String, default="")
    first_editor = Column(String, default="")
    last_editor = Column(String, default="")
    edit_count = Column(Integer, default=1)
    tenant_id = Column(Integer, index=True, default=1)


# 4. OPERASYONEL MODÜLLER (ARIZA, BAKIM, YAKIT, MUAYENE, KAZA VB.)
class ModuleRecord(Base):
    __tablename__ = "module_records"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    module_key = Column(String, index=True, nullable=False)
    plate = Column(String, index=True, default="")
    payload_json = Column(Text, nullable=False)
    row_hash = Column(String, unique=True, index=True, nullable=False)
    created_by = Column(String, default="")
    created_at = Column(String)
    tenant_id = Column(Integer, index=True, default=1)

class FuelRecord(Base):
    __tablename__ = "fuel_records"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    dept = Column(String, index=True, default="")
    vehicle_type = Column(String, default="")
    plate = Column(String, index=True, nullable=False)
    plate_norm = Column(String, index=True, nullable=False)
    transaction_date = Column(String, index=True, default="")
    fuel_type = Column(String, index=True, default="")
    unit_price = Column(Float, default=0.0)
    liters = Column(Float, default=0.0)
    total_amount = Column(Float, default=0.0)
    km = Column(Integer, default=0)
    receipt_no = Column(String, index=True, default="")
    station_name = Column(String, default="")
    row_hash = Column(String, unique=True, index=True, nullable=False)
    created_by = Column(String, default="")
    created_at = Column(String)
    tenant_id = Column(Integer, index=True, default=1)


# 5. YETKİLİ BİLDİRİM & RAPOR GÜNCELLEME MERKEZİ (OKUNDU / OKUNMADI TİKLİ)
class NotificationLog(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    timestamp = Column(String)
    actor_user = Column(String)
    actor_role = Column(String)
    category = Column(String)  # 'ARIZA', 'KM_GÜNCELLEME', 'KULLANICI_ONAY', 'YAKIT', 'KAZA', 'ARAÇ_DÜZENLEME'
    plate = Column(String, default="")
    title = Column(String)
    details = Column(Text)
    is_read = Column(Boolean, default=False)
    read_by = Column(String, default="")
    read_at = Column(String, default="")
    tenant_id = Column(Integer, index=True, default=1)


# 6. SİSTEM DENETİM İZİ (AUDIT LOG)
class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    timestamp = Column(String)
    user = Column(String)
    action = Column(String)
    details = Column(Text)
    tenant_id = Column(Integer, index=True, default=1)
# 7. SAAS TENANT MODELİ
class Tenant(Base):
    __tablename__ = "tenants"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    slug = Column(String, unique=True, index=True, nullable=False)
    name = Column(String, nullable=False)
    plan = Column(String, default="demo")
    is_active = Column(Boolean, default=True)
    created_at = Column(String)

# 8. GİRİŞ CHALLENGE VE GÜVENLİK OLAYLARI
class LoginChallenge(Base):
    __tablename__ = "login_challenges"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    tenant_id = Column(Integer, index=True, default=1)
    user_id = Column(Integer, index=True, nullable=False)
    code_hash = Column(String, nullable=False)
    expires_at = Column(String, nullable=False)
    consumed = Column(Boolean, default=False)
    created_at = Column(String)


class SecurityEvent(Base):
    __tablename__ = "security_events"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    tenant_id = Column(Integer, index=True, default=1)
    ip_address = Column(String, index=True, default="")
    username = Column(String, index=True, default="")
    event_type = Column(String, index=True, nullable=False)
    risk_score = Column(Integer, default=0)
    blocked = Column(Boolean, default=False)
    details = Column(Text, default="")
    created_at = Column(String)
import ast
import base64
import glob
import json
import os
import sqlite3
import subprocess

import yaml
import re
import sys

import pytest
from fastapi.testclient import TestClient
from datetime import datetime, timedelta

from sqlalchemy import create_engine, event, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

# Proje ana dizinini Python yoluna ekle
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

os.environ.setdefault("ECOFLEET_BACKUP_KEY", "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=")  # testler şifreli yedek üretebilsin
import main
import models
from core import config as app_config
from core import plans
from core import mailer
from core import backup as backup_mod
from core import settings as app_settings
from core.metrics import HttpMetrics
from core import crypto as crypto_mod
from core.security import hash_token
from core import permissions as perms
from fastapi.routing import APIRoute
import routers as routers_pkg
from routers import admin as admin_router, modules as modules_router, notifications as notif_router, tenants as tenants_router2, users as users_router, vehicles as vehicles_router
from database import enable_sqlite_foreign_keys, get_db

# Gerçek veritabanına dokunmadan tamamen RAM üzerinde çalışan geçici test DB
TEST_ENGINE = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
enable_sqlite_foreign_keys(TEST_ENGINE)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=TEST_ENGINE)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


main.app.dependency_overrides[get_db] = override_get_db
client = TestClient(main.app)

PLATFORM_KEY = "platform-test-key-0123456789abcdef0123456789"
PLATFORM_HEADERS = {"X-Platform-Key": PLATFORM_KEY}


def ensure_tenants(db):
    """models.Tenant tanımlıysa 1 ve 2 numaralı test şirketlerini otomatik açar."""
    if not hasattr(models, "Tenant"):
        return
    for tid in (1, 2):
        if not db.query(models.Tenant).filter(models.Tenant.id == tid).first():
            kwargs = {"id": tid}
            for col in models.Tenant.__table__.columns:
                if col.name == "id" or col.nullable or col.default is not None:
                    continue
                py_type = col.type.python_type
                if py_type is bool:
                    kwargs[col.name] = True
                elif py_type is int:
                    kwargs[col.name] = tid
                else:
                    kwargs[col.name] = f"firma_{tid}"
            db.add(models.Tenant(**kwargs))
    db.commit()


@pytest.fixture(autouse=True)
def setup_clean_db():
    """Her testten önce tertemiz tablolar ve iki ayrı şirketin adminini hazırlar."""
    models.Base.metadata.drop_all(bind=TEST_ENGINE)
    models.Base.metadata.create_all(bind=TEST_ENGINE)

    db = TestingSessionLocal()
    ensure_tenants(db)

    admin_a = models.User(
        tenant_id=1,
        username="admin_a",
        email="admin@firma-a.com",
        phone="5550000001",
        password_hash=main.hash_password("GucluSifre123"),
        full_name="Ali A",
        role="admin",
        unit="Merkez",
        title="Admin",
        photo="",
        is_active=True,
        approval_status="Approved",
        approved_by="system",
        created_at="2026-01-01 00:00:00",
    )
    admin_b = models.User(
        tenant_id=2,
        username="admin_b",
        email="admin@firma-b.com",
        phone="5550000002",
        password_hash=main.hash_password("GucluSifre123"),
        full_name="Veli B",
        role="admin",
        unit="Merkez",
        title="Admin",
        photo="",
        is_active=True,
        approval_status="Approved",
        approved_by="system",
        created_at="2026-01-01 00:00:00",
    )
    db.add_all([admin_a, admin_b])
    db.commit()
    db.close()
    yield


@pytest.fixture(autouse=True)
def _isolated_backup_dir(tmp_path, monkeypatch):
    from routers import admin as admin_module
    backups = str(tmp_path / "yedekler")
    monkeypatch.setattr(app_config, "BACKUP_DIR", backups)
    monkeypatch.setattr(admin_module, "BACKUP_DIR", backups)
    monkeypatch.setattr(main, "BACKUP_DIR", backups)


@pytest.fixture(autouse=True)
def _relaxed_login_limits(monkeypatch):
    # Hız sınırları ve sıfırlama istekleri diğer testleri etkilemesin; ilgili testler kendi değerini ayarlar
    from core import throttle
    monkeypatch.setattr(app_config, "LOGIN_MAX_ATTEMPTS", 100000)
    monkeypatch.setattr(app_config, "RESET_REQUEST_LIMIT", 100000)
    throttle.login_limiter.clear()
    throttle.reset_limiter.clear()


@pytest.fixture(autouse=True)
def _relaxed_session_limit(monkeypatch):
    monkeypatch.setattr(app_config, "MAX_ACTIVE_SESSIONS", 1000)


def login_as(username: str, password: str = "GucluSifre123"):
    resp = client.post("/api/auth/login", json={"identifier": username, "password": password})
    assert resp.status_code == 200, resp.text
    data = resp.json()
    headers = {"Authorization": f"Bearer {data['access_token']}"}
    return data, headers


# 1. ARGON2 & YETKİSİZ ERİŞİM TESTİ
def test_auth_and_unauthorized_access():
    # Tokensız istek engellenmeli
    assert client.get("/api/vehicles").status_code == 401
    # Yanlış şifre engellenmeli
    bad = client.post("/api/auth/login", json={"identifier": "admin_a", "password": "Yanlis123"})
    assert bad.status_code == 401
    # Doğru şifre (Argon2) giriş yapabilmeli
    data, _ = login_as("admin_a")
    assert "access_token" in data and "refresh_token" in data


# 2. ÇAPRAZ KİRACI ARAÇ İZOLASYONU + BİLEŞİK BENZERSİZLİK TESTİ
def test_cross_tenant_vehicle_isolation_and_composite_uniqueness():
    _, headers_a = login_as("admin_a")
    _, headers_b = login_as("admin_b")

    # Firma A araç ekler
    r_a = client.post("/api/vehicles/save", json={"plate": "34 ABC 123", "km": "10000"}, headers=headers_a)
    assert r_a.status_code == 200, r_a.text
    vehicle_a_id = r_a.json()["vehicle"]["id"]

    # Firma A aynı plakayı ikinci kez ekleyemez
    dup_a = client.post("/api/vehicles/save", json={"plate": "34 ABC 123"}, headers=headers_a)
    assert dup_a.status_code == 400

    # Firma B AYNI PLAKAYI kendi şirketine ekleyebilmeli (Composite Uniqueness)
    r_b = client.post("/api/vehicles/save", json={"plate": "34 ABC 123", "km": "500"}, headers=headers_b)
    assert r_b.status_code == 200, r_b.text
    vehicle_b_id = r_b.json()["vehicle"]["id"]
    assert vehicle_a_id != vehicle_b_id

    # Firma A sadece kendi aracını görür
    list_a = client.get("/api/vehicles", headers=headers_a).json()
    assert len(list_a) == 1 and list_a[0]["id"] == vehicle_a_id

    # Firma B, Firma A'nın aracını ID vererek güncelleyemez veya silemez (404 dönmeli)
    hack_update = client.post(
        "/api/vehicles/save",
        json={"id": vehicle_a_id, "plate": "34 ABC 123", "km": "999999"},
        headers=headers_b,
    )
    assert hack_update.status_code == 404

    hack_delete = client.delete(
        f"/api/vehicles/{vehicle_a_id}",
        params={"confirm_plate": "34ABC123"},
        headers=headers_b,
    )
    assert hack_delete.status_code == 404


# 3. MODÜL, BİLDİRİM VE AUDIT İZOLASYONU TESTİ
def test_cross_tenant_modules_notifications_and_audit():
    _, headers_a = login_as("admin_a")
    _, headers_b = login_as("admin_b")

    # Firma A arıza kaydı açar
    create_mod = client.post(
        "/api/modules/create",
        json={"module_key": "faults", "record": {"Plaka": "34 ABC 123", "Durum": "Arızalı", "Açıklama": "Fren"}},
        headers=headers_a,
    )
    assert create_mod.status_code == 200, create_mod.text

    mods_a = client.get("/api/modules", headers=headers_a).json()["faults"]
    assert len(mods_a) == 1
    mod_a_id = mods_a[0]["id"]

    # Firma B bu arıza kaydını göremez ve silemez
    mods_b = client.get("/api/modules", headers=headers_b).json()["faults"]
    assert len(mods_b) == 0
    assert client.delete(f"/api/modules/{mod_a_id}", headers=headers_b).status_code == 404

    # Bildirimler izole olmalı
    notifs_a = client.get("/api/notifications", headers=headers_a).json()
    notifs_b = client.get("/api/notifications", headers=headers_b).json()
    assert len(notifs_a) >= 1
    assert len(notifs_b) == 0

    # Audit logları izole olmalı (Firma B, Firma A'nın logunu görmemeli)
    audits_b = client.get("/api/logs/audit", headers=headers_b).json()
    assert all("admin_a" not in str(a.get("details", "")) for a in audits_b)


# 4. REFRESH TOKEN ROTATION, LOGOUT VE ŞİFRE DEĞİŞTİRME TESTİ
def test_refresh_rotation_logout_and_password_change():
    login_data, headers = login_as("admin_a")
    old_refresh = login_data["refresh_token"]

    # Refresh başarılı olmalı ve yeni token üretmeli
    ref_resp = client.post("/api/auth/refresh", json={"refresh_token": old_refresh})
    assert ref_resp.status_code == 200
    new_access = ref_resp.json()["access_token"]
    new_refresh = ref_resp.json()["refresh_token"]
    assert new_refresh != old_refresh

    # Eski refresh token tekrar kullanılırsa 401 döner ve oturum kapanır (çalınma tespiti, Faz 6)
    reuse_resp = client.post("/api/auth/refresh", json={"refresh_token": old_refresh})
    assert reuse_resp.status_code == 401
    new_headers = {"Authorization": f"Bearer {new_access}"}
    assert client.get("/api/vehicles", headers=new_headers).status_code == 401

    # Logout sonrası aktif access token anında düşmeli (yeni oturumla)
    _, new_headers = login_as("admin_a")
    assert client.post("/api/auth/logout", headers=new_headers).status_code == 200
    assert client.get("/api/vehicles", headers=new_headers).status_code == 401

    # Şifre değiştirme politikası ve doğrulama
    _, headers_b = login_as("admin_b")
    weak = client.post(
        "/api/auth/change-password",
        json={"current_password": "GucluSifre123", "new_password": "123"},
        headers=headers_b,
    )
    assert weak.status_code == 400

    ok_change = client.post(
        "/api/auth/change-password",
        json={"current_password": "GucluSifre123", "new_password": "YeniSifre999"},
        headers=headers_b,
    )
    assert ok_change.status_code == 200

    # Eski şifre artık reddedilmeli, yeni şifre kabul edilmeli
    assert client.post("/api/auth/login", json={"identifier": "admin_b", "password": "GucluSifre123"}).status_code == 401
    login_as("admin_b", "YeniSifre999")

    # 5. TENANT BAZLI BACKUP & RESTORE (CHECKSUM + İZOLASYON) TESTİ
def test_tenant_scoped_backup_and_restore():
    _, headers_a = login_as("admin_a")
    _, headers_b = login_as("admin_b")

    # Firma A ve Firma B kendi araçlarını ekler
    r_a = client.post("/api/vehicles/save", json={"plate": "34 AAA 001", "km": "1000"}, headers=headers_a)
    assert r_a.status_code == 200
    v_a_id = r_a.json()["vehicle"]["id"]

    r_b = client.post("/api/vehicles/save", json={"plate": "06 BBB 002", "km": "2000"}, headers=headers_b)
    assert r_b.status_code == 200

    # Firma A yedek alır -> yedeğin içinde Firma B'nin aracı kesinlikle olmamalı
    backup = client.get("/api/tenant/backup", headers=headers_a)
    assert backup.status_code == 200, backup.text
    b_json = backup.json()
    assert b_json["counts"]["vehicles"] == 1
    assert b_json["data"]["vehicles"][0]["plate"] == "34 AAA 001"

    # Bozulmuş checksum reddedilmeli
    bad_restore = client.post(
        "/api/tenant/restore",
        json={"checksum": "sahte_checksum", "data": b_json["data"], "confirm": True},
        headers=headers_a,
    )
    assert bad_restore.status_code == 400

    # Firma A aracını siler
    del_a = client.delete(f"/api/vehicles/{v_a_id}", params={"confirm_plate": "34AAA001"}, headers=headers_a)
    assert del_a.status_code == 200
    assert len(client.get("/api/vehicles", headers=headers_a).json()) == 0

    # Firma A yedeği geri yükler -> kendi aracı geri gelmeli, Firma B'nin aracı hiç etkilenmemeli
    ok_restore = client.post(
        "/api/tenant/restore",
        json={"checksum": b_json["checksum"], "data": b_json["data"], "confirm": True},
        headers=headers_a,
    )
    assert ok_restore.status_code == 200, ok_restore.text

    vehicles_a = client.get("/api/vehicles", headers=headers_a).json()
    vehicles_b = client.get("/api/vehicles", headers=headers_b).json()
    assert len(vehicles_a) == 1 and vehicles_a[0]["plate"] == "34 AAA 001"
    assert len(vehicles_b) == 1 and vehicles_b[0]["plate"] == "06 BBB 002"

    # 6. KURUM ONBOARDING, SUBDOMAIN/SLUG GİRİŞİ VE DONDURULAN KURUM KİLİDİ TESTİ
def test_tenant_onboarding_subdomain_login_and_suspension(monkeypatch):
    monkeypatch.setattr(app_config, "PLATFORM_ADMIN_KEY", PLATFORM_KEY)
    # İki farklı şirket AYNI 'admin' kullanıcı adıyla açılabilmeli
    r1 = client.post(
        "/api/tenants/onboard",
        headers=PLATFORM_HEADERS,
        json={
            "company_name": "Acme Lojistik",
            "slug": "acme",
            "admin_username": "admin",
            "admin_email": "boss@acme.com",
            "admin_password": "AcmePassword123",
            "admin_full_name": "Ayşe Acme",
        },
    )
    assert r1.status_code == 200, r1.text

    r2 = client.post(
        "/api/tenants/onboard",
        headers=PLATFORM_HEADERS,
        json={
            "company_name": "Beta Filo",
            "slug": "beta",
            "admin_username": "admin",
            "admin_email": "boss@beta.com",
            "admin_password": "BetaPassword123",
            "admin_full_name": "Burak Beta",
        },
    )
    assert r2.status_code == 200, r2.text

    # Kurum kodu verilmeden 'admin' ile giriş -> 400 belirsizlik uyarısı vermeli
    ambiguous = client.post("/api/auth/login", json={"identifier": "admin", "password": "AcmePassword123"})
    assert ambiguous.status_code == 400

    # Body içinde tenant_slug ile giriş -> Acme
    login_acme = client.post(
        "/api/auth/login",
        json={"identifier": "admin", "password": "AcmePassword123", "tenant_slug": "acme"},
    )
    assert login_acme.status_code == 200, login_acme.text
    acme_headers = {"Authorization": f"Bearer {login_acme.json()['access_token']}"}
    assert client.get("/api/tenants/current", headers=acme_headers).json()["slug"] == "acme"

    # Subdomain (Host başlığı) üzerinden giriş -> Beta
    login_beta = client.post(
        "/api/auth/login",
        json={"identifier": "admin", "password": "BetaPassword123"},
        headers={"Host": "beta.ecofleet.com"},
    )
    assert login_beta.status_code == 200, login_beta.text
    beta_headers = {"Authorization": f"Bearer {login_beta.json()['access_token']}"}
    assert client.get("/api/tenants/current", headers=beta_headers).json()["slug"] == "beta"

    # Acme dondurulduğunda aktif token ve yeni giriş anında 403 ile engellenmeli
    db = TestingSessionLocal()
    acme_tenant = db.query(models.Tenant).filter(models.Tenant.slug == "acme").first()
    acme_tenant.is_active = False
    db.commit()
    db.close()

    assert client.get("/api/vehicles", headers=acme_headers).status_code == 403
    assert client.post(
        "/api/auth/login",
        json={"identifier": "admin", "password": "AcmePassword123", "tenant_slug": "acme"},
    ).status_code == 403


# 7. KURUM AÇMA PLATFORM ANAHTARI İLE KORUNUR
def test_platform_onboarding_requires_platform_key(monkeypatch):
    payload = {
        "company_name": "Gamma Filo",
        "slug": "gamma",
        "admin_username": "admin",
        "admin_password": "GammaPassword123",
        "admin_full_name": "Gamze Gamma",
    }
    # Anahtar tanımlı değilse uç nokta kapalıdır
    monkeypatch.setattr(app_config, "PLATFORM_ADMIN_KEY", "")
    assert client.post("/api/tenants/onboard", json=payload, headers=PLATFORM_HEADERS).status_code == 404

    # Anahtar tanımlıyken anahtarsız veya yanlış anahtarlı istek reddedilir
    monkeypatch.setattr(app_config, "PLATFORM_ADMIN_KEY", PLATFORM_KEY)
    assert client.post("/api/tenants/onboard", json=payload).status_code == 403
    assert client.post("/api/tenants/onboard", json=payload, headers={"X-Platform-Key": "yanlis"}).status_code == 403
    assert client.post("/api/tenants/onboard", json=payload, headers=PLATFORM_HEADERS).status_code == 200


def _create_direct(headers, **overrides):
    body = {
        "username": "personel_x",
        "email": "",
        "phone": "",
        "full_name": "Personel X",
        "confirm_full_name": "Personel X",
        "password": "PersonelSifre123",
        "role": "personel",
        "unit": "Merkez",
        "title": "Personel",
    }
    body.update(overrides)
    return client.post("/api/users/create-direct", json=body, headers=headers)


# 8. YETKİLİ ADMİN HESABINI YÖNETEMEZ (VE CROSS-TENANT ADMİN YÖNETİMİ REDDEDİLİR)
def test_yetkili_cannot_manage_admin_accounts():
    admin_data, admin_headers = login_as("admin_a")
    admin_id = admin_data["user"]["id"]

    created = _create_direct(
        admin_headers,
        username="yetkili_a",
        full_name="Yasin Yetkili",
        confirm_full_name="Yasin Yetkili",
        password="YetkiliSifre123",
        role="yetkili",
    )
    assert created.status_code == 200, created.text
    _, yetkili_headers = login_as("yetkili_a", "YetkiliSifre123")

    # Yetkili admin'i pasifleştiremez
    deactivate = client.post(
        f"/api/users/{admin_id}/approve-or-role",
        json={"confirm_full_name": "Ali A", "target_role": "admin", "approve": False},
        headers=yetkili_headers,
    )
    assert deactivate.status_code == 403

    # Yetkili admin'in rolünü düşüremez
    demote = client.post(
        f"/api/users/{admin_id}/approve-or-role",
        json={"confirm_full_name": "Ali A", "target_role": "personel", "approve": True},
        headers=yetkili_headers,
    )
    assert demote.status_code == 403

    # Firma B admin'i, Firma A'nın admin hesabını göremez/yönetemez (404)
    _, headers_b = login_as("admin_b")
    cross = client.post(
        f"/api/users/{admin_id}/approve-or-role",
        json={"confirm_full_name": "Ali A", "target_role": "personel", "approve": False},
        headers=headers_b,
    )
    assert cross.status_code == 404

    # Admin hesabı hâlâ aktif ve yetkisini koruyor
    login_as("admin_a")


# 9. KURUMDA SON AKTİF ADMİN KİLİTLENEMEZ
def test_last_active_admin_cannot_be_demoted_or_deactivated():
    admin_data, admin_headers = login_as("admin_a")
    admin_id = admin_data["user"]["id"]

    # Tek admin kendini düşüremez
    self_demote = client.post(
        f"/api/users/{admin_id}/approve-or-role",
        json={"confirm_full_name": "Ali A", "target_role": "personel", "approve": True},
        headers=admin_headers,
    )
    assert self_demote.status_code == 400

    # İkinci bir admin açılır
    second = _create_direct(
        admin_headers,
        username="admin2_a",
        full_name="Selin A",
        confirm_full_name="Selin A",
        password="Ikinci2024Yonetim",
        role="admin",
    )
    assert second.status_code == 200, second.text
    second_data, second_headers = login_as("admin2_a", "Ikinci2024Yonetim")
    second_id = second_data["user"]["id"]

    # İkinci admin, birinci admin'i pasifleştirebilir (kurumda hâlâ bir aktif admin kalır)
    deactivate_first = client.post(
        f"/api/users/{admin_id}/approve-or-role",
        json={"confirm_full_name": "Ali A", "target_role": "admin", "approve": False},
        headers=second_headers,
    )
    assert deactivate_first.status_code == 200, deactivate_first.text

    # Artık son aktif admin o: kendini pasifleştiremez
    last_admin = client.post(
        f"/api/users/{second_id}/approve-or-role",
        json={"confirm_full_name": "Selin A", "target_role": "admin", "approve": False},
        headers=second_headers,
    )
    assert last_admin.status_code == 400


# 10. ROL DEĞERLERİ WHITELIST İLE SINIRLIDIR
def test_invalid_roles_are_rejected():
    admin_data, admin_headers = login_as("admin_a")
    admin_id = admin_data["user"]["id"]

    bad_direct = _create_direct(admin_headers, username="gecersiz", role="superuser")
    assert bad_direct.status_code == 400

    bad_approval = client.post(
        f"/api/users/{admin_id}/approve-or-role",
        json={"confirm_full_name": "Ali A", "target_role": "superuser", "approve": True},
        headers=admin_headers,
    )
    assert bad_approval.status_code == 422


# 11. KAYIT KURUM KODU ZORUNLU, BAŞVURU YANLIŞ KURUMA DÜŞMEZ, RED MESAJI DOĞRU GELİR
def test_public_registration_requires_tenant_slug_and_rejection_message():
    reg_payload = {
        "username": "ahmet",
        "email": "ahmet@firma-a.com",
        "phone": "5551112233",
        "password": "Kayit2024Guvenli",
        "full_name": "Ahmet Yilmaz",
        "unit": "Saha",
    }
    # Kurum kodu yoksa kayıt reddedilir; tenant_id gönderilse bile varsayılan kuruma düşmez
    assert client.post("/api/auth/register", json={**reg_payload, "tenant_id": 1}).status_code == 400

    # Kurum kodu ile başvuru (firma_1 = Tenant 1)
    reg = client.post("/api/auth/register", json={**reg_payload, "tenant_slug": "firma_1"})
    assert reg.status_code == 200, reg.text

    # Onaylanmamış hesapla giriş yapılamaz
    pending_login = client.post(
        "/api/auth/login",
        json={"identifier": "ahmet", "password": "Kayit2024Guvenli", "tenant_slug": "firma_1"},
    )
    assert pending_login.status_code == 403
    assert "onaylanmamıştır" in pending_login.json()["detail"]

    db = TestingSessionLocal()
    ahmet_id = db.query(models.User).filter(models.User.username == "ahmet").first().id
    db.close()

    # Firma B admin'i, Firma A'nın başvurusunu onaylayamaz (cross-tenant -> 404)
    _, headers_b = login_as("admin_b")
    cross = client.post(
        f"/api/users/{ahmet_id}/approve-or-role",
        json={"confirm_full_name": "Ahmet Yilmaz", "target_role": "personel", "approve": True},
        headers=headers_b,
    )
    assert cross.status_code == 404

    # Firma A admin'i reddeder -> kullanıcı 'reddedildi' mesajı almalı (pasiflik mesajı değil)
    _, headers_a = login_as("admin_a")
    reject = client.post(
        f"/api/users/{ahmet_id}/approve-or-role",
        json={"confirm_full_name": "Ahmet Yilmaz", "target_role": "personel", "approve": False},
        headers=headers_a,
    )
    assert reject.status_code == 200, reject.text
    rejected_login = client.post(
        "/api/auth/login",
        json={"identifier": "ahmet", "password": "Kayit2024Guvenli", "tenant_slug": "firma_1"},
    )
    assert rejected_login.status_code == 403
    assert "reddedilmiştir" in rejected_login.json()["detail"]


# 12. DAĞITIM DOSYALARI ÇALIŞMA ZAMANI PAKETLERİNİ İÇERİR
def test_deployment_files_include_runtime_packages():
    root = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(root, "Dockerfile"), encoding="utf-8") as f:
        dockerfile = f.read()
    assert "COPY services ./services" in dockerfile
    assert "COPY core ./core" in dockerfile
    assert "COPY routers ./routers" in dockerfile
    assert "COPY scripts ./scripts" in dockerfile
    assert "COPY alembic ./alembic" in dockerfile
    assert "postgresql-client" in dockerfile  # pg_dump için
    assert "COPY EcoFleet.API ./EcoFleet.API" in dockerfile
    with open(os.path.join(root, "requirements.txt"), encoding="utf-8") as f:
        requirements = f.read().lower()
    assert "argon2-cffi" in requirements


# 13. TENANT KAPSAMI: ÇAPRAZ KİRACI KAYNAK ERİŞİM MATRİSİ (parametrik)
def _tenant_a_resources():
    _, headers_a = login_as("admin_a")
    veh_id = client.post("/api/vehicles/save", json={"plate": "34 MTX 001"}, headers=headers_a).json()["vehicle"]["id"]
    client.post(
        "/api/modules/create",
        json={"module_key": "faults", "record": {"Plaka": "34 MTX 001", "Durum": "Arızalı"}},
        headers=headers_a,
    )
    mod_id = client.get("/api/modules", headers=headers_a).json()["faults"][0]["id"]
    notif_id = client.get("/api/notifications", headers=headers_a).json()[0]["id"]
    admin_id = login_as("admin_a")[0]["user"]["id"]
    return {"vehicle": veh_id, "module": mod_id, "notification": notif_id, "user": admin_id}


@pytest.mark.parametrize(
    "method,path_tpl,body,params",
    [
        ("POST", "/api/vehicles/save", {"id": "{vehicle}", "plate": "34 MTX 001", "km": "1"}, None),
        ("DELETE", "/api/vehicles/{vehicle}", None, {"confirm_plate": "34MTX001"}),
        ("DELETE", "/api/modules/{module}", None, None),
        ("POST", "/api/notifications/{notification}/toggle-read", None, None),
        ("POST", "/api/users/{user}/approve-or-role",
         {"confirm_full_name": "Ali A", "target_role": "personel", "approve": False}, None),
    ],
)
def test_cross_tenant_resource_matrix(method, path_tpl, body, params):
    ids = _tenant_a_resources()
    _, headers_b = login_as("admin_b")
    _, headers_a = login_as("admin_a")

    path = path_tpl.format(**ids)
    if body is not None:
        body = {k: (ids[v[1:-1]] if isinstance(v, str) and v.startswith("{") else v) for k, v in body.items()}
    resp = client.request(method, path, json=body, params=params, headers=headers_b)
    assert resp.status_code == 404, f"{method} {path} -> {resp.status_code} {resp.text}"

    # Firma B'nin denemesi Firma A'nın kaynağını değiştirmemeli
    assert len(client.get("/api/vehicles", headers=headers_a).json()) == 1
    assert len(client.get("/api/modules", headers=headers_a).json()["faults"]) == 1
    assert client.get("/api/notifications", headers=headers_a).json()[0]["id"] == ids["notification"]


# 14. İSTEK GÖVDESİNDEKİ tenant_id YOK SAYILIR (kurum yalnızca token'dan)
def test_request_body_tenant_id_is_ignored():
    _, headers_a = login_as("admin_a")
    _, headers_b = login_as("admin_b")

    r = client.post("/api/vehicles/save", json={"plate": "34 TID 999", "tenant_id": 2}, headers=headers_a)
    assert r.status_code == 200, r.text
    assert len(client.get("/api/vehicles", headers=headers_a).json()) == 1
    assert len(client.get("/api/vehicles", headers=headers_b).json()) == 0

    created = _create_direct(headers_a, username="gizli_kullanici", tenant_id=2)
    assert created.status_code == 200, created.text
    assert all(u["username"] != "gizli_kullanici" for u in client.get("/api/users", headers=headers_b).json())


# 15. TOKEN KURUMU ile İSTEK ADRESİ (x-tenant-slug) UYUŞMALI
def test_token_must_match_requested_tenant_slug():
    _, headers_a = login_as("admin_a")

    ok = client.get("/api/tenants/current", headers={**headers_a, "x-tenant-slug": "firma_1"})
    assert ok.status_code == 200 and ok.json()["slug"] == "firma_1"

    mismatch = client.get("/api/tenants/current", headers={**headers_a, "x-tenant-slug": "firma_2"})
    assert mismatch.status_code == 403


# 16. STATİK KORUMA: ROUTER'LAR TENANT KAPSAMI DIŞINDA SORGU YAPAMAZ
PRE_AUTH_FUNCTIONS = {"login", "refresh_session", "accept_invitation", "request_password_reset", "confirm_password_reset"}
PLATFORM_FILES = {"platform.py"}  # platform uçları anahtarla korunur ve kurumlar arası çalışır  # kimlik öncesi: kullanıcı/oturum token'dan çözülür


def test_routers_never_query_outside_tenant_scope():
    root = os.path.dirname(os.path.abspath(__file__))
    offenders = []
    for path in glob.glob(os.path.join(root, "routers", "*.py")):
        if os.path.basename(path) in PLATFORM_FILES:
            continue
        with open(path, encoding="utf-8") as f:
            tree = ast.parse(f.read())
        for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
            if fn.name in PRE_AUTH_FUNCTIONS:
                continue
            for node in ast.walk(fn):
                if (isinstance(node, ast.Attribute) and node.attr == "query"
                        and isinstance(node.value, ast.Name) and node.value.id == "db"):
                    offenders.append(f"{os.path.basename(path)}:{fn.name}")
    assert offenders == [], f"Tenant kapsamı dışı db.query kullanımı: {offenders}"


def test_routers_do_not_read_tenant_id_from_payload():
    root = os.path.dirname(os.path.abspath(__file__))
    pattern = re.compile(r'(data|payload|body)\.tenant_id|(payload|data)\.get\(\s*["\']tenant_id')
    offenders = []
    for path in glob.glob(os.path.join(root, "routers", "*.py")):
        with open(path, encoding="utf-8") as f:
            for lineno, line in enumerate(f, 1):
                if pattern.search(line):
                    offenders.append(f"{os.path.basename(path)}:{lineno}")
    assert offenders == [], f"İstek gövdesinden tenant_id okunuyor: {offenders}"


# 17. FAZ 3: VERİTABANI KISITLARI (benzersizlik, CHECK, bileşik yabancı anahtar)
def _expect_ok(obj):
    db = TestingSessionLocal()
    try:
        db.add(obj)
        db.commit()
    finally:
        db.close()


def _expect_violation(obj):
    db = TestingSessionLocal()
    try:
        db.add(obj)
        with pytest.raises(IntegrityError):
            db.commit()
    finally:
        db.rollback()
        db.close()


def _user(**overrides):
    base = dict(
        tenant_id=1, username="kullanici", password_hash="hash", full_name="Test Kullanici",
        role="personel", approval_status="Approved", is_active=True, phone="",
    )
    base.update(overrides)
    return models.User(**base)


def test_daily_km_one_record_per_plate_per_day_per_tenant():
    _expect_ok(models.DailyKmLog(tenant_id=1, plate="34 GUN 1", date_str="2026-01-01",
                                 first_km=10, last_km=20, daily_km_diff=10))
    # Aynı kurum, aynı plaka, aynı gün: reddedilir
    _expect_violation(models.DailyKmLog(tenant_id=1, plate="34 GUN 1", date_str="2026-01-01",
                                        first_km=30, last_km=40, daily_km_diff=10))
    # Başka kurum aynı plaka ve gün için kayıt açabilir
    _expect_ok(models.DailyKmLog(tenant_id=2, plate="34 GUN 1", date_str="2026-01-01",
                                 first_km=1, last_km=2, daily_km_diff=1))


def test_daily_km_numeric_checks_reject_negative_and_inverted_values():
    _expect_violation(models.DailyKmLog(tenant_id=1, plate="34 NEG 1", date_str="2026-01-02", first_km=-1, last_km=5))
    _expect_violation(models.DailyKmLog(tenant_id=1, plate="34 NEG 2", date_str="2026-01-02", first_km=50, last_km=10))
    _expect_violation(models.DailyKmLog(tenant_id=1, plate="34 NEG 3", date_str="2026-01-02",
                                        first_km=5, last_km=10, edit_count=0))
    _expect_ok(models.DailyKmLog(tenant_id=1, plate="34 NEG 4", date_str="2026-01-02",
                                 first_km=5, last_km=10, daily_km_diff=5))


def test_fuel_numeric_checks_reject_negative_values():
    base = dict(tenant_id=1, plate="34 YAK 1", plate_norm="34YAK1", row_hash="h-ok")
    _expect_violation(models.FuelRecord(**{**base, "row_hash": "h-1", "liters": -1.0}))
    _expect_violation(models.FuelRecord(**{**base, "row_hash": "h-2", "total_amount": -5.0}))
    _expect_ok(models.FuelRecord(**{**base, "row_hash": "h-3", "liters": 40.0, "total_amount": 1200.0}))


def test_role_approval_and_plan_are_limited_to_known_values():
    _expect_violation(_user(username="rolsuz", role="superuser"))
    _expect_violation(_user(username="onaysiz", approval_status="Bekliyor"))
    _expect_ok(_user(username="gecerli", role="yetkili", approval_status="Pending"))

    db = TestingSessionLocal()
    try:
        db.add(models.Tenant(name="Plansiz", slug="plansiz", plan="gold", is_active=True))
        with pytest.raises(IntegrityError):
            db.commit()
    finally:
        db.rollback()
        db.close()
    _expect_ok(models.Tenant(name="Pro Kurum", slug="pro-kurum", plan="pro", is_active=True))


def test_phone_is_unique_per_tenant_but_empty_phones_are_allowed():
    _expect_ok(_user(username="tel1", phone="5559990001"))
    # Aynı kurumda aynı telefon: reddedilir
    _expect_violation(_user(username="tel2", phone="5559990001"))
    # Başka kurumda aynı telefon: izinli
    _expect_ok(_user(tenant_id=2, username="tel3", phone="5559990001"))
    # Boş telefonlar birbiriyle çakışmaz
    _expect_ok(_user(username="bos1", phone=""))
    _expect_ok(_user(username="bos2", phone=""))


def test_user_must_belong_to_a_tenant():
    _expect_violation(_user(username="kurumsuz", tenant_id=None))


def test_session_must_belong_to_the_same_tenant_as_its_user():
    db = TestingSessionLocal()
    admin_a = db.query(models.User).filter(models.User.username == "admin_a").first()
    admin_a_id = admin_a.id
    db.close()
    now = datetime.utcnow()

    def session(tenant_id, token):
        return models.UserSession(
            tenant_id=tenant_id, user_id=admin_a_id, refresh_token_hash=token,
            created_at=now, last_used_at=now, expires_at=now + timedelta(days=1),
            absolute_expires_at=now + timedelta(days=30),
        )

    # Kullanıcının kendi kurumuna ait oturum: kabul
    _expect_ok(session(1, "tok-own"))
    # Firma A kullanıcısının Firma B kurumuna bağlı oturumu: reddedilir (bileşik FK)
    _expect_violation(session(2, "tok-cross"))


def test_session_expiry_must_be_after_creation():
    db = TestingSessionLocal()
    admin_a_id = db.query(models.User).filter(models.User.username == "admin_a").first().id
    db.close()
    now = datetime.utcnow()
    _expect_violation(models.UserSession(
        tenant_id=1, user_id=admin_a_id, refresh_token_hash="tok-expired",
        created_at=now, last_used_at=now, expires_at=now, absolute_expires_at=now + timedelta(days=30),
    ))


def test_duplicate_phone_in_same_tenant_returns_409_via_api():
    _, headers_a = login_as("admin_a")
    first = _create_direct(headers_a, username="telefonlu1", phone="5551230001")
    assert first.status_code == 200, first.text
    # Aynı kurumda aynı telefon: istemciye 409 (iç hata ayrıntısı yok)
    dup = _create_direct(headers_a, username="telefonlu2", phone="5551230001")
    assert dup.status_code == 409
    assert "Lütfen" in dup.json()["detail"] or "tekrar" in dup.json()["detail"]
    assert "sqlalchemy" not in dup.text.lower()
    # Başka kurum aynı telefonla açabilir
    _, headers_b = login_as("admin_b")
    other = _create_direct(headers_b, username="telefonlu3", phone="5551230001")
    assert other.status_code == 200, other.text


def test_integrity_checker_reports_violations_in_legacy_database(tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "check_integrity", os.path.join(os.path.dirname(os.path.abspath(__file__)), "scripts", "check_integrity.py")
    )
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)

    # Yeni kurulum: temiz, ihlal yok
    clean_engine = create_engine(f"sqlite:///{(tmp_path / 'clean.db').as_posix()}")
    models.Base.metadata.create_all(bind=clean_engine)
    assert all(not count for _, count, _ in checker.run_checks(clean_engine) if count is not None)

    # Eski kurulum simülasyonu: kısıtlar yokken yazılmış ihlalli veri
    legacy_engine = create_engine(f"sqlite:///{(tmp_path / 'legacy.db').as_posix()}")

    @event.listens_for(legacy_engine, "connect")
    def _relax(dbapi_connection, _record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA ignore_check_constraints=ON")
        cursor.close()

    models.Base.metadata.create_all(bind=legacy_engine)
    with legacy_engine.begin() as connection:
        connection.execute(text("DROP INDEX uq_user_tenant_phone"))
    db = sessionmaker(bind=legacy_engine)()
    db.add(models.Tenant(id=1, name="Eski", slug="eski", plan="gold", is_active=True))
    db.add(_user(username="eski1", phone="5550001111"))
    db.add(_user(username="eski2", phone="5550001111"))
    db.add(_user(username="eski3", role="superuser"))
    db.add(models.DailyKmLog(tenant_id=1, plate="34 ESK 1", date_str="2026-03-01", first_km=-4, last_km=2, daily_km_diff=0))
    db.commit()
    db.close()

    results = {label: count for label, count, _ in checker.run_checks(legacy_engine) if count is not None}
    assert results["aynı kurumda aynı telefon (boş olmayan)"] == 1
    assert results["geçersiz kullanıcı rolü"] == 1
    assert results["geçersiz kurum planı"] == 1
    assert results["günlük KM: negatif değer, son KM < ilk KM veya edit_count < 1"] == 1
    assert checker.main(["--url", f"sqlite:///{(tmp_path / 'legacy.db').as_posix()}"]) == 1
    assert checker.main(["--url", f"sqlite:///{(tmp_path / 'clean.db').as_posix()}"]) == 0


# 18. ARAÇ SAYISAL ALANLARI: DOĞRULAMA, NORMALİZASYON VE TOPLU İÇE AKTARMA ATOMİKLİĞİ
def test_vehicle_numeric_fields_are_validated_and_normalized():
    _, headers_a = login_as("admin_a")

    assert client.post("/api/vehicles/save", json={"plate": "34 SAY 1", "km": "-5"}, headers=headers_a).status_code == 400
    assert client.post("/api/vehicles/save", json={"plate": "34 SAY 2", "km": "abc"}, headers=headers_a).status_code == 400
    assert client.post("/api/vehicles/save", json={"plate": "34 SAY 3", "mtvAmount": "-1"}, headers=headers_a).status_code == 400

    ok = client.post("/api/vehicles/save", json={"plate": "34 SAY 4", "km": "1.234,5"}, headers=headers_a)
    assert ok.status_code == 200, ok.text
    stored = [v for v in client.get("/api/vehicles", headers=headers_a).json() if v["plate"] == "34 SAY 4"][0]
    assert stored["km"] == "1234.5"

    empty = client.post("/api/vehicles/save", json={"plate": "34 SAY 5", "km": ""}, headers=headers_a)
    assert empty.status_code == 200, empty.text


def test_personnel_cannot_save_negative_km_on_assigned_vehicle():
    _, headers_a = login_as("admin_a")
    assert _create_direct(headers_a, username="personel_km").status_code == 200
    vid = client.post(
        "/api/vehicles/save",
        json={"plate": "34 PRS 1", "responsible": "Personel X", "km": "100"},
        headers=headers_a,
    ).json()["vehicle"]["id"]

    _, personel_headers = login_as("personel_km", "PersonelSifre123")
    bad = client.post("/api/vehicles/save", json={"id": vid, "km": "-1"}, headers=personel_headers)
    assert bad.status_code == 400
    good = client.post("/api/vehicles/save", json={"id": vid, "km": "250"}, headers=personel_headers)
    assert good.status_code == 200, good.text


def test_bulk_import_rejects_whole_batch_on_one_invalid_row():
    _, headers_a = login_as("admin_a")
    bulk = client.post(
        "/api/vehicles/bulk-upsert",
        json={"rows": [{"plate": "34 BLK 1", "km": "100"}, {"plate": "34 BLK 2", "km": "-3"}]},
        headers=headers_a,
    )
    assert bulk.status_code == 400
    assert "2. satır" in bulk.json()["detail"]
    # Hiçbir satır yazılmamış olmalı (atomiklik)
    assert client.get("/api/vehicles", headers=headers_a).json() == []


def test_legacy_invalid_km_value_does_not_crash_updates():
    _, headers_a = login_as("admin_a")
    vid = client.post("/api/vehicles/save", json={"plate": "34 ESK 9", "km": "10"}, headers=headers_a).json()["vehicle"]["id"]
    db = TestingSessionLocal()
    db.query(models.Vehicle).filter(models.Vehicle.id == vid).update({"km": "eski-bozuk-deger"})
    db.commit()
    db.close()

    # Eski bozuk kayıt güncellenebilmeli (500 yerine geçerli bir yanıt)
    resp = client.post("/api/vehicles/save", json={"id": vid, "plate": "34 ESK 9", "km": "20"}, headers=headers_a)
    assert resp.status_code == 200, resp.text


# 19. FAZ 4: PLATFORM YÖNETİMİ, KURUM YAŞAM DÖNGÜSÜ
@pytest.fixture
def platform_enabled(monkeypatch):
    monkeypatch.setattr(app_config, "PLATFORM_ADMIN_KEY", PLATFORM_KEY)


def _user_id(username, password="PersonelSifre123"):
    return client.post("/api/auth/login", json={"identifier": username, "password": password}).json()["user"]["id"]


def test_platform_endpoints_require_key(platform_enabled, monkeypatch):
    monkeypatch.setattr(app_config, "PLATFORM_ADMIN_KEY", "")
    assert client.get("/api/platform/tenants", headers=PLATFORM_HEADERS).status_code == 404
    monkeypatch.setattr(app_config, "PLATFORM_ADMIN_KEY", PLATFORM_KEY)
    assert client.get("/api/platform/tenants").status_code == 403
    assert client.get("/api/platform/tenants", headers={"X-Platform-Key": "yanlis"}).status_code == 403
    listed = client.get("/api/platform/tenants", headers=PLATFORM_HEADERS)
    assert listed.status_code == 200
    assert {t["slug"] for t in listed.json()} == {"firma_1", "firma_2"}
    assert all(t["status"] == "aktif" for t in listed.json())


def test_tenant_suspension_blocks_access_and_refresh_until_reactivated(platform_enabled):
    login_a, headers_a = login_as("admin_a")
    refresh = login_a["refresh_token"]

    assert client.post("/api/platform/tenants/1/suspend", headers=PLATFORM_HEADERS).status_code == 200
    assert client.get("/api/vehicles", headers=headers_a).status_code == 403
    assert client.post("/api/auth/login", json={"identifier": "admin_a", "password": "GucluSifre123"}).status_code == 403
    assert client.post("/api/auth/refresh", json={"refresh_token": refresh}).status_code == 403

    # Diğer kurum etkilenmez
    _, headers_b = login_as("admin_b")
    assert client.get("/api/vehicles", headers=headers_b).status_code == 200

    assert client.post("/api/platform/tenants/1/reactivate", headers=PLATFORM_HEADERS).status_code == 200
    assert client.get("/api/vehicles", headers=headers_a).status_code == 200
    assert client.post("/api/auth/refresh", json={"refresh_token": refresh}).status_code == 200


def test_archived_tenant_is_final_and_cannot_be_reactivated(platform_enabled):
    assert client.post("/api/platform/tenants/2/archive", headers=PLATFORM_HEADERS).status_code == 200
    assert client.post("/api/platform/tenants/2/reactivate", headers=PLATFORM_HEADERS).status_code == 400
    assert client.post("/api/platform/tenants/2/suspend", headers=PLATFORM_HEADERS).status_code == 400
    assert client.post("/api/platform/tenants/2/archive", headers=PLATFORM_HEADERS).status_code == 400
    assert client.post("/api/auth/login", json={"identifier": "admin_b", "password": "GucluSifre123"}).status_code == 403
    listed = {t["slug"]: t["status"] for t in client.get("/api/platform/tenants", headers=PLATFORM_HEADERS).json()}
    assert listed["firma_2"] == "arşivlendi"


def test_purge_requires_retention_slug_confirmation_and_writes_archive(platform_enabled, tmp_path, monkeypatch):
    monkeypatch.setattr(app_config, "BACKUP_DIR", str(tmp_path))
    _, headers_a = login_as("admin_a")
    _, headers_b = login_as("admin_b")
    assert client.post("/api/vehicles/save", json={"plate": "34 KIS 1"}, headers=headers_a).status_code == 200
    assert client.post("/api/vehicles/save", json={"plate": "06 KIS 2"}, headers=headers_b).status_code == 200
    assert _create_direct(headers_b, username="kis_personel").status_code == 200
    invite = client.post("/api/users/invitations", headers=headers_b,
                         json={"email": "davet@firma-b.com", "full_name": "Davetli B", "role": "personel"})
    assert invite.status_code == 200

    assert client.post("/api/platform/tenants/2/archive", headers=PLATFORM_HEADERS).status_code == 200

    # Bekleme süresi dolmadan silinemez
    early = client.post("/api/platform/tenants/2/purge", headers=PLATFORM_HEADERS, json={"confirm_slug": "firma_2"})
    assert early.status_code == 400
    assert "gün sonra" in early.json()["detail"]

    # Arşiv süresini geçmiş gibi ayarla
    db = TestingSessionLocal()
    db.query(models.Tenant).filter(models.Tenant.id == 2).update(
        {"archived_at": datetime.utcnow() - timedelta(days=40)})
    db.commit()
    db.close()

    wrong = client.post("/api/platform/tenants/2/purge", headers=PLATFORM_HEADERS, json={"confirm_slug": "firma_1"})
    assert wrong.status_code == 400

    purged = client.post("/api/platform/tenants/2/purge", headers=PLATFORM_HEADERS, json={"confirm_slug": "firma_2"})
    assert purged.status_code == 200, purged.text
    archive_file = purged.json()["archive_file"]
    assert os.path.exists(archive_file)
    archive = backup_mod.read_encrypted_json(archive_file)
    assert archive["tenant"]["slug"] == "firma_2"
    assert len(archive["tables"]["vehicles"]) == 1
    assert all("password_hash" not in row for row in archive["tables"]["users"])

    db = TestingSessionLocal()
    assert db.query(models.Tenant).filter(models.Tenant.id == 2).first() is None
    assert db.query(models.Vehicle).filter(models.Vehicle.tenant_id == 2).count() == 0
    assert db.query(models.User).filter(models.User.tenant_id == 2).count() == 0
    assert db.query(models.UserInvitation).filter(models.UserInvitation.tenant_id == 2).count() == 0
    assert db.query(models.UserSession).filter(models.UserSession.tenant_id == 2).count() == 0
    assert db.query(models.PlatformAuditLog).filter(models.PlatformAuditLog.action == "KURUM_KALICI_SILINDI").count() == 1
    db.close()

    # Firma A verisi etkilenmez
    assert len(client.get("/api/vehicles", headers=headers_a).json()) == 1


def test_user_suspension_revokes_sessions_and_blocks_login_until_reactivated(platform_enabled):
    _, headers_a = login_as("admin_a")
    assert _create_direct(headers_a, username="yasam_p", full_name="Yasam P", confirm_full_name="Yasam P",
                          password="YasamSifre123").status_code == 200
    personel_login, personel_headers = login_as("yasam_p", "YasamSifre123")
    uid = personel_login["user"]["id"]
    personel_refresh = personel_login["refresh_token"]

    suspend = client.post(f"/api/users/{uid}/status", headers=headers_a,
                          json={"action": "suspend", "confirm_full_name": "Yasam P"})
    assert suspend.status_code == 200, suspend.text
    # Askıya alma oturumları da kapatır: erişim token'ı ve yenileme anahtarı artık geçersiz
    assert client.get("/api/vehicles", headers=personel_headers).status_code == 401
    assert client.post("/api/auth/refresh", json={"refresh_token": personel_refresh}).status_code == 401
    blocked = client.post("/api/auth/login", json={"identifier": "yasam_p", "password": "YasamSifre123"})
    assert blocked.status_code == 403 and "askıya" in blocked.json()["detail"]

    assert client.post(f"/api/users/{uid}/status", headers=headers_a,
                       json={"action": "reactivate", "confirm_full_name": "Yasam P"}).status_code == 200
    assert client.post("/api/auth/login", json={"identifier": "yasam_p", "password": "YasamSifre123"}).status_code == 200


def test_deactivated_user_is_permanent_and_username_stays_reserved():
    _, headers_a = login_as("admin_a")
    assert _create_direct(headers_a, username="pasif_p", full_name="Pasif P", confirm_full_name="Pasif P").status_code == 200
    uid = _user_id("pasif_p")

    deactivate = client.post(f"/api/users/{uid}/status", headers=headers_a,
                             json={"action": "deactivate", "confirm_full_name": "Pasif P"})
    assert deactivate.status_code == 200, deactivate.text
    assert client.post(f"/api/users/{uid}/status", headers=headers_a,
                       json={"action": "reactivate", "confirm_full_name": "Pasif P"}).status_code == 400
    reapprove = client.post(f"/api/users/{uid}/approve-or-role", headers=headers_a,
                            json={"confirm_full_name": "Pasif P", "target_role": "personel", "approve": True})
    assert reapprove.status_code == 400
    login = client.post("/api/auth/login", json={"identifier": "pasif_p", "password": "PersonelSifre123"})
    assert login.status_code == 403 and "pasif" in login.json()["detail"]
    # Kullanıcı adı pasif hesapta da rezerve kalır
    assert _create_direct(headers_a, username="pasif_p").status_code == 400


def test_user_status_guards_self_role_tenant_and_name_confirmation():
    admin_a_id = _user_id("admin_a", "GucluSifre123")
    _, headers_a = login_as("admin_a")
    _, headers_b = login_as("admin_b")

    # Kendi hesabını askıya alamaz
    assert client.post(f"/api/users/{admin_a_id}/status", headers=headers_a,
                       json={"action": "suspend", "confirm_full_name": "Ali A"}).status_code == 400
    # Yanlış isim doğrulaması
    assert client.post(f"/api/users/{admin_a_id}/status", headers=headers_a,
                       json={"action": "suspend", "confirm_full_name": "Yanlis Ad"}).status_code == 400
    # Firma B, Firma A kullanıcısını yönetemez
    assert client.post(f"/api/users/{admin_a_id}/status", headers=headers_b,
                       json={"action": "suspend", "confirm_full_name": "Ali A"}).status_code == 404

    # Yetkili admin hesabını askıya alamaz
    assert _create_direct(headers_a, username="yetkili_s", full_name="Yetkili S", confirm_full_name="Yetkili S",
                          role="yetkili").status_code == 200
    _, yetkili_headers = login_as("yetkili_s", "PersonelSifre123")
    assert client.post(f"/api/users/{admin_a_id}/status", headers=yetkili_headers,
                       json={"action": "suspend", "confirm_full_name": "Ali A"}).status_code == 403

    # İkinci admin birincisini askıya alabilir
    assert _create_direct(headers_a, username="admin2_s", full_name="Admin S", confirm_full_name="Admin S",
                          role="admin", password="Ikinci2024Yonetim").status_code == 200
    _, admin2_headers = login_as("admin2_s", "Ikinci2024Yonetim")
    assert client.post(f"/api/users/{admin_a_id}/status", headers=admin2_headers,
                       json={"action": "suspend", "confirm_full_name": "Ali A"}).status_code == 200
    assert client.post("/api/auth/login", json={"identifier": "admin_a", "password": "GucluSifre123"}).status_code == 403


def test_role_change_does_not_reactivate_a_suspended_user():
    _, headers_a = login_as("admin_a")
    assert _create_direct(headers_a, username="askili_r", full_name="Askili R", confirm_full_name="Askili R").status_code == 200
    uid = _user_id("askili_r")
    assert client.post(f"/api/users/{uid}/status", headers=headers_a,
                       json={"action": "suspend", "confirm_full_name": "Askili R"}).status_code == 200

    change = client.post(f"/api/users/{uid}/approve-or-role", headers=headers_a,
                         json={"confirm_full_name": "Askili R", "target_role": "yetkili", "approve": True})
    assert change.status_code == 200, change.text
    blocked = client.post("/api/auth/login", json={"identifier": "askili_r", "password": "PersonelSifre123"})
    assert blocked.status_code == 403 and "askıya" in blocked.json()["detail"]


def test_invitation_is_single_use_hashed_expiring_and_tenant_aware(platform_enabled):
    _, headers_a = login_as("admin_a")
    created = client.post("/api/users/invitations", headers=headers_a,
                          json={"email": "Davetli@Firma-A.com", "full_name": "Davetli A", "role": "personel", "unit": "Saha"})
    assert created.status_code == 200, created.text
    token = created.json()["invite_token"]

    # Düz metin token veritabanında yok; e-posta normalize edildi
    db = TestingSessionLocal()
    row = db.query(models.UserInvitation).filter(models.UserInvitation.email == "davetli@firma-a.com").first()
    assert row is not None and row.token_hash != token
    db.close()

    accepted = client.post("/api/auth/invitations/accept", json={
        "token": token, "username": "davetli_a", "password": "DavetSifre123", "phone": "5551110000",
    })
    assert accepted.status_code == 200, accepted.text
    login = client.post("/api/auth/login", json={"identifier": "davetli_a", "password": "DavetSifre123"})
    assert login.status_code == 200 and login.json()["user"]["role"] == "personel"

    # Tek kullanımlık
    reuse = client.post("/api/auth/invitations/accept", json={
        "token": token, "username": "davetli_b", "password": "DavetSifre123",
    })
    assert reuse.status_code == 400

    # Yetkili, admin rolünde davet oluşturamaz
    assert _create_direct(headers_a, username="yetkili_d", full_name="Yetkili D", confirm_full_name="Yetkili D",
                          role="yetkili").status_code == 200
    _, yetkili_headers = login_as("yetkili_d", "PersonelSifre123")
    assert client.post("/api/users/invitations", headers=yetkili_headers,
                       json={"email": "d4@firma-a.com", "full_name": "Admin D", "role": "admin"}).status_code == 403
    # Geçersiz rol şema doğrulamasında reddedilir
    assert client.post("/api/users/invitations", headers=headers_a,
                       json={"email": "d5@firma-a.com", "full_name": "Hatali", "role": "superuser"}).status_code == 422

    # Süresi dolmuş davet
    expired = client.post("/api/users/invitations", headers=headers_a,
                          json={"email": "d2@firma-a.com", "full_name": "Suresi Dolan", "role": "personel"}).json()
    db = TestingSessionLocal()
    db.query(models.UserInvitation).filter(models.UserInvitation.token_hash == hash_token(expired["invite_token"])).update(
        {"created_at": datetime.utcnow() - timedelta(days=3), "expires_at": datetime.utcnow() - timedelta(hours=1)})
    db.commit()
    db.close()
    assert client.post("/api/auth/invitations/accept", json={
        "token": expired["invite_token"], "username": "gec", "password": "DavetSifre123"}).status_code == 400

    # Kurum askıdayken davet kabul edilmez
    pending = client.post("/api/users/invitations", headers=headers_a,
                          json={"email": "d3@firma-a.com", "full_name": "Beklemede", "role": "personel"}).json()
    assert client.post("/api/platform/tenants/1/suspend", headers=PLATFORM_HEADERS).status_code == 200
    assert client.post("/api/auth/invitations/accept", json={
        "token": pending["invite_token"], "username": "bekleyen", "password": "DavetSifre123"}).status_code == 403
    client.post("/api/platform/tenants/1/reactivate", headers=PLATFORM_HEADERS)


def test_user_seat_quota_by_plan_is_enforced_and_freed_by_deactivation(monkeypatch):
    monkeypatch.setitem(plans.PLAN_LIMITS, "demo", {"users": 2, "vehicles": 50})
    _, headers_a = login_as("admin_a")  # 1 koltuk
    assert _create_direct(headers_a, username="kota_1").status_code == 200  # 2 koltuk
    blocked = _create_direct(headers_a, username="kota_2")
    assert blocked.status_code == 403 and "kotası" in blocked.json()["detail"]
    invite = client.post("/api/users/invitations", headers=headers_a,
                         json={"email": "kota@firma-a.com", "full_name": "Kota Davet", "role": "personel"})
    assert invite.status_code == 403

    uid = _user_id("kota_1")
    deactivated = client.post(f"/api/users/{uid}/status", headers=headers_a,
                              json={"action": "deactivate", "confirm_full_name": "Personel X"})
    assert deactivated.status_code == 200, deactivated.text
    assert _create_direct(headers_a, username="kota_2").status_code == 200


def test_vehicle_quota_blocks_new_records_and_bulk_import_is_atomic(monkeypatch):
    monkeypatch.setitem(plans.PLAN_LIMITS, "demo", {"users": 5, "vehicles": 2})
    _, headers_a = login_as("admin_a")
    first = client.post("/api/vehicles/save", json={"plate": "34 QK 1"}, headers=headers_a)
    assert first.status_code == 200
    assert client.post("/api/vehicles/save", json={"plate": "34 QK 2"}, headers=headers_a).status_code == 200
    third = client.post("/api/vehicles/save", json={"plate": "34 QK 3"}, headers=headers_a)
    assert third.status_code == 403 and "kotası" in third.json()["detail"]

    # Mevcut aracı güncellemek kotaya takılmaz
    upd = client.post("/api/vehicles/save", json={"id": first.json()["vehicle"]["id"], "plate": "34 QK 1", "km": "5"},
                      headers=headers_a)
    assert upd.status_code == 200

    # Yeni iki satır birden eklenemez; hiçbir satır yazılmaz
    bulk = client.post("/api/vehicles/bulk-upsert", headers=headers_a,
                       json={"rows": [{"plate": "34 QK 3"}, {"plate": "34 QK 4"}]})
    assert bulk.status_code == 403
    assert len(client.get("/api/vehicles", headers=headers_a).json()) == 2

    # Yalnızca mevcut plakaları güncelleyen toplu işlem kotaya takılmaz
    ok_bulk = client.post("/api/vehicles/bulk-upsert", headers=headers_a,
                          json={"rows": [{"plate": "34 QK 1", "km": "9"}]})
    assert ok_bulk.status_code == 200, ok_bulk.text


# 20. FAZ 5: YETKİ MATRİSİ (rol x uç), ALAN DÜZEYİ KURALI VE KAPSAM TESTLERİ
def _roster(platform=None):
    _, headers_a = login_as("admin_a")
    assert _create_direct(headers_a, username="yetkili_m", full_name="Yetkili M", confirm_full_name="Yetkili M",
                          role="yetkili").status_code == 200
    assert _create_direct(headers_a, username="personel_m", full_name="Personel M", confirm_full_name="Personel M").status_code == 200
    _, yetkili = login_as("yetkili_m", "PersonelSifre123")
    _, personel = login_as("personel_m", "PersonelSifre123")
    own = client.post("/api/vehicles/save", json={"plate": "34 RS 1", "responsible": "Personel M", "brand": "Eski"},
                      headers=headers_a).json()["vehicle"]["id"]
    other = client.post("/api/vehicles/save", json={"plate": "34 RS 2", "responsible": "Baska Biri"},
                        headers=headers_a).json()["vehicle"]["id"]
    return {"admin": headers_a, "yetkili": yetkili, "personel": personel, "own": own, "other": other,
            "personel_id": _user_id("personel_m"), "yetkili_id": _user_id("yetkili_m")}


def test_vehicle_permission_matrix():
    r = _roster()
    assert client.get("/api/vehicles", headers=r["personel"]).status_code == 200
    assert client.get("/api/vehicles", headers=r["yetkili"]).status_code == 200

    # Yeni araç kartı: yalnızca yetkili ve admin
    assert client.post("/api/vehicles/save", json={"plate": "34 N 1"}, headers=r["personel"]).status_code == 403
    assert client.post("/api/vehicles/save", json={"plate": "34 N 2"}, headers=r["yetkili"]).status_code == 200
    assert client.post("/api/vehicles/save", json={"plate": "34 N 3"}, headers=r["admin"]).status_code == 200

    # Zimmetli araçta izinli alan: personel de yapabilir
    assert client.post("/api/vehicles/save", json={"id": r["own"], "km": "300"}, headers=r["personel"]).status_code == 200
    # Zimmetli olmayan araç: personel yapamaz
    assert client.post("/api/vehicles/save", json={"id": r["other"], "km": "5"}, headers=r["personel"]).status_code == 403
    assert client.post("/api/vehicles/save", json={"id": r["other"], "plate": "34 RS 2", "km": "6"}, headers=r["yetkili"]).status_code == 200

    # Silme: yalnızca yetkili ve admin
    d1 = client.post("/api/vehicles/save", json={"plate": "34 D 1"}, headers=r["admin"]).json()["vehicle"]["id"]
    d2 = client.post("/api/vehicles/save", json={"plate": "34 D 2"}, headers=r["admin"]).json()["vehicle"]["id"]
    d3 = client.post("/api/vehicles/save", json={"plate": "34 D 3"}, headers=r["admin"]).json()["vehicle"]["id"]
    assert client.delete(f"/api/vehicles/{d1}", params={"confirm_plate": "34D1"}, headers=r["personel"]).status_code == 403
    assert client.delete(f"/api/vehicles/{d2}", params={"confirm_plate": "34D2"}, headers=r["yetkili"]).status_code == 200
    assert client.delete(f"/api/vehicles/{d3}", params={"confirm_plate": "34D3"}, headers=r["admin"]).status_code == 200

    # Toplu içe aktarma: yalnızca yetkili ve admin
    assert client.post("/api/vehicles/bulk-upsert", json={"rows": [{"plate": "34 B 9"}]},
                       headers=r["personel"]).status_code == 403
    assert client.post("/api/vehicles/bulk-upsert", json={"rows": [{"plate": "34 B 1"}]},
                       headers=r["yetkili"]).status_code == 200


def test_personnel_field_level_rule_ignores_non_field_changes():
    r = _roster()
    # 'brand' personelin izinli alanları arasında değil: değişiklik yok sayılır
    client.post("/api/vehicles/save", json={"id": r["own"], "brand": "Degisti", "km": "410"}, headers=r["personel"])
    vehicle = [v for v in client.get("/api/vehicles", headers=r["admin"]).json() if v["id"] == r["own"]][0]
    assert vehicle["brand"] == "Eski"
    assert vehicle["km"] == "410"


def test_module_permission_matrix(monkeypatch):
    r = _roster()
    record = {"Plaka": "34 RS 1", "Durum": "Arızalı", "Açıklama": "Test"}
    assert client.post("/api/modules/create", json={"module_key": "faults", "record": record}, headers=r["personel"]).status_code == 200
    other_record = {"Plaka": "34 RS 1", "Durum": "Arızalı", "Açıklama": "Yetkili kaydı"}
    assert client.post("/api/modules/create", json={"module_key": "faults", "record": other_record}, headers=r["yetkili"]).status_code == 200
    assert client.get("/api/modules", headers=r["personel"]).status_code == 200

    bulk = {"module_key": "faults", "rows": [{"Plaka": "34 RS 1", "Durum": "Arızalı"}]}
    assert client.post("/api/modules/bulk-import", json=bulk, headers=r["personel"]).status_code == 403
    assert client.post("/api/modules/bulk-import", json=bulk, headers=r["yetkili"]).status_code == 200

    faults = client.get("/api/modules", headers=r["admin"]).json()["faults"]
    ids = [f["id"] for f in faults]
    assert client.delete(f"/api/modules/{ids[0]}", headers=r["personel"]).status_code == 403
    assert client.delete(f"/api/modules/{ids[0]}", headers=r["yetkili"]).status_code == 200


def test_notification_user_and_audit_permission_matrix(tmp_path, monkeypatch):
    monkeypatch.setattr(admin_router, "BACKUP_DIR", str(tmp_path))
    # Bu test izin matrisini sınar; kota (Faz 4) ayrıca test edilir
    monkeypatch.setitem(plans.PLAN_LIMITS, "demo", {"users": 50, "vehicles": 50})
    r = _roster()
    assert client.get("/api/notifications", headers=r["personel"]).status_code == 403
    assert client.get("/api/notifications", headers=r["yetkili"]).status_code == 200

    assert client.get("/api/users", headers=r["personel"]).status_code == 403
    assert client.get("/api/users", headers=r["yetkili"]).status_code == 200

    def create(headers, username, role):
        return _create_direct(headers, username=username, full_name=username.title(), confirm_full_name=username.title(), role=role)

    assert create(r["personel"], "mat_p1", "personel").status_code == 403
    assert create(r["yetkili"], "mat_y1", "personel").status_code == 200
    # Yetkili admin rolü atayamaz (user:assign_admin yalnızca admin'de)
    assert create(r["yetkili"], "mat_y2", "admin").status_code == 403
    assert create(r["admin"], "mat_a1", "admin").status_code == 200

    invite = {"email": "mat@firma-a.com", "full_name": "Mat Davet", "role": "personel"}
    assert client.post("/api/users/invitations", json=invite, headers=r["personel"]).status_code == 403
    assert client.post("/api/users/invitations", json={**invite, "email": "mat2@firma-a.com"},
                       headers=r["yetkili"]).status_code == 200

    # Personel başkasının hesabını askıya alamaz
    assert client.post(f"/api/users/{r['yetkili_id']}/status", headers=r["personel"],
                       json={"action": "suspend", "confirm_full_name": "Yetkili M"}).status_code == 403

    assert client.get("/api/logs/audit", headers=r["personel"]).status_code == 403
    assert client.get("/api/logs/audit", headers=r["yetkili"]).status_code == 403
    assert client.get("/api/logs/audit", headers=r["admin"]).status_code == 200

    assert client.post("/api/admin/backup-database", headers=r["yetkili"]).status_code == 403
    assert client.post("/api/admin/backup-database", headers=r["admin"]).status_code == 200
    assert client.get("/api/tenant/backup", headers=r["yetkili"]).status_code == 403
    assert client.get("/api/tenant/backup", headers=r["admin"]).status_code == 200
    assert client.post("/api/tenant/restore", json={"checksum": "x", "data": {}, "confirm": False},
                       headers=r["yetkili"]).status_code == 403
    assert client.post("/api/tenant/restore", json={"checksum": "x", "data": {}, "confirm": False},
                       headers=r["admin"]).status_code == 400


def test_read_only_endpoints_are_open_to_every_role():
    r = _roster()
    for role in ("personel", "yetkili", "admin"):
        assert client.get("/api/daily-km", headers=r[role]).status_code == 200
        assert client.get("/api/tenants/current", headers=r[role]).status_code == 200


def _route_permission_calls(dependant):
    for sub in dependant.dependencies:
        yield sub.call
        yield from _route_permission_calls(sub)


SELF_SERVICE_ENDPOINTS = {"logout", "logout_all_devices", "change_password", "list_sessions", "revoke_session"}  # yalnızca kendi oturumu/hesabı
PUBLIC_ENDPOINTS = {"login", "refresh_session", "register_account", "accept_invitation",
                    "resolve_tenant_public", "onboard_tenant",
                    "request_password_reset", "confirm_password_reset"}  # kimlik öncesi veya platform anahtarı


def test_every_route_is_guarded_by_a_permission_or_explicitly_public():
    modules = [admin_router, auth_router_module(), modules_router, notif_router, tenants_router2, users_router, vehicles_router]
    unguarded = []
    seen_public = set()
    for module in modules:
        for route in module.router.routes:
            if not isinstance(route, APIRoute):
                continue
            name = route.endpoint.__name__
            calls = list(_route_permission_calls(route.dependant))
            has_permission_guard = any(getattr(c, "required_permissions", None) for c in calls)
            if name in PUBLIC_ENDPOINTS:
                seen_public.add(name)
                continue
            if name in SELF_SERVICE_ENDPOINTS:
                continue
            if not has_permission_guard:
                unguarded.append(f"{module.__name__}.{name} {sorted(route.methods)} {route.path}")
    assert unguarded == [], f"İzinsiz uç(lar): {unguarded}"
    assert seen_public == PUBLIC_ENDPOINTS, f"Kamuya açık listesi güncel değil: {PUBLIC_ENDPOINTS - seen_public}"


def auth_router_module():
    from routers import auth as auth_module
    return auth_module


def test_permission_matrix_document_matches_code():
    root = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(root, "docs", "YETKI_MATRISI.md"), encoding="utf-8") as handle:
        documented = handle.read().replace("\r\n", "\n")
    assert documented == perms.render_matrix_markdown(), "docs/YETKI_MATRISI.md kodla uyuşmuyor; yeniden üretin."


# 22. FAZ 6: SaaS OTURUM SİSTEMİ (yeniden kullanım tespiti, hareketsizlik, mutlak ömür, oturum listesi, sınır)
def _bearer(token):
    return {"Authorization": f"Bearer {token}"}


def _session_row_by_refresh(raw_refresh):
    db = TestingSessionLocal()
    row = db.query(models.UserSession).filter(models.UserSession.refresh_token_hash == hash_token(raw_refresh)).first()
    result = (row.id, row.absolute_expires_at, row.expires_at, row.last_used_at, row.created_at) if row else None
    db.close()
    return result


def _age_sessions(**fields):
    db = TestingSessionLocal()
    db.query(models.UserSession).update(fields, synchronize_session=False)
    db.commit()
    db.close()


def test_refresh_reuse_detection_revokes_the_whole_session():
    first = client.post("/api/auth/login", json={"identifier": "admin_a", "password": "GucluSifre123"}).json()
    rotated = client.post("/api/auth/refresh", json={"refresh_token": first["refresh_token"]})
    assert rotated.status_code == 200
    # Çalınmış eski token tekrar kullanılır
    replay = client.post("/api/auth/refresh", json={"refresh_token": first["refresh_token"]})
    assert replay.status_code == 401 and "güvenlik" in replay.json()["detail"]
    # Meşru sahibin yeni token'ları da artık geçersiz
    assert client.post("/api/auth/refresh", json={"refresh_token": rotated.json()["refresh_token"]}).status_code == 401
    assert client.get("/api/vehicles", headers=_bearer(rotated.json()["access_token"])).status_code == 401
    # Aynı kullanıcının ayrı bir oturumu etkilenmez
    other = client.post("/api/auth/login", json={"identifier": "admin_a", "password": "GucluSifre123"}).json()
    assert client.get("/api/vehicles", headers=_bearer(other["access_token"])).status_code == 200


def test_idle_timeout_ends_session_without_activity():
    login = client.post("/api/auth/login", json={"identifier": "admin_a", "password": "GucluSifre123"}).json()
    now = datetime.utcnow()
    _age_sessions(created_at=now - timedelta(days=2), last_used_at=now - timedelta(hours=13),
                  expires_at=now - timedelta(minutes=1))
    assert client.post("/api/auth/refresh", json={"refresh_token": login["refresh_token"]}).status_code == 401
    assert client.get("/api/vehicles", headers=_bearer(login["access_token"])).status_code == 401


def test_absolute_lifetime_is_not_extended_by_refresh():
    login = client.post("/api/auth/login", json={"identifier": "admin_a", "password": "GucluSifre123"}).json()
    now = datetime.utcnow()
    _age_sessions(created_at=now - timedelta(days=5), absolute_expires_at=now + timedelta(days=1))
    before_absolute = _session_row_by_refresh(login["refresh_token"])[1]

    refreshed = client.post("/api/auth/refresh", json={"refresh_token": login["refresh_token"]})
    assert refreshed.status_code == 200
    after_absolute = _session_row_by_refresh(refreshed.json()["refresh_token"])[1]
    assert after_absolute == before_absolute  # yenileme mutlak ömrü uzatmaz

    # Mutlak ömür dolunca, hareketsizlik süresi geçerli olsa bile oturum biter
    _age_sessions(created_at=now - timedelta(days=40), absolute_expires_at=now - timedelta(minutes=1))
    assert client.post("/api/auth/refresh", json={"refresh_token": refreshed.json()["refresh_token"]}).status_code == 401
    assert client.get("/api/vehicles", headers=_bearer(refreshed.json()["access_token"])).status_code == 401


def test_session_list_shows_devices_and_revokes_only_own_sessions():
    a = client.post("/api/auth/login", json={"identifier": "admin_a", "password": "GucluSifre123"}).json()
    b = client.post("/api/auth/login", json={"identifier": "admin_a", "password": "GucluSifre123"}).json()
    listing = client.get("/api/auth/sessions", headers=_bearer(a["access_token"])).json()
    assert len(listing) >= 2
    assert sum(1 for item in listing if item["is_current"]) == 1
    b_session_id = _session_row_by_refresh(b["refresh_token"])[0]

    # Başka kullanıcının oturumu kapatılamaz (404)
    admin_b = client.post("/api/auth/login", json={"identifier": "admin_b", "password": "GucluSifre123"}).json()
    b_user_session = _session_row_by_refresh(admin_b["refresh_token"])[0]
    assert client.delete(f"/api/auth/sessions/{b_user_session}", headers=_bearer(a["access_token"])).status_code == 404

    assert client.delete(f"/api/auth/sessions/{b_session_id}", headers=_bearer(a["access_token"])).status_code == 200
    assert client.get("/api/vehicles", headers=_bearer(b["access_token"])).status_code == 401
    assert client.get("/api/vehicles", headers=_bearer(a["access_token"])).status_code == 200


def test_concurrent_session_limit_evicts_the_oldest_session(monkeypatch):
    monkeypatch.setattr(app_config, "MAX_ACTIVE_SESSIONS", 2)
    s1 = client.post("/api/auth/login", json={"identifier": "admin_a", "password": "GucluSifre123"}).json()
    s2 = client.post("/api/auth/login", json={"identifier": "admin_a", "password": "GucluSifre123"}).json()
    s3 = client.post("/api/auth/login", json={"identifier": "admin_a", "password": "GucluSifre123"}).json()
    assert client.get("/api/vehicles", headers=_bearer(s1["access_token"])).status_code == 401
    assert client.get("/api/vehicles", headers=_bearer(s2["access_token"])).status_code == 200
    assert client.get("/api/vehicles", headers=_bearer(s3["access_token"])).status_code == 200
    db = TestingSessionLocal()
    active = db.query(models.UserSession).filter(models.UserSession.revoked_at.is_(None)).count()
    db.close()
    assert active == 2


def test_activity_extends_idle_deadline_with_throttled_writes():
    login = client.post("/api/auth/login", json={"identifier": "admin_a", "password": "GucluSifre123"}).json()
    now = datetime.utcnow()
    _age_sessions(created_at=now - timedelta(days=1), last_used_at=now - timedelta(minutes=10),
                  expires_at=now + timedelta(hours=1))
    before = _session_row_by_refresh(login["refresh_token"])
    assert client.get("/api/vehicles", headers=_bearer(login["access_token"])).status_code == 200
    after = _session_row_by_refresh(login["refresh_token"])
    assert after[3] > before[3]  # last_used_at güncellendi
    assert after[2] > before[2]  # hareketsizlik süresi uzadı


# 23. FAZ 7: PAROLA GÜVENLİĞİ VE ERİŞİM ENGELLEME
def _lock_state(username):
    db = TestingSessionLocal()
    user = db.query(models.User).filter(models.User.username == username).first()
    state = (user.failed_login_attempts, user.locked_until)
    db.close()
    return state


def _set_lock(username, **fields):
    db = TestingSessionLocal()
    db.query(models.User).filter(models.User.username == username).update(fields, synchronize_session=False)
    db.commit()
    db.close()


def test_password_policy_rules():
    _, headers_a = login_as("admin_a")
    base = {"full_name": "Politika Test", "username": "politika_u", "email": "politika@firma-a.com",
            "phone": "", "unit": "Saha"}

    def try_policy(password):
        return client.post("/api/auth/register", json={**base, "password": password, "tenant_slug": "firma_1"}).status_code

    assert try_policy("Kisa123") == 400              # 10 karakterden kısa
    assert try_policy("sadecehaarf") == 400          # rakam yok
    assert try_policy("12345678901") == 400          # harf yok
    assert try_policy("Password123") == 400          # yaygın parola
    assert try_policy("Politika2024") == 400         # kullanıcı adı içeriyor
    assert try_policy("Yeterli2024Parola") == 200    # geçerli
    assert try_policy("A1" * 65) == 400              # 128 karakter üstü


def test_password_change_rejects_same_password_and_user_fragments():
    _, headers_a = login_as("admin_a")
    same = client.post("/api/auth/change-password", headers=headers_a,
                       json={"current_password": "GucluSifre123", "new_password": "GucluSifre123"})
    assert same.status_code == 400
    fragment = client.post("/api/auth/change-password", headers=headers_a,
                           json={"current_password": "GucluSifre123", "new_password": "Admin2024Yeni"})
    assert fragment.status_code == 400
    ok = client.post("/api/auth/change-password", headers=headers_a,
                     json={"current_password": "GucluSifre123", "new_password": "Yeni2024Parolasi"})
    assert ok.status_code == 200


def test_login_error_is_identical_for_unknown_user_and_wrong_password():
    unknown = client.post("/api/auth/login", json={"identifier": "yok_boyle_biri", "password": "Rastgele2024"})
    wrong = client.post("/api/auth/login", json={"identifier": "admin_a", "password": "Yanlis2024Parola"})
    assert unknown.status_code == wrong.status_code == 401
    assert unknown.json()["detail"] == wrong.json()["detail"]


def test_account_locks_after_repeated_failures_and_escalates(monkeypatch):
    for _ in range(4):
        assert client.post("/api/auth/login", json={"identifier": "admin_a", "password": "Yanlis2024Parola"}).status_code == 401
    assert _lock_state("admin_a")[0] == 4

    # Beşinci hatalı deneme kilit açar (1 dakika)
    assert client.post("/api/auth/login", json={"identifier": "admin_a", "password": "Yanlis2024Parola"}).status_code == 401
    attempts, locked_until = _lock_state("admin_a")
    assert attempts == 5 and locked_until
    lock_minutes = (datetime.fromisoformat(locked_until) - datetime.utcnow()).total_seconds() / 60
    assert 0.5 < lock_minutes <= 1.5

    # Kilitliyken doğru parola da kabul edilmez; aynı kısıtlı yanıt döner
    locked = client.post("/api/auth/login", json={"identifier": "admin_a", "password": "GucluSifre123"})
    assert locked.status_code == 429

    # Kilit süresi dolunca giriş yeniden mümkün; başarı sayaçları sıfırlar
    _set_lock("admin_a", locked_until=(datetime.utcnow() - timedelta(minutes=1)).isoformat())
    assert client.post("/api/auth/login", json={"identifier": "admin_a", "password": "GucluSifre123"}).status_code == 200
    assert _lock_state("admin_a") == (0, "")


def test_lock_duration_escalates_and_is_capped(monkeypatch):
    monkeypatch.setattr(app_config, "ACCOUNT_LOCK_MAX_MINUTES", 4)
    for _ in range(7):
        client.post("/api/auth/login", json={"identifier": "admin_a", "password": "Yanlis2024Parola"})
        _set_lock("admin_a", locked_until="")  # her denemeden sonra kilidi kaldırıp sayacı büyütür
    attempts, _ = _lock_state("admin_a")
    assert attempts == 7
    # Son kilit süresi üst sınırı (4 dk) aşmaz: son denemede kilit yazılır, değer kontrol edilir
    client.post("/api/auth/login", json={"identifier": "admin_a", "password": "Yanlis2024Parola"})
    _, locked_until = _lock_state("admin_a")
    minutes = (datetime.fromisoformat(locked_until) - datetime.utcnow()).total_seconds() / 60
    assert minutes <= 4.5


def test_identifier_ip_rate_limit_applies_to_unknown_and_known_accounts(monkeypatch):
    monkeypatch.setattr(app_config, "LOGIN_MAX_ATTEMPTS", 3)
    for _ in range(3):
        client.post("/api/auth/login", json={"identifier": "hayali_kullanici", "password": "Rastgele2024"})
    unknown_limited = client.post("/api/auth/login", json={"identifier": "hayali_kullanici", "password": "Rastgele2024"})
    assert unknown_limited.status_code == 429
    # Var olan hesap için de aynı yanıt (hesap varlığı sızmaz)
    for _ in range(3):
        client.post("/api/auth/login", json={"identifier": "admin_a", "password": "Yanlis2024Parola"})
    known_limited = client.post("/api/auth/login", json={"identifier": "admin_a", "password": "Yanlis2024Parola"})
    assert known_limited.status_code == 429
    assert known_limited.json()["detail"] == unknown_limited.json()["detail"]


def test_failed_and_locked_attempts_are_audited(monkeypatch):
    for _ in range(5):
        client.post("/api/auth/login", json={"identifier": "admin_a", "password": "Yanlis2024Parola"})
    db = TestingSessionLocal()
    failures = db.query(models.AuditLog).filter(models.AuditLog.action == "BASARISIZ_GIRIS").count()
    locks = db.query(models.AuditLog).filter(models.AuditLog.action == "HESAP_KILITLENDI").count()
    db.close()
    assert failures == 5
    assert locks == 1


def _reset_token_from_log(monkeypatch):
    sent = {}

    def capture(to_email, username, link):
        sent["link"] = link
        return True

    monkeypatch.setattr(mailer, "send_password_reset", capture)
    return sent


def test_password_reset_request_is_generic_and_confirm_revokes_sessions(monkeypatch):
    sent = _reset_token_from_log(monkeypatch)
    existing = client.post("/api/auth/password-reset/request", json={"identifier": "admin_a"})
    missing = client.post("/api/auth/password-reset/request", json={"identifier": "hic_yok_hesap"})
    assert existing.status_code == missing.status_code == 200
    assert existing.json() == missing.json()
    assert "link" in sent  # yalnızca gerçek hesap için bağlantı gönderildi

    old_session = client.post("/api/auth/login", json={"identifier": "admin_a", "password": "GucluSifre123"}).json()
    token = sent["link"].split("reset_token=")[1]

    weak = client.post("/api/auth/password-reset/confirm", json={"token": token, "new_password": "zayif"})
    assert weak.status_code == 400  # politika ihlali bağlantıyı tüketmez

    ok = client.post("/api/auth/password-reset/confirm", json={"token": token, "new_password": "Sifirlanmis2026"})
    assert ok.status_code == 200, ok.text
    assert client.post("/api/auth/login", json={"identifier": "admin_a", "password": "GucluSifre123"}).status_code == 401
    assert client.post("/api/auth/login", json={"identifier": "admin_a", "password": "Sifirlanmis2026"}).status_code == 200
    # Eski oturum kapandı
    assert client.get("/api/vehicles", headers=_bearer(old_session["access_token"])).status_code == 401
    # Bağlantı tek kullanımlık
    assert client.post("/api/auth/password-reset/confirm", json={"token": token, "new_password": "Baska2026Parola"}).status_code == 400


def test_password_reset_link_expires_and_newer_request_invalidates_older(monkeypatch):
    sent = _reset_token_from_log(monkeypatch)
    client.post("/api/auth/password-reset/request", json={"identifier": "admin_a"})
    first = sent["link"].split("reset_token=")[1]
    client.post("/api/auth/password-reset/request", json={"identifier": "admin_a"})
    second = sent["link"].split("reset_token=")[1]
    assert client.post("/api/auth/password-reset/confirm", json={"token": first, "new_password": "Yeni2026Parola"}).status_code == 400

    db = TestingSessionLocal()
    db.query(models.PasswordResetToken).update(
        {"created_at": datetime.utcnow() - timedelta(hours=2), "expires_at": datetime.utcnow() - timedelta(hours=1)},
        synchronize_session=False)
    db.commit()
    db.close()
    assert client.post("/api/auth/password-reset/confirm", json={"token": second, "new_password": "Yeni2026Parola"}).status_code == 400


def test_password_reset_is_not_issued_for_deactivated_or_emailless_accounts(monkeypatch):
    sent = _reset_token_from_log(monkeypatch)
    _, headers_a = login_as("admin_a")
    assert _create_direct(headers_a, username="pasif_r", full_name="Pasif R", confirm_full_name="Pasif R").status_code == 200
    uid = _user_id("pasif_r")
    assert client.post(f"/api/users/{uid}/status", headers=headers_a,
                       json={"action": "deactivate", "confirm_full_name": "Pasif R"}).status_code == 200
    response = client.post("/api/auth/password-reset/request", json={"identifier": "pasif_r"})
    assert response.status_code == 200 and "link" not in sent
    db = TestingSessionLocal()
    assert db.query(models.PasswordResetToken).count() == 0
    db.close()


def test_reset_is_not_sent_in_production_without_a_channel(monkeypatch):
    monkeypatch.setattr(mailer.app_config, "ECOFLEET_ENV", "production")
    monkeypatch.setattr(mailer.app_config, "SMTP_HOST", "")
    assert mailer.send_password_reset("a@b.com", "x", "https://example/x") is False


# 24. FAZ 8: MIGRATION, İNDEKS PLANLARI, SAYFALAMA, TOPLU YAZMA
ROOT_DIR = os.path.dirname(os.path.abspath(__file__))


def _run_migrate(db_path, *args):
    """Migration'ı ayrı bir süreçte, verilen veritabanı üzerinde çalıştırır (uygulama veritabanına dokunmaz)."""
    env = {**os.environ, "ECOFLEET_DATABASE_PATH": str(db_path)}
    env.pop("DATABASE_URL", None)
    return subprocess.run(
        [sys.executable, os.path.join(ROOT_DIR, "scripts", "migrate.py"), *args],
        env=env, capture_output=True, text=True, cwd=ROOT_DIR,
    )


def _sqlite_scalar(db_path, sql, params=()):
    connection = sqlite3.connect(str(db_path))
    try:
        rows = connection.execute(sql, params).fetchall()
        connection.commit()  # yazma sorguları (INSERT/ALTER/DROP) kalıcı olsun
        return rows
    finally:
        connection.close()


def test_fresh_database_migrates_to_head_without_drift(tmp_path):
    db = tmp_path / "fresh.db"
    assert _run_migrate(db).returncode == 0
    check = _run_migrate(db, "--check")
    assert check.returncode == 0, check.stdout
    assert _sqlite_scalar(db, "SELECT version_num FROM alembic_version") == [("0002_performance_indexes",)]


def test_unversioned_existing_database_is_stamped_and_upgraded(tmp_path):
    db = tmp_path / "legacy.db"
    assert _run_migrate(db, "--to", "0001_baseline").returncode == 0
    # Sürümsüz (eski) kurulum: alembic_version kaldırılır, indeksler 0002'den önce olduğu gibi kalır
    _sqlite_scalar(db, "DROP TABLE alembic_version")
    result = _run_migrate(db)
    assert result.returncode == 0, result.stdout + result.stderr
    assert _run_migrate(db, "--check").returncode == 0


def test_unversioned_database_with_missing_columns_is_refused(tmp_path):
    db = tmp_path / "eksik.db"
    assert _run_migrate(db, "--to", "0001_baseline").returncode == 0
    _sqlite_scalar(db, "ALTER TABLE tenants DROP COLUMN archived_at")
    _sqlite_scalar(db, "DROP TABLE alembic_version")
    result = _run_migrate(db)
    assert result.returncode == 2
    assert "işaretleme yapılmadı" in result.stdout


def test_data_survives_upgrade_downgrade_and_upgrade_again(tmp_path):
    db = tmp_path / "veri.db"
    assert _run_migrate(db, "--to", "0001_baseline").returncode == 0
    _sqlite_scalar(db, "INSERT INTO tenants (id, name, slug, plan, is_active) VALUES (1, 'Veri Kurum', 'veri', 'demo', 1)")
    _sqlite_scalar(db, "INSERT INTO daily_km_logs (tenant_id, plate, date_str, first_km, last_km, daily_km_diff, edit_count) "
                       "VALUES (1, '34 VRI 1', '2026-02-01', 10, 25, 15, 2)")

    assert _run_migrate(db).returncode == 0  # 0002: indeksler eklenir
    assert _sqlite_scalar(db, "SELECT COUNT(*) FROM daily_km_logs")[0][0] == 1
    assert _sqlite_scalar(db, "SELECT name FROM sqlite_master WHERE type='index' AND name='ix_vehicles_tenant_id_id'")

    assert _run_migrate(db, "--to", "0001_baseline", "--allow-downgrade").returncode == 0  # 0002 geri alınır
    assert _sqlite_scalar(db, "SELECT name FROM sqlite_master WHERE type='index' AND name='ix_vehicles_tenant_id_id'") == []
    assert _sqlite_scalar(db, "SELECT COUNT(*) FROM daily_km_logs")[0][0] == 1

    assert _run_migrate(db).returncode == 0
    assert _sqlite_scalar(db, "SELECT plate, last_km FROM daily_km_logs") == [("34 VRI 1", 25.0)]
    assert _run_migrate(db, "--check").returncode == 0


def _plan(sql):
    with TEST_ENGINE.connect() as connection:
        return " ".join(str(row) for row in connection.exec_driver_sql("EXPLAIN QUERY PLAN " + sql).fetchall())


def test_hot_list_queries_use_tenant_indexes_without_temp_sort():
    # Modül listesi: kurum + modül türü + id bileşik indeksiyle (PostgreSQL'de de sıralamayı indeks karşılar)
    module_plan = _plan("SELECT id FROM module_records WHERE tenant_id = 1 AND module_key = 'faults' ORDER BY id DESC LIMIT 50")
    assert "ix_module_records_tenant_key_id" in module_plan
    assert "TEMP B-TREE" not in module_plan
    # Kurum bazlı liste sorguları: bir indeks kullanılır ve geçici sıralama tablosu oluşmaz
    for sql in (
        "SELECT id FROM vehicles WHERE tenant_id = 1 ORDER BY id DESC LIMIT 50",
        "SELECT id FROM notifications WHERE tenant_id = 1 ORDER BY id DESC LIMIT 50",
        "SELECT id FROM audit_logs WHERE tenant_id = 1 ORDER BY id DESC LIMIT 50",
    ):
        plan = _plan(sql)
        assert "USING" in plan and "INDEX" in plan, plan
        assert "TEMP B-TREE" not in plan, plan


def test_list_endpoints_paginate_and_report_total_count():
    _, headers_a = login_as("admin_a")
    for plate in ("34 PG 1", "34 PG 2", "34 PG 3"):
        assert client.post("/api/vehicles/save", json={"plate": plate}, headers=headers_a).status_code == 200

    everything = client.get("/api/vehicles", headers=headers_a)
    assert everything.status_code == 200 and len(everything.json()) == 3
    assert everything.headers["X-Total-Count"] == "3"

    first_page = client.get("/api/vehicles?limit=2", headers=headers_a)
    assert len(first_page.json()) == 2 and first_page.headers["X-Total-Count"] == "3"
    assert first_page.json()[0]["plate"] == "34 PG 3"  # en yeni önce

    second_page = client.get("/api/vehicles?limit=2&offset=2", headers=headers_a)
    assert [v["plate"] for v in second_page.json()] == ["34 PG 1"]

    assert client.get("/api/vehicles?limit=0", headers=headers_a).status_code == 422
    assert client.get("/api/vehicles?limit=6000", headers=headers_a).status_code == 422
    assert client.get("/api/vehicles?offset=-1", headers=headers_a).status_code == 422


def test_users_and_modules_paginate_within_tenant():
    _, headers_a = login_as("admin_a")
    assert _create_direct(headers_a, username="sayfa_1").status_code == 200
    users = client.get("/api/users?limit=1", headers=headers_a)
    assert len(users.json()) == 1 and users.headers["X-Total-Count"] == "2"

    record = {"Plaka": "34 SAY 9", "Durum": "Arızalı", "Açıklama": "Sayfa"}
    assert client.post("/api/modules/create", json={"module_key": "faults", "record": record}, headers=headers_a).status_code == 200
    filtered = client.get("/api/modules?module_key=faults&limit=1", headers=headers_a)
    assert len(filtered.json()["faults"]) == 1 and filtered.headers["X-Total-Count"] == "1"
    assert client.get("/api/modules?module_key=usage", headers=headers_a).json()["usage"] == []


def test_bulk_vehicle_import_commits_once_for_many_rows():
    _, headers_a = login_as("admin_a")
    commits = []

    def on_commit(conn):
        commits.append(1)

    event.listen(TEST_ENGINE, "commit", on_commit)
    try:
        rows = [{"plate": f"34 BLK {i:03d}", "km": str(100 + i)} for i in range(30)]
        response = client.post("/api/vehicles/bulk-upsert", json={"rows": rows}, headers=headers_a)
    finally:
        event.remove(TEST_ENGINE, "commit", on_commit)
    assert response.status_code == 200, response.text
    assert len(client.get("/api/vehicles", headers=headers_a).json()) == 30
    assert len(commits) <= 2  # 30 satır: tek veri commit'i (+ denetim kaydı)


def test_module_record_creation_commits_at_most_twice():
    _, headers_a = login_as("admin_a")
    assert client.post("/api/vehicles/save", json={"plate": "34 MKM 1"}, headers=headers_a).status_code == 200
    commits = []

    def on_commit(conn):
        commits.append(1)

    event.listen(TEST_ENGINE, "commit", on_commit)
    try:
        record = {"Plaka": "34 MKM 1", "Durum": "Arızalı", "Açıklama": "Commit", "KM": "5000"}
        response = client.post("/api/modules/create", json={"module_key": "faults", "record": record}, headers=headers_a)
    finally:
        event.remove(TEST_ENGINE, "commit", on_commit)
    assert response.status_code == 200, response.text
    assert len(commits) <= 2


# 25. FAZ 9: YEDEKLEME STRATEJİLERİ (şifreleme, tam yedek, dış kopya, saklama, prova, sağlık)
def _make_sqlite(path, rows=3):
    connection = sqlite3.connect(str(path))
    connection.execute("CREATE TABLE notlar (id INTEGER PRIMARY KEY, metin TEXT)")
    connection.executemany("INSERT INTO notlar (metin) VALUES (?)", [(f"n{i}",) for i in range(rows)])
    connection.commit()
    connection.close()
    return f"sqlite:///{path.as_posix()}"


def _count_notlar(path):
    connection = sqlite3.connect(str(path))
    try:
        return connection.execute("SELECT COUNT(*) FROM notlar").fetchone()[0]
    finally:
        connection.close()


def test_crypto_roundtrip_detects_tampering_and_wrong_key(monkeypatch):
    monkeypatch.setattr(app_config, "BACKUP_KEY_B64", base64.b64encode(os.urandom(32)).decode())
    blob = crypto_mod.encrypt_bytes(b"gizli veri")
    assert b"gizli" not in blob
    assert crypto_mod.decrypt_bytes(blob) == b"gizli veri"
    tampered = blob[:-1] + bytes([blob[-1] ^ 1])
    with pytest.raises(ValueError):
        crypto_mod.decrypt_bytes(tampered)
    monkeypatch.setattr(app_config, "BACKUP_KEY_B64", base64.b64encode(os.urandom(32)).decode())
    with pytest.raises(ValueError):
        crypto_mod.decrypt_bytes(blob)


def test_missing_or_invalid_backup_key_refuses_to_write(monkeypatch, tmp_path):
    url = _make_sqlite(tmp_path / "kaynak.db")
    monkeypatch.setattr(app_config, "BACKUP_KEY_B64", "")
    with pytest.raises(RuntimeError):
        crypto_mod.encrypt_bytes(b"x")
    with pytest.raises(RuntimeError):
        backup_mod.write_backup(url, str(tmp_path / "yedek"))
    # Anahtar yokken düz metin yedek de yazılmamış olmalı
    assert not (tmp_path / "yedek").exists() or not any((tmp_path / "yedek").iterdir())
    monkeypatch.setattr(app_config, "BACKUP_KEY_B64", base64.b64encode(b"kisa").decode())
    with pytest.raises(RuntimeError):
        crypto_mod.encrypt_bytes(b"x")


def test_full_sqlite_backup_is_encrypted_consistent_and_manifested(tmp_path):
    url = _make_sqlite(tmp_path / "kaynak.db", rows=3)
    backups = tmp_path / "yedek"
    manifest = backup_mod.write_backup(url, str(backups))
    assert manifest["counts"] == {"notlar": 3}
    assert manifest["offsite"]["status"] == "disabled"
    encrypted = backups / manifest["file"]
    assert encrypted.name.endswith(".db.enc") and encrypted.exists()
    assert crypto_mod.sha256_hex(encrypted.read_bytes()) == manifest["sha256"]
    # Şifresi çözülen yedek açılabilir ve veri tam
    restored = tmp_path / "acik.db"
    restored.write_bytes(crypto_mod.decrypt_bytes(encrypted.read_bytes()))
    assert _count_notlar(restored) == 3
    # Düz metin kopya kalıcı olarak yazılmadı
    assert not [p for p in backups.iterdir() if p.name.endswith(".db") or "snapshot" in p.name]
    status = backup_mod.backup_status(str(backups), "", datetime.utcnow())
    assert status["status"] == "ok"


def test_offsite_copy_is_written_and_verified(tmp_path):
    url = _make_sqlite(tmp_path / "kaynak.db")
    backups, offsite = tmp_path / "yedek", tmp_path / "dis"
    manifest = backup_mod.write_backup(url, str(backups), str(offsite))
    assert manifest["offsite"]["status"] == "ok"
    assert (offsite / manifest["file"]).read_bytes() == (backups / manifest["file"]).read_bytes()
    assert backup_mod.backup_status(str(backups), str(offsite), datetime.utcnow())["status"] == "ok"


def test_failed_offsite_copy_is_reported_as_warning(tmp_path):
    url = _make_sqlite(tmp_path / "kaynak.db")
    backups = tmp_path / "yedek"
    not_a_directory = tmp_path / "dosya"
    not_a_directory.write_text("bu bir dizin değil")
    manifest = backup_mod.write_backup(url, str(backups), str(not_a_directory))
    assert manifest["offsite"]["status"] == "failed"
    status = backup_mod.backup_status(str(backups), str(not_a_directory), datetime.utcnow())
    assert status["status"] == "warning"
    assert any("Dış kopya" in reason for reason in status["reasons"])


def test_retention_keeps_daily_weekly_and_monthly_points_and_prunes_the_rest(tmp_path):
    now = datetime(2026, 6, 30, 12, 0, 0)
    backups = tmp_path / "saklama"
    backups.mkdir()
    created = []
    for days_back in range(0, 400):
        for hour in (2, 10):
            moment = (now - timedelta(days=days_back)).replace(hour=hour, minute=0, second=0, microsecond=0)
            if moment > now:
                continue
            stamp = moment.strftime(backup_mod.STAMP_FORMAT)
            name = f"{backup_mod.FULL_PREFIX}{stamp}.db.enc"
            (backups / name).write_bytes(b"x")
            (backups / f"{backup_mod.FULL_PREFIX}{stamp}{backup_mod.MANIFEST_SUFFIX}").write_text(
                json.dumps({"file": name, "created_at": moment.isoformat()}), encoding="utf-8")
            created.append(moment)

    backup_mod.apply_retention(backups, now)
    remaining = []
    for manifest_path in backups.glob(f"*{backup_mod.MANIFEST_SUFFIX}"):
        remaining.append(datetime.fromisoformat(json.loads(manifest_path.read_text(encoding="utf-8"))["created_at"]))

    # Son 7 günün her birinde en az bir yedek kalır
    for days_back in range(7):
        day = (now - timedelta(days=days_back)).date()
        assert any(t.date() == day for t in remaining), day
    # Son 4 haftanın her birinde en az bir yedek kalır
    for weeks_back in range(4):
        key = (now - timedelta(weeks=weeks_back)).isocalendar()[:2]
        assert any(t.isocalendar()[:2] == key for t in remaining)
    # Son 6 ayın her birinde en az bir yedek kalır
    for months_back in range(6):
        year, month = backup_mod._shift_month(now.year, now.month, -months_back)
        assert any((t.year, t.month) == (year, month) for t in remaining)
    # Politika dışı eski yedekler silinmiş; en yeni her zaman kalır
    assert len(remaining) < len(created)
    assert max(remaining) == max(created)
    # 6 aylık politika: en eski korunan yedek Ocak 2026'dan önce olamaz
    assert min(remaining) >= datetime(2026, 1, 1)


def test_restore_drill_passes_for_a_good_backup_and_fails_for_tampered_ones(tmp_path):
    url = _make_sqlite(tmp_path / "kaynak.db", rows=5)
    backups = tmp_path / "yedek"
    manifest = backup_mod.write_backup(url, str(backups))

    good = backup_mod.run_restore_drill(str(backups))
    assert good["ok"] is True and good["rows"] == 5

    encrypted = backups / manifest["file"]
    original = encrypted.read_bytes()
    tampered = original[:-1] + bytes([original[-1] ^ 1])
    encrypted.write_bytes(tampered)
    assert backup_mod.run_restore_drill(str(backups))["ok"] is False  # manifest özeti uyuşmaz

    # Saldırgan manifest özetini de güncellese bile şifreleme etiketi yakalar
    real_manifest = next(backups.glob(f"*{backup_mod.MANIFEST_SUFFIX}"))
    data = json.loads(real_manifest.read_text(encoding="utf-8"))
    data["sha256"] = crypto_mod.sha256_hex(tampered)
    real_manifest.write_text(json.dumps(data), encoding="utf-8")
    result = backup_mod.run_restore_drill(str(backups))
    assert result["ok"] is False and "bütünlük" in result["reason"]


def test_restore_drill_does_not_touch_the_source_database(tmp_path):
    url = _make_sqlite(tmp_path / "kaynak.db", rows=2)
    before = (tmp_path / "kaynak.db").read_bytes()
    backup_mod.write_backup(url, str(tmp_path / "yedek"))
    assert backup_mod.run_restore_drill(str(tmp_path / "yedek"))["ok"] is True
    assert (tmp_path / "kaynak.db").read_bytes() == before


def test_health_endpoint_reports_backup_state(monkeypatch, tmp_path):
    url = _make_sqlite(tmp_path / "kaynak.db")
    backups = str(tmp_path / "yedek")
    monkeypatch.setattr(main, "BACKUP_DIR", backups)
    monkeypatch.setattr(main, "OFFSITE_DIR", "")

    first = client.get("/health").json()
    assert first["backup"]["status"] == "critical"
    assert str(tmp_path) not in json.dumps(first)

    backup_mod.write_backup(url, backups)
    healthy = client.get("/health").json()
    assert healthy["status"] == "ok"
    assert str(tmp_path) not in json.dumps(healthy)

    # Son yedek eşiğin üstünde eski ise uyarı
    status_path = os.path.join(backups, backup_mod.STATUS_FILE)
    data = json.loads(open(status_path, encoding="utf-8").read())
    data["created_at"] = (datetime.utcnow() - timedelta(hours=30)).isoformat()
    open(status_path, "w", encoding="utf-8").write(json.dumps(data))
    stale = client.get("/health").json()
    assert stale["status"] == "warning"


def test_admin_backup_endpoint_writes_an_encrypted_backup_and_returns_only_the_name(tmp_path, monkeypatch):
    _, headers_a = login_as("admin_a")
    response = client.post("/api/admin/backup-database", headers=headers_a)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["file"].endswith(".enc")
    assert "/" not in body["file"] and "\\" not in body["file"]  # yalnızca ad, dizin yolu değil
    written = list((tmp_path / "yedekler").glob("*.enc"))
    assert [p.name for p in written] == [body["file"]]


# 26. FAZ 10: ÜRETİM ALTYAPISI (doğrulama, belgeler, başlıklar, istek kimliği, hazırlık, metrikler, dağıtım dosyaları)
def _production_env(**overrides):
    env = {
        "ECOFLEET_ENV": "production",
        "ECOFLEET_SECRET_KEY": "u" * 40,
        "DATABASE_URL": "postgresql://ecofleet:parola@db:5432/ecofleet",
        "ECOFLEET_CORS_ORIGINS": "https://filo.example.gov.tr",
        "ECOFLEET_PUBLIC_URL": "https://filo.example.gov.tr",
        "ECOFLEET_BACKUP_KEY": base64.b64encode(b"0123456789abcdef0123456789abcdef").decode(),
    }
    env.update(overrides)
    return env


def test_production_settings_are_validated_and_block_unsafe_values():
    assert app_settings.runtime_errors(_production_env()) == []
    assert app_settings.runtime_errors({"ECOFLEET_ENV": "development"}) == []
    assert any("DATABASE_URL" in e for e in app_settings.runtime_errors(_production_env(DATABASE_URL="sqlite:///x.db")))
    assert any("CORS" in e for e in app_settings.runtime_errors(_production_env(ECOFLEET_CORS_ORIGINS="http://filo")))
    assert any("SECRET" in e for e in app_settings.runtime_errors(_production_env(ECOFLEET_SECRET_KEY="change-me")))
    assert any("BACKUP_KEY" in e for e in app_settings.runtime_errors(_production_env(ECOFLEET_BACKUP_KEY="kisa")))
    assert any("PUBLIC_URL" in e for e in app_settings.runtime_errors(_production_env(ECOFLEET_PUBLIC_URL="http://x")))
    assert any("PLATFORM" in e for e in app_settings.runtime_errors(_production_env(ECOFLEET_PLATFORM_KEY="kisa")))
    assert any("ECOFLEET_ENV" in e for e in app_settings.runtime_errors({"ECOFLEET_ENV": "prod"}))
    # Staging de üretimle aynı kurallara tabidir
    assert app_settings.runtime_errors(_production_env(ECOFLEET_ENV="staging")) == []
    assert app_settings.runtime_errors(_production_env(ECOFLEET_ENV="staging", DATABASE_URL="sqlite:///x.db"))


def test_api_documentation_is_closed_outside_development():
    assert app_settings.openapi_kwargs("production") == {"docs_url": None, "redoc_url": None, "openapi_url": None}
    assert app_settings.openapi_kwargs("staging")["docs_url"] is None
    assert app_settings.openapi_kwargs("development") == {}


def test_every_response_carries_security_headers_and_request_id():
    response = client.get("/health")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "no-referrer"
    assert len(response.headers["X-Request-ID"]) == 32  # gelen kimlik yoksa üretilir

    echoed = client.get("/health", headers={"X-Request-ID": "istek-kimligi-12345"})
    assert echoed.headers["X-Request-ID"] == "istek-kimligi-12345"
    # Geçersiz (ör. enjeksiyon içeren) kimlik kabul edilmez; yenisi üretilir
    replaced = client.get("/health", headers={"X-Request-ID": "kotu kimlik<script>"})
    assert replaced.headers["X-Request-ID"] != "kotu kimlik<script>"
    assert len(replaced.headers["X-Request-ID"]) == 32


def test_readiness_is_200_when_database_is_reachable_and_503_otherwise(monkeypatch):
    assert client.get("/ready").status_code == 200

    class BrokenEngine:
        def connect(self):
            raise RuntimeError("bağlantı yok")

    monkeypatch.setattr(main, "engine", BrokenEngine())
    response = client.get("/ready")
    assert response.status_code == 503
    assert "bağlantı" not in response.text  # iç hata ayrıntısı sızmaz


def test_metrics_render_counters_and_histogram_and_require_token_when_configured(monkeypatch):
    client.get("/health")
    text = client.get("/metrics").text
    assert 'ecofleet_http_requests_total{method="GET",status="200"}' in text
    assert "ecofleet_http_request_duration_seconds_bucket{le=\"+Inf\"}" in text

    monkeypatch.setattr(app_config, "ECOFLEET_METRICS_TOKEN", "metrik-belirteci-1234567890")
    assert client.get("/metrics").status_code == 403
    assert client.get("/metrics", headers={"X-Metrics-Token": "yanlis"}).status_code == 403
    ok = client.get("/metrics", headers={"X-Metrics-Token": "metrik-belirteci-1234567890"})
    assert ok.status_code == 200


def test_http_metrics_unit_rendering_is_cumulative_and_low_cardinality():
    metrics = HttpMetrics()
    metrics.observe("GET", 200, 0.02)
    metrics.observe("PATCH-BILINMEYEN", 500, 3.0)  # bilinmeyen yöntem "OTHER"a indirgenir
    text = metrics.render()
    assert 'ecofleet_http_requests_total{method="GET",status="200"} 1' in text
    assert 'ecofleet_http_requests_total{method="OTHER",status="500"} 1' in text
    assert 'ecofleet_http_request_duration_seconds_bucket{le="0.025"} 1' in text
    assert 'ecofleet_http_request_duration_seconds_bucket{le="5.0"} 2' in text
    assert "PATCH-BILINMEYEN" not in text


def test_container_and_compose_hardening_is_declared():
    root = os.path.dirname(os.path.abspath(__file__))
    dockerfile = open(os.path.join(root, "Dockerfile"), encoding="utf-8").read()
    assert "USER ecofleet" in dockerfile
    healthcheck = [line for line in dockerfile.splitlines() if "HEALTHCHECK" in line or "CMD curl" in line]
    assert any("/ready" in line for line in healthcheck)
    cmd_line = [line for line in dockerfile.splitlines() if line.startswith("CMD")][0]
    assert "uvicorn" in cmd_line and "migrate" not in cmd_line  # migration ayrı servis

    compose = yaml.safe_load(open(os.path.join(root, "docker-compose.yml"), encoding="utf-8"))
    services = compose["services"]
    assert {"migrate", "api", "ui", "postgres"} <= set(services)
    assert services["api"]["read_only"] is True
    assert services["api"]["cap_drop"] == ["ALL"]
    assert services["api"]["depends_on"]["migrate"]["condition"] == "service_completed_successfully"
    assert services["migrate"]["command"] == ["python", "scripts/migrate.py"]
    assert "443:8443" in services["ui"]["ports"]
    assert not any(str(port).startswith("5432") for port in services["postgres"].get("ports", []))
    assert ":?" in services["api"]["environment"]["ECOFLEET_SECRET_KEY"]  # sır tanımsızsa başlamaz
    assert ":?" in services["api"]["environment"]["ECOFLEET_BACKUP_KEY"]


def test_nginx_terminates_tls_and_hides_docs_and_internal_endpoints():
    root = os.path.dirname(os.path.abspath(__file__))
    nginx = open(os.path.join(root, "EcoFleet.UI", "nginx.conf"), encoding="utf-8").read()
    assert "ssl_certificate /etc/nginx/certs/fullchain.pem" in nginx
    assert "Strict-Transport-Security" in nginx
    assert "Content-Security-Policy" in nginx
    assert "return 404" in nginx and "docs" in nginx  # üretimde belge kapalı
    internal = nginx[nginx.index("location ~ ^/(health|ready|metrics)$"):]
    assert "deny all;" in internal.split("}")[0]
    assert "server_tokens off;" in nginx


def test_ci_pipeline_declares_required_quality_gates():
    root = os.path.dirname(os.path.abspath(__file__))
    workflow = yaml.safe_load(open(os.path.join(root, ".github", "workflows", "ci.yml"), encoding="utf-8"))
    jobs = workflow["jobs"]
    assert {"lint-and-test", "postgres-migrations", "security", "image", "deploy"} <= set(jobs)
    security_steps = " ".join(str(step) for step in jobs["security"]["steps"])
    assert "gitleaks" in security_steps and "pip-audit" in security_steps
    assert "trivy-action" in " ".join(str(step) for step in jobs["image"]["steps"])
    assert jobs["deploy"]["environment"] == "production"
    assert "migrate.py --check" in " ".join(str(step) for step in jobs["postgres-migrations"]["steps"])


def test_environment_template_contains_no_real_secrets():
    root = os.path.dirname(os.path.abspath(__file__))
    lines = open(os.path.join(root, ".env.example"), encoding="utf-8").read().splitlines()
    values = dict(line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))
    assert values["ECOFLEET_ENV"] == "production"
    assert values["ECOFLEET_SECRET_KEY"].startswith("change-")
    assert values["POSTGRES_PASSWORD"].startswith("change-")
    assert values["ECOFLEET_BACKUP_KEY"] == ""  # gerçek anahtar şablonda yok


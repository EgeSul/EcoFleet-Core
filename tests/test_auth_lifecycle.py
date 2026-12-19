"""Test modülü (otomatik bölünmüş): test_auth_lifecycle."""
from tests.support import *  # noqa: F401,F403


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

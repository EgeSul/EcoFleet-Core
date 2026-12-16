"""Test modülü (otomatik bölünmüş): test_platform_lifecycle."""
from core.clock import utcnow
from tests.support import *  # noqa: F401,F403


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
        {"archived_at": utcnow() - timedelta(days=40)})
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
        {"created_at": utcnow() - timedelta(days=3), "expires_at": utcnow() - timedelta(hours=1)})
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

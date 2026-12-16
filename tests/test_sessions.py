"""Test modülü (otomatik bölünmüş): test_sessions."""
from core.clock import utcnow
from tests.support import *  # noqa: F401,F403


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
    now = utcnow()
    _age_sessions(created_at=now - timedelta(days=2), last_used_at=now - timedelta(hours=13),
                  expires_at=now - timedelta(minutes=1))
    assert client.post("/api/auth/refresh", json={"refresh_token": login["refresh_token"]}).status_code == 401
    assert client.get("/api/vehicles", headers=_bearer(login["access_token"])).status_code == 401


def test_absolute_lifetime_is_not_extended_by_refresh():
    login = client.post("/api/auth/login", json={"identifier": "admin_a", "password": "GucluSifre123"}).json()
    now = utcnow()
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
    now = utcnow()
    _age_sessions(created_at=now - timedelta(days=1), last_used_at=now - timedelta(minutes=10),
                  expires_at=now + timedelta(hours=1))
    before = _session_row_by_refresh(login["refresh_token"])
    assert client.get("/api/vehicles", headers=_bearer(login["access_token"])).status_code == 200
    after = _session_row_by_refresh(login["refresh_token"])
    assert after[3] > before[3]  # last_used_at güncellendi
    assert after[2] > before[2]  # hareketsizlik süresi uzadı

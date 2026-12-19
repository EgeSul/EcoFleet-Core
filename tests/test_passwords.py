"""Test modülü (otomatik bölünmüş): test_passwords."""
from core.clock import utcnow
from tests.support import *  # noqa: F401,F403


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
    lock_minutes = (datetime.fromisoformat(locked_until) - utcnow()).total_seconds() / 60
    assert 0.5 < lock_minutes <= 1.5

    # Kilitliyken doğru parola da kabul edilmez; aynı kısıtlı yanıt döner
    locked = client.post("/api/auth/login", json={"identifier": "admin_a", "password": "GucluSifre123"})
    assert locked.status_code == 429
    assert "Retry-After" not in locked.headers  # hesap kilidi süresini istemciye açıklamaz

    # Kilit süresi dolunca giriş yeniden mümkün; başarı sayaçları sıfırlar
    _set_lock("admin_a", locked_until=(utcnow() - timedelta(minutes=1)).isoformat())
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
    minutes = (datetime.fromisoformat(locked_until) - utcnow()).total_seconds() / 60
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
        {"created_at": utcnow() - timedelta(hours=2), "expires_at": utcnow() - timedelta(hours=1)},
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

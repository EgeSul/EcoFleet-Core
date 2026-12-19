"""Test modülü: giriş ve parola sıfırlama hız sınırı yanıtları (429 + Retry-After)."""
from core import config as app_config
from tests.support import *  # noqa: F401,F403


def test_login_rate_limit_returns_retry_after(monkeypatch):
    monkeypatch.setattr(app_config, "LOGIN_MAX_ATTEMPTS", 3)
    payload = {"identifier": "hiz_sinirli_kullanici", "password": "Yanlis2024Parola"}
    for _ in range(3):
        assert client.post("/api/auth/login", json=payload).status_code == 401

    limited = client.post("/api/auth/login", json=payload)
    assert limited.status_code == 429
    retry_after = int(limited.headers["Retry-After"])
    assert 1 <= retry_after <= app_config.LOGIN_WINDOW_SECONDS


def test_password_reset_rate_limit_returns_retry_after(monkeypatch):
    monkeypatch.setattr(app_config, "RESET_REQUEST_LIMIT", 2)
    payload = {"identifier": "hiz_sinirli_sifirlama"}
    for _ in range(2):
        assert client.post("/api/auth/password-reset/request", json=payload).status_code == 200

    limited = client.post("/api/auth/password-reset/request", json=payload)
    assert limited.status_code == 429
    assert int(limited.headers["Retry-After"]) >= 1

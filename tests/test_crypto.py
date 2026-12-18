"""Test modülü: yedek şifreleme yardımcıları (AES-GCM). pg_dump gerektirmez; her ortamda çalışır."""
import base64
import os

import pytest

from core import config as app_config
from core import crypto


@pytest.fixture
def valid_key(monkeypatch):
    key_b64 = base64.b64encode(b"\x01" * 32).decode()
    monkeypatch.setattr(app_config, "BACKUP_KEY_B64", key_b64)
    return key_b64


def test_round_trip_restores_plain_bytes(valid_key):
    blob = crypto.encrypt_bytes(b"ekonomik veri")
    assert blob.startswith(crypto.FORMAT_MAGIC)
    assert crypto.decrypt_bytes(blob) == b"ekonomik veri"


def test_each_encryption_uses_a_fresh_nonce(valid_key):
    assert crypto.encrypt_bytes(b"ayni") != crypto.encrypt_bytes(b"ayni")


def test_tampered_ciphertext_is_rejected(valid_key):
    blob = bytearray(crypto.encrypt_bytes(b"ekonomik veri"))
    blob[-1] ^= 0x01  # kimlik doğrulama etiketini boz
    with pytest.raises(ValueError, match="bütünlük"):
        crypto.decrypt_bytes(bytes(blob))


def test_unknown_format_is_rejected(valid_key):
    with pytest.raises(ValueError, match="biçimi tanınmıyor"):
        crypto.decrypt_bytes(b"BILINMEYEN" + os.urandom(40))
    with pytest.raises(ValueError, match="biçimi tanınmıyor"):
        crypto.decrypt_bytes(crypto.FORMAT_MAGIC)  # başlıktan kısa


def test_missing_key_is_refused(monkeypatch):
    monkeypatch.setattr(app_config, "BACKUP_KEY_B64", "")
    with pytest.raises(RuntimeError, match="tanımlı değil"):
        crypto.require_backup_key()


def test_non_base64_key_is_refused(monkeypatch):
    monkeypatch.setattr(app_config, "BACKUP_KEY_B64", "!!!bu-base64-degil!!!")
    with pytest.raises(RuntimeError, match="base64 değil"):
        crypto.require_backup_key()


def test_wrong_length_key_is_refused(monkeypatch):
    monkeypatch.setattr(app_config, "BACKUP_KEY_B64", base64.b64encode(b"kisa").decode())
    with pytest.raises(RuntimeError, match="32 bayt"):
        crypto.require_backup_key()


def test_sha256_hex_matches_known_digest():
    assert crypto.sha256_hex(b"abc") == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"

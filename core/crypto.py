import base64
import binascii
import hashlib
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from core import config as app_config

# Dosya biçimi sürümü: "ECFB1" + 12 baytlık nonce + şifreli metin + 16 baytlık kimlik doğrulama etiketi
FORMAT_MAGIC = b"ECFB1"
NONCE_SIZE = 12


def _backup_key() -> bytes:
    raw = app_config.BACKUP_KEY_B64
    if not raw:
        raise RuntimeError("ECOFLEET_BACKUP_KEY tanımlı değil; yedek şifrelenemez.")
    try:
        key = base64.b64decode(raw, validate=True)
    except (binascii.Error, ValueError):
        raise RuntimeError("ECOFLEET_BACKUP_KEY geçerli base64 değil.") from None
    if len(key) != 32:
        raise RuntimeError("ECOFLEET_BACKUP_KEY 32 bayt (256 bit) olmalıdır.")
    return key


def require_backup_key() -> None:
    """Anahtar geçerli değilse hata verir; yedek üretilmeden önce çağrılır (düz metin yedek yazılmaz)."""
    _backup_key()


def encrypt_bytes(data: bytes) -> bytes:
    nonce = os.urandom(NONCE_SIZE)
    return FORMAT_MAGIC + nonce + AESGCM(_backup_key()).encrypt(nonce, data, FORMAT_MAGIC)


def decrypt_bytes(blob: bytes) -> bytes:
    header = len(FORMAT_MAGIC) + NONCE_SIZE
    if len(blob) < header or not blob.startswith(FORMAT_MAGIC):
        raise ValueError("Yedek biçimi tanınmıyor.")
    nonce = blob[len(FORMAT_MAGIC):header]
    try:
        return AESGCM(_backup_key()).decrypt(nonce, blob[header:], FORMAT_MAGIC)
    except InvalidTag:
        raise ValueError("Yedek bütünlük denetimini geçemedi (dosya değiştirilmiş veya anahtar yanlış).") from None


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

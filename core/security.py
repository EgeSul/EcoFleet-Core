import base64
import hashlib
import hmac
import json
from datetime import datetime, timedelta
from typing import Dict, Optional

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, InvalidHashError
from fastapi import HTTPException

from core import config as app_config
from core.config import ACCESS_TOKEN_EXPIRE_MINUTES, SECRET_KEY


ph = PasswordHasher()


def hash_password(password: str) -> str:
    return ph.hash(password)


def verify_password(plain_password: str, stored_hash: str) -> bool:
    try:
        return ph.verify(stored_hash, plain_password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def validate_password_policy(password: str) -> None:
    if len(password) < 8:
        raise HTTPException(status_code=400, detail="Şifre en az 8 karakter olmalıdır!")
    if not any(ch.isalpha() for ch in password) or not any(ch.isdigit() for ch in password):
        raise HTTPException(status_code=400, detail="Şifre en az bir harf ve bir rakam içermelidir!")

def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_access_token(user_id: int, tenant_id: int, session_id: int) -> str:
    payload = {
        "uid": user_id,
        "tid": tenant_id,
        "sid": session_id,
        "exp": int((datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)).timestamp()),
    }
    payload_b64 = base64.urlsafe_b64encode(json.dumps(payload).encode("utf-8")).decode("utf-8")
    sig = hmac.new(SECRET_KEY, payload_b64.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload_b64}.{sig}"


def verify_access_token(token: str) -> Optional[Dict[str, int]]:
    try:
        payload_b64, sig = token.split(".", 1)
        expected = hmac.new(SECRET_KEY, payload_b64.encode("utf-8"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        payload = json.loads(base64.urlsafe_b64decode(payload_b64.encode("utf-8")).decode("utf-8"))
        if payload.get("exp", 0) < int(datetime.utcnow().timestamp()):
            return None
        return payload
    except Exception:
        return None


def require_platform_key(provided: Optional[str]) -> None:
    """Platform yönetimi uçlarını korur. Anahtar tanımlı değilse uç noktalar kapalıdır (404)."""
    key = app_config.PLATFORM_ADMIN_KEY
    if not key:
        raise HTTPException(status_code=404, detail="Bulunamadı.")
    if not provided or not hmac.compare_digest(provided.encode("utf-8"), key.encode("utf-8")):
        raise HTTPException(status_code=403, detail="Platform yetkisi gerekli!")

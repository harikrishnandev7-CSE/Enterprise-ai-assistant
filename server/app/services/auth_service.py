"""
services/auth_service.py
------------------------
Phase 3 Lightweight JWT (HS256) Authentication & RBAC Service.

- Uses PBKDF2-HMAC-SHA256 (310,000 iterations) with per-user random salt.
- Signs and verifies HS256 JWT tokens using standard-library hmac/hashlib.
- Stores user records atomically in server/data/users.json (never plaintext passwords).
- Enforces authentication unconditionally when APP_ENV=production.
"""

import base64
import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.services.storage_utils import atomic_write_text

BASE_DIR = Path(__file__).resolve().parents[2]
USERS_FILE = BASE_DIR / "data" / "users.json"
_users_lock = threading.Lock()
_EPHEMERAL_DEV_SECRET = secrets.token_urlsafe(32)
_BEARER_SCHEME = HTTPBearer(auto_error=False)


def is_auth_enabled() -> bool:
    app_env = os.getenv("APP_ENV", "development").strip().lower()
    if app_env == "production":
        return True
    return os.getenv("AUTH_ENABLED", "false").strip().lower() in ("1", "true", "yes")


def _get_jwt_secret() -> str:
    secret = os.getenv("JWT_SECRET", "").strip()
    if secret:
        return secret
    if os.getenv("APP_ENV", "development").strip().lower() == "production":
        raise RuntimeError("JWT_SECRET must be configured in production.")
    return _EPHEMERAL_DEV_SECRET


def _get_jwt_ttl_seconds() -> int:
    try:
        return max(60, int(os.getenv("JWT_EXPIRE_MINUTES", "60")) * 60)
    except ValueError:
        return 3600


def hash_password(password: str, salt: Optional[bytes] = None) -> str:
    salt_bytes = salt or secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_bytes, 310_000)
    return f"pbkdf2_sha256$310000${base64.b64encode(salt_bytes).decode()}${base64.b64encode(dk).decode()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algo, iter_str, salt_b64, dk_b64 = stored_hash.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        salt_bytes = base64.b64decode(salt_b64)
        expected_dk = base64.b64decode(dk_b64)
        actual_dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_bytes, int(iter_str))
        return hmac.compare_digest(actual_dk, expected_dk)
    except Exception:
        return False


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(s: str) -> bytes:
    pad = "=" * (-len(s) % 4)
    return base64.urlsafe_b64decode(s + pad)


def create_access_token(username: str, role: str, expires_in: Optional[int] = None) -> str:
    now = int(time.time())
    ttl = expires_in if expires_in is not None else _get_jwt_ttl_seconds()
    header = _b64url_encode(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    payload = _b64url_encode(json.dumps({
        "sub": username,
        "role": role,
        "iat": now,
        "exp": now + ttl,
    }, separators=(",", ":")).encode())
    signing_input = f"{header}.{payload}".encode("ascii")
    sig = _b64url_encode(hmac.new(_get_jwt_secret().encode("utf-8"), signing_input, hashlib.sha256).digest())
    return f"{header}.{payload}.{sig}"


def decode_access_token(token: str) -> Dict[str, Any]:
    try:
        parts = token.split(".")
        if len(parts) != 3:
            raise ValueError("Malformed JWT")
        header_b64, payload_b64, sig_b64 = parts
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        expected_sig = _b64url_encode(
            hmac.new(_get_jwt_secret().encode("utf-8"), signing_input, hashlib.sha256).digest()
        )
        if not hmac.compare_digest(sig_b64, expected_sig):
            raise ValueError("Invalid JWT signature")
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            raise ValueError("Token expired")
        return payload
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("Invalid token") from exc


def _load_users(users_file: Path = USERS_FILE) -> Dict[str, Dict[str, Any]]:
    with _users_lock:
        if not users_file.exists():
            app_env = os.getenv("APP_ENV", "development").strip().lower()
            if app_env == "production":
                return {}
            # Seed local dev users only when auth store is initialized in non-production
            admin_pw = os.getenv("ADMIN_DEFAULT_PASSWORD", "admin123")
            user_pw = os.getenv("USER_DEFAULT_PASSWORD", "user123")
            seeded = {
                "admin": {"username": "admin", "role": "admin", "password_hash": hash_password(admin_pw)},
                "employee": {"username": "employee", "role": "user", "password_hash": hash_password(user_pw)},
            }
            atomic_write_text(users_file, json.dumps(seeded, indent=2))
            return seeded
        return json.loads(users_file.read_text(encoding="utf-8"))


def authenticate_user(username: str, password: str, users_file: Path = USERS_FILE) -> Optional[Dict[str, str]]:
    users = _load_users(users_file=users_file)
    record = users.get((username or "").strip())
    if not record or not verify_password(password or "", record.get("password_hash", "")):
        return None
    return {"username": record["username"], "role": record["role"]}


async def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_BEARER_SCHEME),
) -> Dict[str, Any]:
    if not is_auth_enabled():
        return {"username": "dev-admin", "role": "admin", "auth_mode": "disabled_dev"}

    token = credentials.credentials if credentials else request.cookies.get("access_token")
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "UNAUTHORIZED", "message": "Authentication required."},
        )
    try:
        payload = decode_access_token(token)
        return {"username": payload["sub"], "role": payload["role"], "auth_mode": "jwt"}
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_TOKEN", "message": str(exc)},
        ) from exc


def require_role(*allowed_roles: str) -> Callable:
    async def _checker(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
        if user.get("role") not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "FORBIDDEN", "message": "Insufficient permissions for this operation."},
            )
        return user
    return _checker

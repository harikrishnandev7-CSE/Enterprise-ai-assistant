"""
services/storage_utils.py
-------------------------
Phase 3 Atomic Storage & Startup Environment Validation Utilities.

Provides:
- atomic_write_text / atomic_write_bytes using temp file + flush + fsync + os.replace()
- validate_startup_env() for safe production configuration enforcement without logging secrets
"""

import os
import tempfile
from pathlib import Path
from typing import List


def atomic_write_text(target_path: Path, content: str, encoding: str = "utf-8") -> None:
    """Atomically write text to target_path using a temp file in the same directory."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding=encoding,
            dir=str(target_path.parent),
            prefix=f".{target_path.name}.",
            suffix=".tmp",
            delete=False,
        ) as tf:
            tmp_path = Path(tf.name)
            tf.write(content)
            tf.flush()
            os.fsync(tf.fileno())
        os.replace(tmp_path, target_path)
    except Exception:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)
        raise


def atomic_write_bytes(target_path: Path, data: bytes) -> None:
    """Atomically write bytes to target_path using a temp file in the same directory."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=str(target_path.parent),
            prefix=f".{target_path.name}.",
            suffix=".tmp",
            delete=False,
        ) as tf:
            tmp_path = Path(tf.name)
            tf.write(data)
            tf.flush()
            os.fsync(tf.fileno())
        os.replace(tmp_path, target_path)
    except Exception:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)
        raise


def validate_startup_env() -> List[str]:
    """
    Validate runtime environment configuration without exposing secret values.
    In production (APP_ENV=production), enforces AUTH_ENABLED, strong JWT_SECRET,
    and explicit non-wildcard ALLOWED_ORIGINS.
    """
    warnings: List[str] = []
    app_env = os.getenv("APP_ENV", "development").strip().lower()
    auth_enabled = os.getenv("AUTH_ENABLED", "false").strip().lower() in ("1", "true", "yes")
    jwt_secret = os.getenv("JWT_SECRET", "").strip()
    allowed_origins = os.getenv("ALLOWED_ORIGINS", "").strip()

    if app_env == "production":
        if not auth_enabled:
            raise RuntimeError("Production startup blocked: AUTH_ENABLED must be true when APP_ENV=production.")
        if len(jwt_secret) < 32 or jwt_secret.startswith("dev-") or "change-me" in jwt_secret.lower():
            raise RuntimeError("Production startup blocked: JWT_SECRET must be set to a strong >=32-char secret.")
        if not allowed_origins or "*" in allowed_origins:
            raise RuntimeError("Production startup blocked: ALLOWED_ORIGINS must list explicit origins (no '*').")
    else:
        if not auth_enabled:
            warnings.append("AUTH_ENABLED is false (development mode only).")
        if not allowed_origins:
            warnings.append("ALLOWED_ORIGINS unset; using explicit localhost development origins.")

    return warnings

"""
routes/auth.py
--------------
Phase 3 Authentication & Session Status Endpoints.
"""

import os
from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field

from app.services.auth_service import (
    _get_jwt_ttl_seconds,
    authenticate_user,
    create_access_token,
    get_current_user,
    is_auth_enabled,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication & RBAC"])


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)


@router.get("/status")
def auth_status():
    return {
        "auth_enabled": is_auth_enabled(),
        "app_env": os.getenv("APP_ENV", "development").strip().lower(),
    }


@router.post("/login")
def login(payload: LoginRequest, response: Response):
    user = authenticate_user(payload.username, payload.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_CREDENTIALS", "message": "Invalid username or password."},
        )
    ttl = _get_jwt_ttl_seconds()
    token = create_access_token(user["username"], user["role"], expires_in=ttl)
    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        samesite="lax",
        secure=os.getenv("APP_ENV", "development").strip().lower() == "production",
        max_age=ttl,
    )
    return {
        "success": True,
        "access_token": token,
        "token_type": "bearer",
        "expires_in": ttl,
        "user": user,
    }


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie("access_token")
    return {"success": True}


@router.get("/me")
def me(user: dict = Depends(get_current_user)):
    return {"authenticated": True, "user": user}

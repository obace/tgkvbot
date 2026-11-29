from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from backend.db import db_session, get_config_map
from backend.deps import get_current_admin
from backend.security import (
    check_login_rate_limit,
    clear_login_attempts,
    create_access_token,
    hash_password,
    record_failed_login,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginRequest(BaseModel):
    password: str = Field(..., min_length=1)


class ChangePasswordRequest(BaseModel):
    old_password: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=4, max_length=128)


@router.post("/login")
def login(body: LoginRequest, request: Request):
    client_ip = request.client.host if request.client else "unknown"
    if not check_login_rate_limit(client_ip):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="登录尝试过于频繁，请 5 分钟后再试",
        )

    with db_session() as conn:
        row = conn.execute("SELECT password_hash FROM admin WHERE id=1").fetchone()
        if not row or not verify_password(body.password, row["password_hash"]):
            record_failed_login(client_ip)
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="密码错误")

        clear_login_attempts(client_ip)
        cfg = get_config_map(conn)
        token = create_access_token(cfg["jwt_secret"])
        return {"access_token": token, "token_type": "bearer"}


@router.get("/me")
def me(admin: str = Depends(get_current_admin)):
    return {"username": admin}


@router.post("/change-password")
def change_password(body: ChangePasswordRequest, _: str = Depends(get_current_admin)):
    with db_session() as conn:
        row = conn.execute("SELECT password_hash FROM admin WHERE id=1").fetchone()
        if not row or not verify_password(body.old_password, row["password_hash"]):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="原密码错误")
        conn.execute(
            "UPDATE admin SET password_hash=? WHERE id=1",
            (hash_password(body.new_password),),
        )
    return {"message": "密码已更新"}

from fastapi import Depends, HTTPException, Query, Request, status

from backend.db import db_session, get_config_map
from backend.security import verify_access_token


def get_current_admin(
    request: Request,
    token_query: str | None = Query(default=None, alias="token"),
) -> str:
    auth_header = request.headers.get("Authorization", "")
    token = ""
    if auth_header.startswith("Bearer "):
        token = auth_header[7:].strip()
    elif token_query:
        token = token_query.strip()

    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="未登录或登录已过期")

    with db_session() as conn:
        cfg = get_config_map(conn)
        secret = cfg.get("jwt_secret", "")

    payload = verify_access_token(token, secret)
    if not payload:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="登录凭证无效或已过期")
    return str(payload.get("sub", "admin"))

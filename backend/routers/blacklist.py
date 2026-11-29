import sqlite3
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from backend.db import db_session
from backend.deps import get_current_admin

router = APIRouter(prefix="/api/blacklist", tags=["blacklist"])


class BlacklistAddRequest(BaseModel):
    tg_user_id: str = Field(..., min_length=1, max_length=64)
    reason: str = Field(default="", max_length=255)


@router.get("")
def list_blacklist(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    search: str = Query(default=""),
    _: str = Depends(get_current_admin),
):
    conditions = []
    params: list = []
    if search.strip():
        q = f"%{search.strip()}%"
        conditions.append("(tg_user_id LIKE ? OR reason LIKE ?)")
        params.extend([q, q])

    where_sql = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    with db_session() as conn:
        total = conn.execute(f"SELECT COUNT(*) FROM blacklist {where_sql}", params).fetchone()[0]
        offset = (page - 1) * page_size
        rows = conn.execute(
            f"""
            SELECT * FROM blacklist
            {where_sql}
            ORDER BY id DESC
            LIMIT ? OFFSET ?
            """,
            [*params, page_size, offset],
        ).fetchall()
        return {
            "items": [dict(r) for r in rows],
            "total": total,
            "page": page,
            "page_size": page_size,
        }


@router.post("", status_code=status.HTTP_201_CREATED)
def add_blacklist(body: BlacklistAddRequest, _: str = Depends(get_current_admin)):
    uid = body.tg_user_id.strip()
    if not uid:
        raise HTTPException(status_code=400, detail="TG 用户 ID 不能为空")
    with db_session() as conn:
        try:
            cur = conn.execute(
                "INSERT INTO blacklist (tg_user_id, reason) VALUES (?, ?)",
                (uid, body.reason.strip()),
            )
            row = conn.execute("SELECT * FROM blacklist WHERE id=?", (cur.lastrowid,)).fetchone()
            return dict(row)
        except sqlite3.IntegrityError:
            raise HTTPException(status_code=400, detail="该用户已在黑名单中")


@router.delete("/{tg_user_id}")
def remove_blacklist(tg_user_id: str, _: str = Depends(get_current_admin)):
    with db_session() as conn:
        cur = conn.execute("DELETE FROM blacklist WHERE tg_user_id=?", (tg_user_id.strip(),))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="黑名单中未找到该用户")
    return {"message": "已移出黑名单"}

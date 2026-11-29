import csv
import io
import sqlite3
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from backend.db import db_session
from backend.deps import get_current_admin

router = APIRouter(prefix="/api/claims", tags=["claims"])


class ClearClaimsRequest(BaseModel):
    group_id: int | None = None


@router.get("")
def list_claims(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    group_id: int | None = Query(default=None),
    search: str = Query(default=""),
    _: str = Depends(get_current_admin),
):
    conditions = []
    params: list = []
    if group_id is not None:
        conditions.append("cl.group_id = ?")
        params.append(group_id)
    if search.strip():
        q = f"%{search.strip()}%"
        conditions.append("(cl.tg_user_id LIKE ? OR cl.tg_username LIKE ? OR cl.tg_fullname LIKE ? OR cl.code LIKE ?)")
        params.extend([q, q, q, q])

    where_sql = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    with db_session() as conn:
        total = conn.execute(f"SELECT COUNT(*) FROM claims cl {where_sql}", params).fetchone()[0]
        offset = (page - 1) * page_size
        rows = conn.execute(
            f"""
            SELECT
                cl.*,
                g.name AS group_name,
                EXISTS(SELECT 1 FROM blacklist b WHERE b.tg_user_id = cl.tg_user_id) AS is_blacklisted
            FROM claims cl
            LEFT JOIN code_groups g ON g.id = cl.group_id
            {where_sql}
            ORDER BY cl.id DESC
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


@router.delete("/{claim_id}")
def revoke_claim(
    claim_id: int,
    restore_code: bool = Query(default=False),
    _: str = Depends(get_current_admin),
):
    with db_session() as conn:
        row = conn.execute("SELECT id, group_id, code FROM claims WHERE id=?", (claim_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="领取记录不存在")
        conn.execute("DELETE FROM claims WHERE id=?", (claim_id,))
        restored = False
        if restore_code:
            try:
                conn.execute("INSERT INTO codes (group_id, code) VALUES (?, ?)", (row["group_id"], row["code"]))
                restored = True
            except sqlite3.IntegrityError:
                restored = False
        return {"message": "已撤销领取记录", "restored": restored}


@router.post("/clear")
def clear_claims(body: ClearClaimsRequest, _: str = Depends(get_current_admin)):
    with db_session() as conn:
        if body.group_id is not None:
            cur = conn.execute("DELETE FROM claims WHERE group_id=?", (body.group_id,))
        else:
            cur = conn.execute("DELETE FROM claims")
        return {"deleted": cur.rowcount}


@router.get("/export")
def export_claims(
    group_id: int | None = Query(default=None),
    _: str = Depends(get_current_admin),
):
    with db_session() as conn:
        if group_id is not None:
            rows = conn.execute(
                """
                SELECT cl.*, g.name AS group_name
                FROM claims cl LEFT JOIN code_groups g ON g.id = cl.group_id
                WHERE cl.group_id=? ORDER BY cl.id DESC
                """,
                (group_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT cl.*, g.name AS group_name
                FROM claims cl LEFT JOIN code_groups g ON g.id = cl.group_id
                ORDER BY cl.id DESC
                """
            ).fetchall()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["id", "group", "tg_user_id", "tg_username", "tg_fullname", "code", "claimed_at"])
    for r in rows:
        writer.writerow([
            r["id"],
            r["group_name"] or "",
            r["tg_user_id"],
            r["tg_username"],
            r["tg_fullname"],
            r["code"],
            r["claimed_at"],
        ])
    return StreamingResponse(
        iter([("\ufeff" + buf.getvalue()).encode("utf-8")]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="claims.csv"'},
    )

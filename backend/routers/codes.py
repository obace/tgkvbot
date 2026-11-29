import csv
import io
import sqlite3
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from backend.db import db_session
from backend.deps import get_current_admin

router = APIRouter(prefix="/api/codes", tags=["codes"])


class BatchAddRequest(BaseModel):
    group_id: int = 1
    raw_text: str = Field(..., min_length=1)


class BatchDeleteRequest(BaseModel):
    ids: list[int] = Field(..., min_length=1)


class ClearCodesRequest(BaseModel):
    group_id: int | None = None


@router.get("")
def list_codes(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    group_id: int | None = Query(default=None),
    search: str = Query(default=""),
    _: str = Depends(get_current_admin),
):
    conditions = []
    params: list = []
    if group_id is not None:
        conditions.append("c.group_id = ?")
        params.append(group_id)
    if search.strip():
        conditions.append("c.code LIKE ?")
        params.append(f"%{search.strip()}%")

    where_sql = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    with db_session() as conn:
        total = conn.execute(f"SELECT COUNT(*) FROM codes c {where_sql}", params).fetchone()[0]
        offset = (page - 1) * page_size
        rows = conn.execute(
            f"""
            SELECT c.id, c.group_id, g.name AS group_name, c.code, c.created_at
            FROM codes c
            LEFT JOIN code_groups g ON g.id = c.group_id
            {where_sql}
            ORDER BY c.id DESC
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


@router.post("/batch")
def batch_add_codes(body: BatchAddRequest, _: str = Depends(get_current_admin)):
    raw_items = [c.strip() for c in body.raw_text.replace(",", "\n").splitlines() if c.strip()]
    # Deduplicate while preserving order
    unique_items = list(dict.fromkeys(raw_items))
    if not unique_items:
        raise HTTPException(status_code=400, detail="未检测到有效激活码")

    with db_session() as conn:
        group = conn.execute("SELECT id FROM code_groups WHERE id=?", (body.group_id,)).fetchone()
        if not group:
            raise HTTPException(status_code=404, detail="目标分组不存在")

        added = 0
        for code in unique_items:
            try:
                conn.execute("INSERT INTO codes (group_id, code) VALUES (?, ?)", (body.group_id, code))
                added += 1
            except sqlite3.IntegrityError:
                pass

    return {
        "total_input": len(raw_items),
        "unique_input": len(unique_items),
        "added": added,
        "skipped": len(raw_items) - added,
    }


@router.delete("/{code_id}")
def delete_code(code_id: int, _: str = Depends(get_current_admin)):
    with db_session() as conn:
        cur = conn.execute("DELETE FROM codes WHERE id=?", (code_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="激活码不存在")
    return {"message": "已删除"}


@router.post("/batch-delete")
def batch_delete_codes(body: BatchDeleteRequest, _: str = Depends(get_current_admin)):
    placeholders = ",".join("?" for _ in body.ids)
    with db_session() as conn:
        cur = conn.execute(f"DELETE FROM codes WHERE id IN ({placeholders})", body.ids)
        return {"deleted": cur.rowcount}


@router.post("/clear")
def clear_codes(body: ClearCodesRequest, _: str = Depends(get_current_admin)):
    with db_session() as conn:
        if body.group_id is not None:
            cur = conn.execute("DELETE FROM codes WHERE group_id=?", (body.group_id,))
        else:
            cur = conn.execute("DELETE FROM codes")
        return {"deleted": cur.rowcount}


@router.get("/export")
def export_codes(
    group_id: int | None = Query(default=None),
    fmt: str = Query(default="txt", pattern="^(txt|csv)$"),
    _: str = Depends(get_current_admin),
):
    with db_session() as conn:
        if group_id is not None:
            rows = conn.execute(
                """
                SELECT c.code, g.name AS group_name, c.created_at
                FROM codes c LEFT JOIN code_groups g ON g.id = c.group_id
                WHERE c.group_id=? ORDER BY c.id ASC
                """,
                (group_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT c.code, g.name AS group_name, c.created_at
                FROM codes c LEFT JOIN code_groups g ON g.id = c.group_id
                ORDER BY c.id ASC
                """
            ).fetchall()

    if fmt == "txt":
        content = "\n".join(r["code"] for r in rows)
        return StreamingResponse(
            iter([content.encode("utf-8")]),
            media_type="text/plain; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="codes.txt"'},
        )

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["code", "group", "created_at"])
    for r in rows:
        writer.writerow([r["code"], r["group_name"] or "", r["created_at"]])
    return StreamingResponse(
        iter([("\ufeff" + buf.getvalue()).encode("utf-8")]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="codes.csv"'},
    )

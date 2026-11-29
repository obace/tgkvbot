from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from backend.cf_service import CFKVError, clear_cf_kv, generate_and_push_kv, get_cf_key_count
from backend.db import db_session, get_config_map
from backend.deps import get_current_admin

router = APIRouter(prefix="/api/cf-kv", tags=["cf-kv"])


def _get_cf_creds() -> tuple[str, str, str]:
    with db_session() as conn:
        cfg = get_config_map(conn)
    account_id = cfg.get("cf_account_id", "").strip()
    namespace_id = cfg.get("cf_kv_namespace_id", "").strip()
    api_token = cfg.get("cf_api_token", "").strip()
    if not account_id or not namespace_id or not api_token:
        raise HTTPException(
            status_code=400,
            detail="请先在「机器人与告警」设置页面填写完整的 Cloudflare Account ID、KV Namespace ID 和 API Token",
        )
    return account_id, namespace_id, api_token


class GenerateKVRequest(BaseModel):
    count: int = Field(default=40, ge=1, le=2000)
    sync_to_local: bool = True


class ClearKVRequest(BaseModel):
    clear_local: bool = False


@router.get("/status")
async def get_cf_kv_status(_: str = Depends(get_current_admin)):
    with db_session() as conn:
        cfg = get_config_map(conn)
    account_id = cfg.get("cf_account_id", "").strip()
    namespace_id = cfg.get("cf_kv_namespace_id", "").strip()
    api_token = cfg.get("cf_api_token", "").strip()
    if not account_id or not namespace_id or not api_token:
        return {"configured": False, "key_count": 0}

    try:
        key_count = await get_cf_key_count(account_id, namespace_id, api_token)
        return {"configured": True, "key_count": key_count}
    except CFKVError as exc:
        return {"configured": True, "key_count": None, "error": exc.message}
    except Exception as exc:
        return {"configured": True, "key_count": None, "error": str(exc)}


@router.post("/generate")
async def api_generate_kv(body: GenerateKVRequest, _: str = Depends(get_current_admin)):
    account_id, namespace_id, api_token = _get_cf_creds()
    try:
        codes, added_local = await generate_and_push_kv(
            account_id, namespace_id, api_token, body.count, body.sync_to_local
        )
    except CFKVError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)

    return {
        "generated": len(codes),
        "added_local": added_local,
        "codes": codes,
    }


@router.post("/clear")
async def api_clear_kv(body: ClearKVRequest, _: str = Depends(get_current_admin)):
    account_id, namespace_id, api_token = _get_cf_creds()
    try:
        deleted_cf, deleted_local = await clear_cf_kv(
            account_id, namespace_id, api_token, clear_local=body.clear_local
        )
    except CFKVError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)

    return {"deleted_cf": deleted_cf, "deleted_local": deleted_local}

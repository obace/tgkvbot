import secrets
import sqlite3
import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from backend.db import db_session, get_config_map
from backend.deps import get_current_admin

router = APIRouter(prefix="/api/cf-kv", tags=["cf-kv"])

# Exact character sets from /root/cfworker.js
_POOL_A = "ABCDEFGHIJKLMNOPQRSTUVWXTZ"
_POOL_B = "abcdefghiklmnopqrstuvwxyz"
_POOL_C = "1234567890"
_POOLS = [_POOL_A, _POOL_B, _POOL_C]


def _gen_kv_pair() -> tuple[str, str]:
    k = "".join(secrets.choice(_POOLS[i % 3]) for i in range(8))
    v = "".join(secrets.choice(_POOLS[i % 3]) for i in range(6))
    return k, v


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


def _cf_base_url(account_id: str, namespace_id: str) -> str:
    return f"https://api.cloudflare.com/client/v4/accounts/{account_id}/storage/kv/namespaces/{namespace_id}"


def _cf_headers(api_token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {api_token}", "Content-Type": "application/json"}


async def _list_all_cf_keys(client: httpx.AsyncClient, base_url: str, headers: dict[str, str]) -> list[str]:
    keys: list[str] = []
    cursor: str | None = None
    while True:
        params = {"limit": 1000}
        if cursor:
            params["cursor"] = cursor
        resp = await client.get(f"{base_url}/keys", headers=headers, params=params)
        data = resp.json()
        if not resp.is_success or not data.get("success"):
            errs = data.get("errors") or [{"message": resp.text}]
            raise HTTPException(status_code=502, detail=f"Cloudflare API 错误: {errs[0].get('message', '未知错误')}")
        for item in data.get("result", []):
            keys.append(item["name"])
        cursor = (data.get("result_info") or {}).get("cursor")
        if not cursor:
            break
    return keys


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

    base_url = _cf_base_url(account_id, namespace_id)
    headers = _cf_headers(api_token)
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            keys = await _list_all_cf_keys(client, base_url, headers)
        return {"configured": True, "key_count": len(keys)}
    except HTTPException as exc:
        return {"configured": True, "key_count": None, "error": exc.detail}
    except Exception as exc:
        return {"configured": True, "key_count": None, "error": str(exc)}


@router.post("/generate")
async def generate_and_push_kv(body: GenerateKVRequest, _: str = Depends(get_current_admin)):
    account_id, namespace_id, api_token = _get_cf_creds()
    base_url = _cf_base_url(account_id, namespace_id)
    headers = _cf_headers(api_token)

    pairs: dict[str, str] = {}
    while len(pairs) < body.count:
        k, v = _gen_kv_pair()
        pairs[k] = v

    kv_payload = [{"key": k, "value": v} for k, v in pairs.items()]
    codes = [f"{k}@{v}" for k, v in pairs.items()]

    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.put(f"{base_url}/bulk", headers=headers, json=kv_payload)
            data = resp.json()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"请求 Cloudflare API 失败: {exc}")

    if not resp.is_success or not data.get("success"):
        errs = data.get("errors") or [{"message": resp.text}]
        raise HTTPException(status_code=502, detail=f"写入 CF KV 失败: {errs[0].get('message', '未知错误')}")

    added_local = 0
    if body.sync_to_local:
        with db_session() as conn:
            for code in codes:
                try:
                    conn.execute("INSERT INTO codes (group_id, code) VALUES (1, ?)", (code,))
                    added_local += 1
                except sqlite3.IntegrityError:
                    pass

    return {
        "generated": len(codes),
        "added_local": added_local,
        "codes": codes,
    }


@router.post("/clear")
async def clear_cf_kv(body: ClearKVRequest, _: str = Depends(get_current_admin)):
    account_id, namespace_id, api_token = _get_cf_creds()
    base_url = _cf_base_url(account_id, namespace_id)
    headers = _cf_headers(api_token)

    deleted_cf = 0
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            keys = await _list_all_cf_keys(client, base_url, headers)
            # Bulk delete supports up to 10,000 keys per request
            for i in range(0, len(keys), 10000):
                batch = keys[i : i + 10000]
                resp = await client.post(f"{base_url}/bulk/delete", headers=headers, json=batch)
                data = resp.json()
                if not resp.is_success or not data.get("success"):
                    errs = data.get("errors") or [{"message": resp.text}]
                    raise HTTPException(status_code=502, detail=f"清空 CF KV 失败: {errs[0].get('message', '未知错误')}")
                deleted_cf += len(batch)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"请求 Cloudflare API 失败: {exc}")

    deleted_local = 0
    if body.clear_local:
        with db_session() as conn:
            cur = conn.execute("DELETE FROM codes")
            deleted_local = cur.rowcount

    return {"deleted_cf": deleted_cf, "deleted_local": deleted_local}

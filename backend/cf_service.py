import secrets
import sqlite3
import httpx

from backend.db import db_session

_POOL_A = "ABCDEFGHIJKLMNOPQRSTUVWXTZ"
_POOL_B = "abcdefghiklmnopqrstuvwxyz"
_POOL_C = "1234567890"
_POOLS = [_POOL_A, _POOL_B, _POOL_C]


class CFKVError(Exception):
    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def gen_kv_pair() -> tuple[str, str]:
    k = "".join(secrets.choice(_POOLS[i % 3]) for i in range(8))
    v = "".join(secrets.choice(_POOLS[i % 3]) for i in range(6))
    return k, v


def cf_base_url(account_id: str, namespace_id: str) -> str:
    return f"https://api.cloudflare.com/client/v4/accounts/{account_id}/storage/kv/namespaces/{namespace_id}"


def cf_headers(api_token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {api_token}", "Content-Type": "application/json"}


async def list_all_cf_keys(client: httpx.AsyncClient, base_url: str, headers: dict[str, str]) -> list[str]:
    keys: list[str] = []
    cursor: str | None = None
    while True:
        params: dict[str, str | int] = {"limit": 1000}
        if cursor:
            params["cursor"] = cursor
        resp = await client.get(f"{base_url}/keys", headers=headers, params=params)
        data = resp.json()
        if not resp.is_success or not data.get("success"):
            errs = data.get("errors") or [{"message": resp.text}]
            raise CFKVError(f"Cloudflare API 错误: {errs[0].get('message', '未知错误')}")
        for item in data.get("result", []):
            keys.append(item["name"])
        cursor = (data.get("result_info") or {}).get("cursor")
        if not cursor:
            break
    return keys


async def get_cf_key_count(account_id: str, namespace_id: str, api_token: str) -> int:
    base_url = cf_base_url(account_id, namespace_id)
    headers = cf_headers(api_token)
    async with httpx.AsyncClient(timeout=15.0) as client:
        keys = await list_all_cf_keys(client, base_url, headers)
    return len(keys)


async def generate_and_push_kv(
    account_id: str,
    namespace_id: str,
    api_token: str,
    count: int,
    sync_to_local: bool = True,
) -> tuple[list[str], int]:
    base_url = cf_base_url(account_id, namespace_id)
    headers = cf_headers(api_token)

    pairs: dict[str, str] = {}
    while len(pairs) < count:
        k, v = gen_kv_pair()
        pairs[k] = v

    kv_payload = [{"key": k, "value": v} for k, v in pairs.items()]
    codes = [f"{k}@{v}" for k, v in pairs.items()]

    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.put(f"{base_url}/bulk", headers=headers, json=kv_payload)
            data = resp.json()
    except Exception as exc:
        raise CFKVError(f"请求 Cloudflare API 失败: {exc}")

    if not resp.is_success or not data.get("success"):
        errs = data.get("errors") or [{"message": resp.text}]
        raise CFKVError(f"写入 CF KV 失败: {errs[0].get('message', '未知错误')}")

    added_local = 0
    if sync_to_local:
        with db_session() as conn:
            for code in codes:
                try:
                    conn.execute("INSERT INTO codes (group_id, code) VALUES (1, ?)", (code,))
                    added_local += 1
                except sqlite3.IntegrityError:
                    pass

    return codes, added_local


async def clear_cf_kv(
    account_id: str,
    namespace_id: str,
    api_token: str,
    clear_local: bool = False,
) -> tuple[int, int]:
    base_url = cf_base_url(account_id, namespace_id)
    headers = cf_headers(api_token)

    deleted_cf = 0
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            keys = await list_all_cf_keys(client, base_url, headers)
            for i in range(0, len(keys), 10000):
                batch = keys[i : i + 10000]
                resp = await client.post(f"{base_url}/bulk/delete", headers=headers, json=batch)
                data = resp.json()
                if not resp.is_success or not data.get("success"):
                    errs = data.get("errors") or [{"message": resp.text}]
                    raise CFKVError(f"清空 CF KV 失败: {errs[0].get('message', '未知错误')}")
                deleted_cf += len(batch)
    except CFKVError:
        raise
    except Exception as exc:
        raise CFKVError(f"请求 Cloudflare API 失败: {exc}")

    deleted_local = 0
    if clear_local:
        with db_session() as conn:
            cur = conn.execute("DELETE FROM codes")
            deleted_local = cur.rowcount

    return deleted_cf, deleted_local

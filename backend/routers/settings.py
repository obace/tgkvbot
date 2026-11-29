import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from backend.db import bump_bot_config_version, db_session, get_config_map
from backend.deps import get_current_admin

router = APIRouter(prefix="/api/settings", tags=["settings"])

EDITABLE_KEYS = [
    "service_bot_token",
    "notify_bot_token",
    "notify_chat_id",
    "low_stock_threshold",
    "site_url",
    "welcome_text",
    "tutorial_text",
    "help_text",
]


class SettingsUpdateRequest(BaseModel):
    service_bot_token: str = ""
    notify_bot_token: str = ""
    notify_chat_id: str = ""
    low_stock_threshold: int = Field(default=5, ge=0, le=10000)
    require_username: bool = True
    site_url: str = ""
    welcome_text: str = ""
    tutorial_text: str = ""
    help_text: str = ""
    welcome_text_en: str = ""
    tutorial_text_en: str = ""
    help_text_en: str = ""
    cf_account_id: str = ""
    cf_kv_namespace_id: str = ""
    cf_api_token: str = ""
    auto_replenish_enabled: bool = False
    auto_replenish_threshold: int = Field(default=10, ge=0, le=10000)
    auto_replenish_count: int = Field(default=100, ge=1, le=2000)
    auto_replenish_clear_old: bool = True


class TestNotifyRequest(BaseModel):
    notify_bot_token: str | None = None
    notify_chat_id: str | None = None


@router.get("")
def get_settings(_: str = Depends(get_current_admin)):
    with db_session() as conn:
        cfg = get_config_map(conn)
        return {
            "service_bot_token": cfg.get("service_bot_token", ""),
            "notify_bot_token": cfg.get("notify_bot_token", ""),
            "notify_chat_id": cfg.get("notify_chat_id", ""),
            "low_stock_threshold": int(cfg.get("low_stock_threshold", "5") or 5),
            "require_username": cfg.get("require_username", "1") == "1",
            "site_url": cfg.get("site_url", ""),
            "welcome_text": cfg.get("welcome_text", ""),
            "tutorial_text": cfg.get("tutorial_text", ""),
            "help_text": cfg.get("help_text", ""),
            "welcome_text_en": cfg.get("welcome_text_en", ""),
            "tutorial_text_en": cfg.get("tutorial_text_en", ""),
            "help_text_en": cfg.get("help_text_en", ""),
            "cf_account_id": cfg.get("cf_account_id", ""),
            "cf_kv_namespace_id": cfg.get("cf_kv_namespace_id", ""),
            "cf_api_token": cfg.get("cf_api_token", ""),
            "auto_replenish_enabled": cfg.get("auto_replenish_enabled", "0") == "1",
            "auto_replenish_threshold": int(cfg.get("auto_replenish_threshold", "10") or 10),
            "auto_replenish_count": int(cfg.get("auto_replenish_count", "100") or 100),
            "auto_replenish_clear_old": cfg.get("auto_replenish_clear_old", "1") == "1",
        }


@router.put("")
def update_settings(body: SettingsUpdateRequest, _: str = Depends(get_current_admin)):
    notify_token = body.notify_bot_token.strip()
    notify_chat_id = body.notify_chat_id.strip()
    if bool(notify_token) ^ bool(notify_chat_id):
        raise HTTPException(status_code=400, detail="通知机器人 Token 和接收 Chat ID 需同时填写或同时留空")

    with db_session() as conn:
        old_cfg = get_config_map(conn)
        new_service_token = body.service_bot_token.strip()
        token_changed = new_service_token != old_cfg.get("service_bot_token", "")

        updates = {
            "service_bot_token": new_service_token,
            "notify_bot_token": notify_token,
            "notify_chat_id": notify_chat_id,
            "low_stock_threshold": str(body.low_stock_threshold),
            "require_username": "1" if body.require_username else "0",
            "site_url": body.site_url.strip(),
            "welcome_text": body.welcome_text,
            "tutorial_text": body.tutorial_text,
            "help_text": body.help_text,
            "welcome_text_en": body.welcome_text_en,
            "tutorial_text_en": body.tutorial_text_en,
            "help_text_en": body.help_text_en,
            "cf_account_id": body.cf_account_id.strip(),
            "cf_kv_namespace_id": body.cf_kv_namespace_id.strip(),
            "cf_api_token": body.cf_api_token.strip(),
            "auto_replenish_enabled": "1" if body.auto_replenish_enabled else "0",
            "auto_replenish_threshold": str(body.auto_replenish_threshold),
            "auto_replenish_count": str(body.auto_replenish_count),
            "auto_replenish_clear_old": "1" if body.auto_replenish_clear_old else "0",
        }
        for k, v in updates.items():
            conn.execute("INSERT OR REPLACE INTO config (key, value) VALUES (?, ?)", (k, v))

        bump_bot_config_version(conn, request_restart=token_changed)

    return {"message": "配置已保存", "restart_triggered": token_changed}


@router.post("/test-notify")
async def test_notify(body: TestNotifyRequest, _: str = Depends(get_current_admin)):
    with db_session() as conn:
        cfg = get_config_map(conn)
    token = (body.notify_bot_token if body.notify_bot_token is not None else cfg.get("notify_bot_token", "")).strip()
    chat_id = (body.notify_chat_id if body.notify_chat_id is not None else cfg.get("notify_chat_id", "")).strip()

    if not token or not chat_id:
        raise HTTPException(status_code=400, detail="请先填写通知机器人 Token 和 Chat ID")

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": "✅ <b>测试通知成功</b>\n\n您的激活码管理后台通知机器人配置正常。",
        "parse_mode": "HTML",
    }
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(url, json=payload)
            data = resp.json()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"请求 Telegram API 失败: {exc}")

    if not data.get("ok"):
        raise HTTPException(status_code=400, detail=f"Telegram 返回错误: {data.get('description', '未知错误')}")
    return {"message": "测试消息发送成功"}


@router.post("/restart-bot")
def restart_bot(_: str = Depends(get_current_admin)):
    with db_session() as conn:
        bump_bot_config_version(conn, request_restart=True)
    return {"message": "已向 Bot 进程发送重启指令"}

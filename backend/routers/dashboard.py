from datetime import datetime
from fastapi import APIRouter, Depends

from backend.db import db_session, get_config_map
from backend.deps import get_current_admin

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("")
def get_dashboard(_: str = Depends(get_current_admin)):
    with db_session() as conn:
        available = conn.execute("SELECT COUNT(*) FROM codes").fetchone()[0]
        claimed = conn.execute("SELECT COUNT(*) FROM claims").fetchone()[0]
        today_claimed = conn.execute(
            "SELECT COUNT(*) FROM claims WHERE date(claimed_at) = date('now','localtime')"
        ).fetchone()[0]
        blacklist_count = conn.execute("SELECT COUNT(*) FROM blacklist").fetchone()[0]

        logs = conn.execute(
            "SELECT id, level, message, created_at FROM bot_logs ORDER BY id DESC LIMIT 30"
        ).fetchall()

        cfg = get_config_map(conn)
        heartbeat = cfg.get("bot_heartbeat_at", "")
        bot_status = cfg.get("bot_status", "stopped")
        if heartbeat and bot_status == "running":
            try:
                hb_dt = datetime.fromisoformat(heartbeat)
                if (datetime.now() - hb_dt).total_seconds() > 35:
                    bot_status = "offline"
            except ValueError:
                pass

        return {
            "stats": {
                "total": available + claimed,
                "available": available,
                "claimed": claimed,
                "today_claimed": today_claimed,
                "blacklist_count": blacklist_count,
                "low_stock_threshold": int(cfg.get("low_stock_threshold", "5") or 5),
            },
            "bot": {
                "status": bot_status,
                "detail": cfg.get("bot_status_detail", ""),
                "heartbeat_at": heartbeat,
                "has_service_token": bool(cfg.get("service_bot_token", "").strip()),
                "has_notify": bool(
                    cfg.get("notify_bot_token", "").strip() and cfg.get("notify_chat_id", "").strip()
                ),
            },
            "logs": [dict(l) for l in logs],
        }

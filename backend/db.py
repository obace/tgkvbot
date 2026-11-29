import os
import secrets
import sqlite3
from contextlib import contextmanager
from typing import Iterator

DEFAULT_DB_PATH = os.environ.get("TGBOT_DB", os.path.join(os.path.dirname(os.path.dirname(__file__)), "data.db"))

DEFAULT_WELCOME = (
    "👋 你好，<b>{name}</b>！欢迎使用自助发码服务\n\n"
    "<blockquote>📌 领取与使用流程：\n"
    "1️⃣ 点击下方「🎟️ 领取激活码」获取专属激活码\n"
    "2️⃣ 打开注册地址：{site_url}\n"
    "3️⃣ 填写激活码完成注册并登录激活</blockquote>\n\n"
    "💡 提示：每位用户限领 1 个，领取前请确认已设置 Telegram <code>@username</code>。"
)

DEFAULT_TUTORIAL = (
    "📖 <b>使用教程</b>\n\n"
    "<b>第一步：获取激活码</b>\n"
    "点击下方「🎟️ 领取激活码」或直接发送 /get，系统将为您分配 1 个专属激活码（轻点激活码即可复制）。\n\n"
    "<b>第二步：注册账号</b>\n"
    "打开注册地址：{site_url}\n"
    "按页面提示输入激活码完成账号注册。\n\n"
    "<b>第三步：登录使用</b>\n"
    "使用刚注册的账号登录对应客户端即可完成激活。\n\n"
    "<blockquote>⚠️ 温馨提示：\n"
    "• 每位用户仅限领取 1 次，请妥善保存激活码\n"
    "• 忘记已领激活码可随时点击「📦 我的激活码」或发送 /my 找回</blockquote>"
)

DEFAULT_HELP = (
    "❓ <b>帮助中心</b>\n\n"
    "<b>常用指令：</b>\n"
    "• /start — 打开主菜单\n"
    "• /get — 领取专属激活码\n"
    "• /my — 查看已领取的激活码\n"
    "• /help — 查看本帮助说明\n\n"
    "🔗 注册地址：{site_url}\n\n"
    "<blockquote>💡 若提示需要设置用户名，请前往 Telegram「设置 → 编辑个人资料 → 用户名」设置 @username 后重试。</blockquote>"
)

DEFAULT_WELCOME_EN = (
    "👋 Hi, <b>{name}</b>! Welcome to the Activation Code Service\n\n"
    "<blockquote>📌 How it works:\n"
    "1️⃣ Tap \"🎟️ Get Activation Code\" below to claim your code\n"
    "2️⃣ Visit the registration site:\n{site_url}\n"
    "3️⃣ Enter your code to register and activate</blockquote>\n\n"
    "💡 Note: One code per user. Please make sure your Telegram <code>@username</code> is set."
)

DEFAULT_TUTORIAL_EN = (
    "📖 <b>Step-by-Step Guide</b>\n\n"
    "<b>Step 1: Get your code</b>\n"
    "Tap \"🎟️ Get Activation Code\" below or send /get to receive your code (tap the code to copy).\n\n"
    "<b>Step 2: Register your account</b>\n"
    "Open the registration site:\n{site_url}\n"
    "Enter your activation code to complete registration.\n\n"
    "<b>Step 3: Sign in & Activate</b>\n"
    "Sign in to your app with the new account to activate.\n\n"
    "<blockquote>⚠️ Important:\n"
    "• Limited to 1 code per user — keep it safe\n"
    "• Lost your code? Tap \"📦 My Codes\" or send /my anytime</blockquote>"
)

DEFAULT_HELP_EN = (
    "❓ <b>Help Center</b>\n\n"
    "<b>Available Commands:</b>\n"
    "• /start — Main menu\n"
    "• /get — Claim your activation code\n"
    "• /my — View your claimed codes\n"
    "• /help — Show this help\n\n"
    "🔗 Registration site:\n{site_url}\n\n"
    "<blockquote>💡 If prompted for a username, go to Telegram Settings → Edit Profile → Username to set your @username, then try again.</blockquote>"
)


def get_connection(db_path: str | None = None) -> sqlite3.Connection:
    path = db_path or DEFAULT_DB_PATH
    conn = sqlite3.connect(path, timeout=15, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=10000")
    return conn


@contextmanager
def db_session(db_path: str | None = None) -> Iterator[sqlite3.Connection]:
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _table_columns(conn: sqlite3.Connection, table_name: str) -> list[str]:
    return [row["name"] for row in conn.execute(f"PRAGMA table_info({table_name})").fetchall()]


def _migrate_legacy_tables(conn: sqlite3.Connection) -> None:
    # 1. Migrate legacy codes table if it still has tg_user_id
    code_cols = _table_columns(conn, "codes")
    if "tg_user_id" in code_cols:
        conn.execute(
            """
            INSERT OR IGNORE INTO claims (group_id, tg_user_id, tg_username, tg_fullname, code, claimed_at)
            SELECT 1, c.tg_user_id, '', '', c.code, COALESCE(c.claimed_at, datetime('now','localtime'))
            FROM codes c
            WHERE c.tg_user_id IS NOT NULL
            """
        )
        conn.execute("DELETE FROM codes WHERE tg_user_id IS NOT NULL")

    if "group_id" not in code_cols:
        conn.execute("ALTER TABLE codes RENAME TO codes_legacy")
        conn.execute(
            """
            CREATE TABLE codes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                group_id INTEGER NOT NULL DEFAULT 1,
                code TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT (datetime('now','localtime')),
                UNIQUE(group_id, code),
                FOREIGN KEY(group_id) REFERENCES code_groups(id) ON DELETE CASCADE
            )
            """
        )
        conn.execute("INSERT OR IGNORE INTO codes (group_id, code) SELECT 1, code FROM codes_legacy")
        conn.execute("DROP TABLE codes_legacy")

    # 2. Migrate legacy claims table (remove UNIQUE on tg_user_id, add group_id)
    claim_cols = _table_columns(conn, "claims")
    if "group_id" not in claim_cols:
        conn.execute("ALTER TABLE claims RENAME TO claims_legacy")
        conn.execute(
            """
            CREATE TABLE claims (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                group_id INTEGER NOT NULL DEFAULT 1,
                tg_user_id TEXT NOT NULL,
                tg_username TEXT DEFAULT '',
                tg_fullname TEXT DEFAULT '',
                code TEXT NOT NULL,
                claimed_at TIMESTAMP DEFAULT (datetime('now','localtime')),
                FOREIGN KEY(group_id) REFERENCES code_groups(id) ON DELETE CASCADE
            )
            """
        )
        conn.execute(
            """
            INSERT INTO claims (group_id, tg_user_id, tg_username, tg_fullname, code, claimed_at)
            SELECT 1, tg_user_id, COALESCE(tg_username, ''), COALESCE(tg_fullname, ''), code,
                   COALESCE(claimed_at, datetime('now','localtime'))
            FROM claims_legacy
            """
        )
        conn.execute("DROP TABLE claims_legacy")


def init_db(db_path: str | None = None) -> None:
    from backend.security import hash_password

    with db_session(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS config (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS admin (
                id INTEGER PRIMARY KEY,
                password_hash TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS code_groups (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                max_claims_per_user INTEGER NOT NULL DEFAULT 1,
                is_active INTEGER NOT NULL DEFAULT 1,
                sort_order INTEGER NOT NULL DEFAULT 0,
                created_at TIMESTAMP DEFAULT (datetime('now','localtime'))
            );
            CREATE TABLE IF NOT EXISTS codes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                group_id INTEGER NOT NULL DEFAULT 1,
                code TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT (datetime('now','localtime')),
                UNIQUE(group_id, code),
                FOREIGN KEY(group_id) REFERENCES code_groups(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS claims (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                group_id INTEGER NOT NULL DEFAULT 1,
                tg_user_id TEXT NOT NULL,
                tg_username TEXT NOT NULL DEFAULT '',
                tg_fullname TEXT NOT NULL DEFAULT '',
                code TEXT NOT NULL,
                claimed_at TIMESTAMP DEFAULT (datetime('now','localtime')),
                FOREIGN KEY(group_id) REFERENCES code_groups(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS blacklist (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tg_user_id TEXT UNIQUE NOT NULL,
                reason TEXT NOT NULL DEFAULT '',
                created_at TIMESTAMP DEFAULT (datetime('now','localtime'))
            );
            CREATE TABLE IF NOT EXISTS bot_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                level TEXT NOT NULL DEFAULT 'INFO',
                message TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT (datetime('now','localtime'))
            );
            CREATE TABLE IF NOT EXISTS user_lang (
                tg_user_id TEXT PRIMARY KEY,
                lang TEXT NOT NULL DEFAULT 'en'
            );
            """
        )

        # Ensure default group exists before migrating foreign keys
        conn.execute(
            """
            INSERT OR IGNORE INTO code_groups (id, name, description, max_claims_per_user, is_active, sort_order)
            VALUES (1, '默认分组', '系统默认激活码分组', 1, 1, 0)
            """
        )

        _migrate_legacy_tables(conn)

        conn.execute("CREATE INDEX IF NOT EXISTS idx_codes_group ON codes(group_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_claims_user_group ON claims(tg_user_id, group_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_claims_at ON claims(claimed_at)")

        if not conn.execute("SELECT 1 FROM admin LIMIT 1").fetchone():
            conn.execute("INSERT INTO admin (id, password_hash) VALUES (1, ?)", (hash_password("admin"),))

        # Migrate legacy bot_token if present
        legacy = conn.execute("SELECT value FROM config WHERE key='bot_token'").fetchone()
        service = conn.execute("SELECT value FROM config WHERE key='service_bot_token'").fetchone()
        if legacy and legacy["value"] and (not service or not service["value"]):
            conn.execute(
                "INSERT OR REPLACE INTO config (key, value) VALUES ('service_bot_token', ?)",
                (legacy["value"],),
            )

        defaults = {
            "jwt_secret": secrets.token_hex(32),
            "service_bot_token": "",
            "notify_bot_token": "",
            "notify_chat_id": "",
            "low_stock_threshold": "5",
            "require_username": "1",
            "bot_config_version": "1",
            "bot_status": "stopped",
            "bot_status_detail": "",
            "bot_heartbeat_at": "",
            "bot_restart_requested": "0",
            "site_url": "https://od.obagg.com/",
            "welcome_text": DEFAULT_WELCOME,
            "tutorial_text": DEFAULT_TUTORIAL,
            "help_text": DEFAULT_HELP,
            "welcome_text_en": DEFAULT_WELCOME_EN,
            "tutorial_text_en": DEFAULT_TUTORIAL_EN,
            "help_text_en": DEFAULT_HELP_EN,
            "cf_account_id": "",
            "cf_kv_namespace_id": "",
            "cf_api_token": "",
            "auto_replenish_enabled": "0",
            "auto_replenish_threshold": "10",
            "auto_replenish_count": "100",
            "auto_replenish_clear_old": "1",
        }
        for k, v in defaults.items():
            conn.execute("INSERT OR IGNORE INTO config (key, value) VALUES (?, ?)", (k, v))


def get_config_map(conn: sqlite3.Connection) -> dict[str, str]:
    rows = conn.execute("SELECT key, value FROM config").fetchall()
    return {r["key"]: r["value"] for r in rows}


def bump_bot_config_version(conn: sqlite3.Connection, request_restart: bool = False) -> None:
    row = conn.execute("SELECT value FROM config WHERE key='bot_config_version'").fetchone()
    ver = int(row["value"]) + 1 if row and row["value"].isdigit() else 1
    conn.execute("INSERT OR REPLACE INTO config (key, value) VALUES ('bot_config_version', ?)", (str(ver),))
    if request_restart:
        conn.execute("INSERT OR REPLACE INTO config (key, value) VALUES ('bot_restart_requested', '1')")


def add_bot_log(conn: sqlite3.Connection, level: str, message: str) -> None:
    conn.execute("INSERT INTO bot_logs (level, message) VALUES (?, ?)", (level.upper(), message[:1000]))
    # Keep only the latest 300 logs
    conn.execute(
        "DELETE FROM bot_logs WHERE id NOT IN (SELECT id FROM bot_logs ORDER BY id DESC LIMIT 300)"
    )

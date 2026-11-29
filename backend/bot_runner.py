import asyncio
import logging
import time
from datetime import datetime
from html import escape

from telegram import Bot, BotCommand, InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.error import BadRequest
from telegram.ext import Application, ApplicationBuilder, CallbackQueryHandler, CommandHandler, ContextTypes

from backend.cf_service import clear_cf_kv, generate_and_push_kv
from backend.db import add_bot_log, db_session, get_config_map, get_connection, init_db

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("bot_runner")

_notify_bots: dict[str, Bot] = {}
_claim_cooldown: dict[str, float] = {}
CLAIM_COOLDOWN_SECONDS = 1.0
_replenish_lock = asyncio.Lock()
_last_replenish_at = 0.0
REPLENISH_COOLDOWN_SECONDS = 60.0

I18N = {
    "en": {
        "btn_get": "🎟️ Get Activation Code",
        "btn_get_now": "🎟️ Claim Now",
        "btn_my": "📦 My Codes",
        "btn_tutorial": "📖 Tutorial",
        "btn_help": "❓ Help",
        "btn_site": "🌐 Registration Site",
        "btn_register_now": "🌐 Register Now",
        "btn_back": "🔙 Main Menu",
        "btn_switch_lang": "🌐 切换到中文",
        "switch_target": "zh",
        "cooldown": "⏳ Too fast! Please wait 1 second before trying again.",
        "blacklisted": "🚫 You have been restricted from claiming codes.",
        "reason_prefix": "\nReason: ",
        "need_username": (
            "⚠️ <b>Username Required</b>\n\n"
            "To prevent abuse, you must set a Telegram username (<code>@username</code>) before claiming a code.\n\n"
            "<blockquote>How to set: Telegram Settings → Edit Profile → Username, then tap Claim again.</blockquote>"
        ),
        "no_my_codes": "📭 You haven't claimed any activation codes yet.",
        "my_codes_title": "📦 <b>Your Claimed Codes (tap to copy):</b>\n",
        "claimed_at": "🕒 Claimed at: ",
        "already_claimed": (
            "📦 <b>You've already claimed a code</b>\n\n"
            "🎟️ Your code (tap to copy):\n"
            "{codes}\n\n"
            "<blockquote>⚠️ Limited to 1 code per user. Please keep it safe and do not share it.</blockquote>"
        ),
        "no_stock": "😔 Sorry, all activation codes have been claimed. Please try again later or contact the admin.",
        "claim_error": "⚠️ Claim failed, please try again later.",
        "site_line_label": "\n🔗 Registration site:\n",
        "claim_success": (
            "🎉 <b>Activation Code Claimed!</b>\n\n"
            "🎟️ Tap the code below to copy:\n"
            "<code>{code}</code>"
            "{site_line}\n\n"
            "<blockquote>⚠️ Important:\n"
            "• Limited to 1 code per user — keep it safe\n"
            "• Do not forward or share your code with others</blockquote>"
        ),
    },
    "zh": {
        "btn_get": "🎟️ 领取激活码",
        "btn_get_now": "🎟️ 立即领取",
        "btn_my": "📦 我的激活码",
        "btn_tutorial": "📖 使用教程",
        "btn_help": "❓ 帮助",
        "btn_site": "🌐 前往注册",
        "btn_register_now": "🌐 立即前往注册",
        "btn_back": "🔙 返回主菜单",
        "btn_switch_lang": "🌐 Switch to English",
        "switch_target": "en",
        "cooldown": "⏳ 操作太快了，请 1 秒后再试。",
        "blacklisted": "🚫 您已被管理员限制领取权限。",
        "reason_prefix": "\n原因：",
        "need_username": (
            "⚠️ <b>领取要求</b>\n\n"
            "为防止滥用，本服务要求账号必须设置 Telegram 用户名（<code>@username</code>）后才能领取。\n\n"
            "<blockquote>设置方法：打开 Telegram 设置 → 编辑个人资料 → 设置「用户名」，完成后再点击领取即可。</blockquote>"
        ),
        "no_my_codes": "📭 您还没有领取过激活码。",
        "my_codes_title": "📦 <b>您已领取的激活码（轻点即可复制）：</b>\n",
        "claimed_at": "🕒 领取时间：",
        "already_claimed": (
            "📦 <b>您已经领取过激活码了</b>\n\n"
            "🎟️ 您的激活码（轻点即可复制）：\n"
            "{codes}\n\n"
            "<blockquote>⚠️ 每位用户仅限领取 1 个激活码，请妥善保存，切勿泄露给他人。</blockquote>"
        ),
        "no_stock": "😔 抱歉，当前激活码已全部领完，请稍后再试或联系管理员。",
        "claim_error": "⚠️ 领取失败，请稍后重试。",
        "site_line_label": "\n🔗 注册地址：\n",
        "claim_success": (
            "🎉 <b>激活码领取成功！</b>\n\n"
            "🎟️ 轻点下方激活码即可复制：\n"
            "<code>{code}</code>"
            "{site_line}\n\n"
            "<blockquote>⚠️ 重要提醒：\n"
            "• 每人仅限领取 1 次，请妥善保存\n"
            "• 切勿将激活码转发或泄露给他人</blockquote>"
        ),
    },
}


def _get_notify_bot(token: str) -> Bot:
    if token not in _notify_bots:
        _notify_bots[token] = Bot(token=token)
    return _notify_bots[token]


def _get_user_lang(conn, uid: str) -> str:
    row = conn.execute("SELECT lang FROM user_lang WHERE tg_user_id=?", (uid,)).fetchone()
    if row and row["lang"] in ("en", "zh"):
        return row["lang"]
    return "en"


def _set_user_lang(conn, uid: str, lang: str) -> None:
    if lang not in ("en", "zh"):
        lang = "en"
    conn.execute("INSERT OR REPLACE INTO user_lang (tg_user_id, lang) VALUES (?, ?)", (uid, lang))


def _render_template(template: str, **kwargs: str) -> str:
    text = template
    for k, v in kwargs.items():
        text = text.replace("{" + k + "}", v)
    return text


def _record_log(level: str, msg: str) -> None:
    try:
        with db_session() as conn:
            add_bot_log(conn, level, msg)
    except Exception as exc:
        logger.error("Failed to write bot_log: %s", exc)


def _set_bot_status(status: str, detail: str = "") -> None:
    try:
        with db_session() as conn:
            conn.execute("INSERT OR REPLACE INTO config (key, value) VALUES ('bot_status', ?)", (status,))
            conn.execute("INSERT OR REPLACE INTO config (key, value) VALUES ('bot_status_detail', ?)", (detail,))
            conn.execute(
                "INSERT OR REPLACE INTO config (key, value) VALUES ('bot_heartbeat_at', ?)",
                (datetime.now().isoformat(timespec="seconds"),),
            )
    except Exception as exc:
        logger.error("Failed to update bot status: %s", exc)


def _main_menu_keyboard(site_url: str, lang: str) -> InlineKeyboardMarkup:
    t = I18N[lang]
    rows = [
        [
            InlineKeyboardButton(t["btn_get"], callback_data="get_code"),
            InlineKeyboardButton(t["btn_my"], callback_data="my_codes"),
        ],
        [
            InlineKeyboardButton(t["btn_tutorial"], callback_data="tutorial"),
            InlineKeyboardButton(t["btn_help"], callback_data="help"),
        ],
    ]
    if site_url.startswith(("http://", "https://")):
        rows.append([InlineKeyboardButton(t["btn_site"], url=site_url)])
    rows.append([InlineKeyboardButton(t["btn_switch_lang"], callback_data=f"lang:{t['switch_target']}")])
    return InlineKeyboardMarkup(rows)


async def send_notify(
    notify_token: str,
    notify_chat_id: str,
    user,
    uid: str,
    code: str,
    remaining: int,
    low_stock_threshold: int,
) -> None:
    if not notify_token or not notify_chat_id:
        return
    try:
        bot = _get_notify_bot(notify_token)
        low_alert = ""
        if low_stock_threshold > 0 and remaining <= low_stock_threshold:
            low_alert = f"\n\n⚠️ <b>库存预警</b>：剩余激活码仅 <b>{remaining}</b> 个，请及时补货！"

        text = (
            "🔔 <b>激活码领取通知</b>\n\n"
            f"👤 用户: {escape(user.full_name or '')}\n"
            f"🆔 用户ID: <code>{escape(uid)}</code>\n"
            f"📎 用户名: {('@' + escape(user.username)) if user.username else '—'}\n"
            f"🎟️ 激活码: <code>{escape(code)}</code>\n"
            f"📦 剩余库存: <b>{remaining}</b>"
            f"{low_alert}"
        )
        await bot.send_message(chat_id=notify_chat_id, text=text, parse_mode="HTML")
    except Exception as exc:
        logger.error("Notify failed: %s", exc)
        _record_log("ERROR", f"通知发送失败: {exc}")


async def _send_or_edit(
    update: Update,
    text: str,
    reply_markup=None,
    parse_mode: str | None = None,
    force_new: bool = False,
):
    if update.callback_query and not force_new and update.callback_query.message:
        try:
            await update.callback_query.message.edit_text(
                text,
                reply_markup=reply_markup,
                parse_mode=parse_mode,
                disable_web_page_preview=True,
            )
            return
        except BadRequest as exc:
            if "message is not modified" in str(exc).lower():
                return
    target = update.message or (update.callback_query.message if update.callback_query else None)
    if target:
        await target.reply_text(
            text,
            reply_markup=reply_markup,
            parse_mode=parse_mode,
            disable_web_page_preview=True,
        )


async def start_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    uid = str(user.id)
    with db_session() as conn:
        cfg = get_config_map(conn)
        lang = _get_user_lang(conn, uid)
        stock = conn.execute("SELECT COUNT(*) FROM codes").fetchone()[0]
    name = escape(user.first_name or ("Friend" if lang == "en" else "朋友"))
    site_url = cfg.get("site_url", "")
    tpl_key = "welcome_text_en" if lang == "en" else "welcome_text"
    text = _render_template(cfg.get(tpl_key, ""), name=name, site_url=escape(site_url), stock=str(stock))
    await _send_or_edit(update, text, reply_markup=_main_menu_keyboard(site_url, lang), parse_mode="HTML")


async def help_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = str(update.effective_user.id)
    with db_session() as conn:
        cfg = get_config_map(conn)
        lang = _get_user_lang(conn, uid)
        stock = conn.execute("SELECT COUNT(*) FROM codes").fetchone()[0]
    t = I18N[lang]
    site_url = cfg.get("site_url", "")
    tpl_key = "help_text_en" if lang == "en" else "help_text"
    text = _render_template(cfg.get(tpl_key, ""), site_url=escape(site_url), stock=str(stock))
    keyboard = InlineKeyboardMarkup(
        [
            [InlineKeyboardButton(t["btn_get"], callback_data="get_code")],
            [InlineKeyboardButton(t["btn_back"], callback_data="back")],
        ]
    )
    await _send_or_edit(update, text, reply_markup=keyboard, parse_mode="HTML")


async def tutorial_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = str(update.effective_user.id)
    with db_session() as conn:
        cfg = get_config_map(conn)
        lang = _get_user_lang(conn, uid)
        stock = conn.execute("SELECT COUNT(*) FROM codes").fetchone()[0]
    t = I18N[lang]
    site_url = cfg.get("site_url", "")
    tpl_key = "tutorial_text_en" if lang == "en" else "tutorial_text"
    text = _render_template(cfg.get(tpl_key, ""), site_url=escape(site_url), stock=str(stock))
    rows = [[InlineKeyboardButton(t["btn_get"], callback_data="get_code")]]
    if site_url.startswith(("http://", "https://")):
        rows.append([InlineKeyboardButton(t["btn_site"], url=site_url)])
    rows.append([InlineKeyboardButton(t["btn_back"], callback_data="back")])
    await _send_or_edit(update, text, reply_markup=InlineKeyboardMarkup(rows), parse_mode="HTML")


async def my_codes_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    uid = str(update.effective_user.id)
    with db_session() as conn:
        lang = _get_user_lang(conn, uid)
        rows = conn.execute(
            "SELECT code, claimed_at FROM claims WHERE tg_user_id = ? ORDER BY id DESC",
            (uid,),
        ).fetchall()

    t = I18N[lang]
    if not rows:
        keyboard = InlineKeyboardMarkup(
            [
                [InlineKeyboardButton(t["btn_get_now"], callback_data="get_code")],
                [InlineKeyboardButton(t["btn_back"], callback_data="back")],
            ]
        )
        await _send_or_edit(update, t["no_my_codes"], reply_markup=keyboard)
        return

    lines = [t["my_codes_title"]]
    for idx, r in enumerate(rows, 1):
        lines.append(f"{idx}. <code>{escape(r['code'])}</code>\n   {t['claimed_at']}{escape(r['claimed_at'])}")
    keyboard = InlineKeyboardMarkup([[InlineKeyboardButton(t["btn_back"], callback_data="back")]])
    await _send_or_edit(update, "\n".join(lines), reply_markup=keyboard, parse_mode="HTML")


async def _process_claim(update: Update):
    user = update.effective_user
    uid = str(user.id)

    with db_session() as conn:
        lang = _get_user_lang(conn, uid)
    t = I18N[lang]

    # 1-second anti-spam cooldown
    now = time.monotonic()
    last = _claim_cooldown.get(uid, 0.0)
    if now - last < CLAIM_COOLDOWN_SECONDS:
        if update.callback_query:
            await update.callback_query.answer(t["cooldown"], show_alert=False)
        else:
            await _send_or_edit(update, t["cooldown"])
        return
    _claim_cooldown[uid] = now
    if update.callback_query:
        await update.callback_query.answer()

    conn = get_connection()
    conn.isolation_level = None
    try:
        conn.execute("BEGIN IMMEDIATE")
        cfg = get_config_map(conn)

        bl = conn.execute("SELECT reason FROM blacklist WHERE tg_user_id=?", (uid,)).fetchone()
        if bl:
            conn.execute("COMMIT")
            reason = f"{t['reason_prefix']}{escape(bl['reason'])}" if bl["reason"] else ""
            await _send_or_edit(update, f"{t['blacklisted']}{reason}", parse_mode="HTML")
            return

        if cfg.get("require_username", "1") == "1" and not user.username:
            conn.execute("COMMIT")
            await _send_or_edit(
                update,
                t["need_username"],
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton(t["btn_back"], callback_data="back")]]),
                parse_mode="HTML",
            )
            return

        existing_rows = conn.execute(
            "SELECT code FROM claims WHERE tg_user_id=? ORDER BY id DESC",
            (uid,),
        ).fetchall()

        if existing_rows:
            conn.execute("COMMIT")
            codes_str = "\n".join(f"<code>{escape(r['code'])}</code>" for r in existing_rows)
            site_url = cfg.get("site_url", "")
            rows = []
            if site_url.startswith(("http://", "https://")):
                rows.append([InlineKeyboardButton(t["btn_register_now"], url=site_url)])
            rows.append([InlineKeyboardButton(t["btn_back"], callback_data="back")])
            await _send_or_edit(
                update,
                t["already_claimed"].format(codes=codes_str),
                reply_markup=InlineKeyboardMarkup(rows),
                parse_mode="HTML",
            )
            return

        code_row = conn.execute("SELECT id, code FROM codes ORDER BY id ASC LIMIT 1").fetchone()
        if not code_row:
            conn.execute("COMMIT")
            await _send_or_edit(
                update,
                t["no_stock"],
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton(t["btn_back"], callback_data="back")]]),
                parse_mode="HTML",
            )
            return

        code = code_row["code"]
        conn.execute(
            """
            INSERT INTO claims (group_id, tg_user_id, tg_username, tg_fullname, code, claimed_at)
            VALUES (1, ?, ?, ?, ?, datetime('now','localtime'))
            """,
            (uid, user.username or "", user.full_name or "", code),
        )
        conn.execute("DELETE FROM codes WHERE id=?", (code_row["id"],))
        remaining = conn.execute("SELECT COUNT(*) FROM codes").fetchone()[0]
        conn.execute("COMMIT")
    except Exception as exc:
        try:
            conn.execute("ROLLBACK")
        except Exception:
            pass
        logger.error("Claim error: %s", exc)
        _record_log("ERROR", f"用户 {uid} 领码异常: {exc}")
        await _send_or_edit(update, t["claim_error"])
        return
    finally:
        conn.close()

    _record_log("INFO", f"用户 {user.full_name} ({uid}) 领取激活码: {code}")
    site_url = cfg.get("site_url", "")
    kb_rows = []
    if site_url.startswith(("http://", "https://")):
        kb_rows.append([InlineKeyboardButton(t["btn_register_now"], url=site_url)])
    kb_rows.append([InlineKeyboardButton(t["btn_tutorial"], callback_data="tutorial")])
    kb_rows.append([InlineKeyboardButton(t["btn_back"], callback_data="back")])

    site_line = f"{t['site_line_label']}{escape(site_url)}" if site_url else ""
    await _send_or_edit(
        update,
        t["claim_success"].format(code=escape(code), site_line=site_line),
        reply_markup=InlineKeyboardMarkup(kb_rows),
        parse_mode="HTML",
        force_new=True,
    )

    notify_token = cfg.get("notify_bot_token", "").strip()
    notify_chat_id = cfg.get("notify_chat_id", "").strip()
    threshold = int(cfg.get("low_stock_threshold", "5") or 5)
    await send_notify(notify_token, notify_chat_id, user, uid, code, remaining, threshold)


async def get_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await _process_claim(update)


async def button_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    data = query.data or ""
    if data == "get_code":
        await get_cmd(update, ctx)
        return
    await query.answer()
    if data.startswith("lang:"):
        target_lang = data.split(":", 1)[1]
        uid = str(update.effective_user.id)
        with db_session() as conn:
            _set_user_lang(conn, uid, target_lang)
        await start_cmd(update, ctx)
    elif data == "my_codes":
        await my_codes_cmd(update, ctx)
    elif data == "help":
        await help_cmd(update, ctx)
    elif data == "tutorial":
        await tutorial_cmd(update, ctx)
    elif data == "back":
        await start_cmd(update, ctx)


async def _start_application(token: str) -> Application:
    app = ApplicationBuilder().token(token).build()
    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("get", get_cmd))
    app.add_handler(CommandHandler("my", my_codes_cmd))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CallbackQueryHandler(button_callback))
    await app.initialize()
    me = await app.bot.get_me()
    await app.bot.set_my_commands(
        [
            BotCommand("start", "Main menu / 主菜单"),
            BotCommand("get", "Claim activation code / 领取激活码"),
            BotCommand("my", "My claimed codes / 我的激活码"),
            BotCommand("help", "Help / 帮助"),
        ]
    )
    await app.updater.start_polling(drop_pending_updates=True)
    await app.start()
    _set_bot_status("running", f"@{me.username}")
    _record_log("INFO", f"Bot 已启动: @{me.username}")
    logger.info("Bot started as @%s", me.username)
    return app


async def _stop_application(app: Application | None) -> None:
    if not app:
        return
    try:
        if app.updater and app.updater.running:
            await app.updater.stop()
        if app.running:
            await app.stop()
        await app.shutdown()
    except Exception as exc:
        logger.warning("Error stopping bot: %s", exc)


async def _maybe_auto_replenish(cfg: dict[str, str]) -> None:
    global _last_replenish_at
    if cfg.get("auto_replenish_enabled", "0") != "1":
        return

    account_id = cfg.get("cf_account_id", "").strip()
    namespace_id = cfg.get("cf_kv_namespace_id", "").strip()
    api_token = cfg.get("cf_api_token", "").strip()
    if not account_id or not namespace_id or not api_token:
        return

    now = time.monotonic()
    if now - _last_replenish_at < REPLENISH_COOLDOWN_SECONDS:
        return

    if _replenish_lock.locked():
        return

    async with _replenish_lock:
        if time.monotonic() - _last_replenish_at < REPLENISH_COOLDOWN_SECONDS:
            return
        threshold = int(cfg.get("auto_replenish_threshold", "10") or 10)
        count = max(1, min(2000, int(cfg.get("auto_replenish_count", "100") or 100)))
        clear_old = cfg.get("auto_replenish_clear_old", "1") == "1"

        with db_session() as conn:
            available = conn.execute("SELECT COUNT(*) FROM codes").fetchone()[0]

        if available > threshold:
            return

        _last_replenish_at = time.monotonic()
        try:
            deleted_cf = 0
            deleted_local = 0
            if clear_old:
                deleted_cf, deleted_local = await clear_cf_kv(
                    account_id, namespace_id, api_token, clear_local=True
                )
            codes, added_local = await generate_and_push_kv(
                account_id, namespace_id, api_token, count=count, sync_to_local=True
            )
            msg = (
                f"自动补货完成：触发阈值 ≤ {threshold}（原库存 {available}），"
                f"清空 CF KV {deleted_cf} 条 / 本地 {deleted_local} 条，"
                f"新生成 {len(codes)} 个激活码并入库 {added_local} 个"
            )
            logger.info(msg)
            _record_log("INFO", msg)

            notify_token = cfg.get("notify_bot_token", "").strip()
            notify_chat_id = cfg.get("notify_chat_id", "").strip()
            if notify_token and notify_chat_id:
                try:
                    await _get_notify_bot(notify_token).send_message(
                        chat_id=notify_chat_id,
                        text=(
                            "🤖 <b>智能自动补货完成</b>\n\n"
                            f"📉 触发条件：库存降至 <b>{available}</b>（≤ {threshold}）\n"
                            f"🧹 已清理旧码：CF KV <b>{deleted_cf}</b> / 本地 <b>{deleted_local}</b>\n"
                            f"⚡ 已新生成并入库：<b>{added_local}</b> 个激活码"
                        ),
                        parse_mode="HTML",
                    )
                except Exception as notify_exc:
                    logger.error("Auto-replenish notify failed: %s", notify_exc)
        except Exception as exc:
            err_msg = f"自动补货失败: {exc}"
            logger.error(err_msg)
            _record_log("ERROR", err_msg)


async def supervise_loop() -> None:
    init_db()
    current_app: Application | None = None
    active_token = ""

    while True:
        try:
            with db_session() as conn:
                cfg = get_config_map(conn)
                token = cfg.get("service_bot_token", "").strip()
                restart_req = cfg.get("bot_restart_requested", "0") == "1"
                if restart_req:
                    conn.execute("INSERT OR REPLACE INTO config (key, value) VALUES ('bot_restart_requested', '0')")

            if not token:
                if current_app:
                    await _stop_application(current_app)
                    current_app = None
                    active_token = ""
                    _record_log("INFO", "Token 已清空，Bot 已停止")
                _set_bot_status("stopped", "未配置 Service Bot Token")
            elif token != active_token or restart_req or current_app is None:
                if current_app:
                    await _stop_application(current_app)
                    current_app = None
                try:
                    current_app = await _start_application(token)
                    active_token = token
                except Exception as exc:
                    current_app = None
                    active_token = token
                    _set_bot_status("error", str(exc))
                    _record_log("ERROR", f"Bot 启动失败: {exc}")
                    logger.error("Failed to start bot: %s", exc)
            else:
                with db_session() as conn:
                    conn.execute(
                        "INSERT OR REPLACE INTO config (key, value) VALUES ('bot_heartbeat_at', ?)",
                        (datetime.now().isoformat(timespec="seconds"),),
                    )
            await _maybe_auto_replenish(cfg)
        except Exception as exc:
            logger.error("Supervisor loop error: %s", exc)

        await asyncio.sleep(5)


def main() -> None:
    try:
        asyncio.run(supervise_loop())
    except KeyboardInterrupt:
        logger.info("Bot runner exiting...")


if __name__ == "__main__":
    main()

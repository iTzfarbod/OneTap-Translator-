import logging
import asyncio
import threading
from datetime import datetime
from flask import Flask
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ChatMember
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ConversationHandler,
    ChatMemberHandler,
    filters,
    ContextTypes,
)

# ─── تنظیمات ────────────────────────────────────────────────────────────────
import os
BOT_TOKEN = os.environ.get("BOT_TOKEN", "YOUR_BOT_TOKEN")
SUPER_ADMIN_ID = int(os.environ.get("SUPER_ADMIN_ID", "123456789"))
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin")
# ─────────────────────────────────────────────────────────────────────────────

CHOOSING_CHANNEL = 1
WAITING_FOR_TEXT = 2
WAITING_FOR_PASSWORD = 3
WAITING_KICK_CONFIRM = 4
CHOOSING_TRANSLATE = 5
WAITING_CUSTOM_TRANSLATE = 6

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# نگه‌داری session ادمین‌های لاگین‌شده
admin_sessions = set()


# ─── دیتابیس Supabase ────────────────────────────────────────────────────────
import requests

SUPABASE_URL = os.environ.get("SUPABASE_URL", "")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "")

def supa_headers():
    return {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json",
        "Prefer": "resolution=merge-duplicates",
    }

def init_db():
    # جداول رو از Supabase dashboard می‌سازیم، اینجا فقط اتصال رو چک می‌کنیم
    try:
        r = requests.get(f"{SUPABASE_URL}/rest/v1/channels?limit=1", headers=supa_headers(), timeout=5)
        logger.info(f"Supabase connection: {r.status_code}")
    except Exception as e:
        logger.error(f"Supabase connection error: {e}")


def save_channel(channel_id, title, username, owner_id, owner_name):
    data = {
        "channel_id": channel_id,
        "channel_title": title,
        "channel_username": username,
        "owner_id": owner_id,
        "owner_name": owner_name,
        "added_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }
    requests.post(f"{SUPABASE_URL}/rest/v1/channels", headers=supa_headers(), json=data, timeout=5)


def remove_channel(channel_id):
    requests.delete(f"{SUPABASE_URL}/rest/v1/channels?channel_id=eq.{channel_id}", headers=supa_headers(), timeout=5)


def increment_post_count(channel_id):
    # اول مقدار فعلی رو می‌گیریم
    r = requests.get(f"{SUPABASE_URL}/rest/v1/channels?channel_id=eq.{channel_id}&select=post_count", headers=supa_headers(), timeout=5)
    rows = r.json()
    count = rows[0]["post_count"] if rows else 0
    requests.patch(f"{SUPABASE_URL}/rest/v1/channels?channel_id=eq.{channel_id}", headers=supa_headers(), json={"post_count": count + 1}, timeout=5)


def get_user_channels(owner_id):
    r = requests.get(f"{SUPABASE_URL}/rest/v1/channels?owner_id=eq.{owner_id}&select=channel_id,channel_title,channel_username,post_count", headers=supa_headers(), timeout=5)
    rows = r.json()
    return [(row["channel_id"], row["channel_title"], row["channel_username"], row["post_count"]) for row in rows]


def get_all_channels():
    r = requests.get(f"{SUPABASE_URL}/rest/v1/channels?select=channel_id,channel_title,channel_username,owner_id,owner_name,post_count,added_at", headers=supa_headers(), timeout=5)
    rows = r.json()
    return [(row["channel_id"], row["channel_title"], row["channel_username"], row["owner_id"], row["owner_name"], row["post_count"], row["added_at"]) for row in rows]


def is_blocked(user_id):
    r = requests.get(f"{SUPABASE_URL}/rest/v1/blocked_users?user_id=eq.{user_id}", headers=supa_headers(), timeout=5)
    return len(r.json()) > 0


def block_user(user_id):
    requests.post(f"{SUPABASE_URL}/rest/v1/blocked_users", headers=supa_headers(), json={"user_id": user_id}, timeout=5)


def unblock_user(user_id):
    requests.delete(f"{SUPABASE_URL}/rest/v1/blocked_users?user_id=eq.{user_id}", headers=supa_headers(), timeout=5)


def save_translation(msg_id: str, translation: str):
    requests.post(f"{SUPABASE_URL}/rest/v1/translations", headers=supa_headers(), json={"msg_id": msg_id, "translation": translation}, timeout=5)


def get_translation(msg_id: str):
    r = requests.get(f"{SUPABASE_URL}/rest/v1/translations?msg_id=eq.{msg_id}&select=translation", headers=supa_headers(), timeout=5)
    rows = r.json()
    return rows[0]["translation"] if rows else None


# ─── شناسایی چنل ─────────────────────────────────────────────────────────────
async def track_channel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    result = update.my_chat_member
    if not result:
        return

    chat = result.chat
    new_status = result.new_chat_member.status
    user = result.from_user  # کسی که ربات رو ادمین کرده

    if chat.type not in ("channel", "supergroup"):
        return

    channel_id = str(chat.id)
    title = chat.title or "بدون نام"
    username = chat.username
    owner_name = user.full_name or user.username or str(user.id)

    if new_status == "administrator":
        save_channel(channel_id, title, username, user.id, owner_name)
        display = f"@{username}" if username else title
        try:
            await context.bot.send_message(
                chat_id=user.id,
                text=(
                    f"✅ چنل شناسایی شد!\n\n"
                    f"📢 نام: {title}\n"
                    f"🔗 {display}\n\n"
                    f"حالا می‌تونی از /start پیام بفرستی."
                ),
            )
        except Exception as e:
            logger.error(e)

    elif new_status in ("left", "kicked"):
        remove_channel(channel_id)
        try:
            await context.bot.send_message(
                chat_id=user.id,
                text=f"❌ ربات از چنل «{title}» حذف شد.",
            )
        except Exception as e:
            logger.error(e)


# ─── استارت ──────────────────────────────────────────────────────────────────
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id

    if is_blocked(user_id):
        await update.message.reply_text("❌ دسترسی شما مسدود شده.")
        return

    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("📤 ارسال پیام به چنل", callback_data="send_post")]
    ])
    await update.message.reply_text("سلام! از دکمه زیر پیام بفرست 👇", reply_markup=keyboard)


# ─── ارسال پیام ──────────────────────────────────────────────────────────────
async def send_post_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id

    if is_blocked(user_id):
        await query.edit_message_text("❌ دسترسی شما مسدود شده.")
        return ConversationHandler.END

    channels = get_user_channels(user_id)
    if not channels:
        await query.edit_message_text(
            "⚠️ هیچ چنلی ثبت نشده.\nابتدا ربات را ادمین یک کانال کنید."
        )
        return ConversationHandler.END

    buttons = []
    for ch_id, ch_title, ch_username, post_count in channels:
        label = f"📢 {ch_title}"
        if ch_username:
            label += f" (@{ch_username})"
        buttons.append([InlineKeyboardButton(label, callback_data=f"pick|{ch_id}")])
    buttons.append([InlineKeyboardButton("❌ انصراف", callback_data="cancel")])

    await query.edit_message_text("کدوم چنل؟", reply_markup=InlineKeyboardMarkup(buttons))
    return CHOOSING_CHANNEL


async def channel_chosen(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    channel_id = query.data.split("|", 1)[1]
    context.user_data["target_channel"] = channel_id
    await query.edit_message_text("✏️ متن انگلیسی پیامت رو بفرست:")
    return WAITING_FOR_TEXT


async def receive_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if is_blocked(user_id):
        return ConversationHandler.END

    text = update.message.text.strip()
    channel_id = context.user_data.get("target_channel")

    if not channel_id:
        await update.message.reply_text("❌ خطا. دوباره /start بزن.")
        return ConversationHandler.END

    context.user_data["pending_text"] = text

    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("🤖 ترجمه گوگل", callback_data="trchoice|google")],
        [InlineKeyboardButton("✍️ ترجمه دستی خودم", callback_data="trchoice|manual")],
    ])
    await update.message.reply_text("ترجمه فارسی رو از کجا بیارم؟", reply_markup=keyboard)
    return CHOOSING_TRANSLATE


async def translation_choice(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    choice = query.data.split("|", 1)[1]

    if choice == "google":
        await post_to_channel(query, context, custom_translation=None)
        return ConversationHandler.END
    elif choice == "manual":
        await query.edit_message_text("✍️ ترجمه فارسی رو بفرست:")
        return WAITING_CUSTOM_TRANSLATE


async def receive_custom_translation(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if is_blocked(user_id):
        return ConversationHandler.END
    custom_translation = update.message.text.strip()
    await post_to_channel(update, context, custom_translation=custom_translation)
    return ConversationHandler.END


async def post_to_channel(update_or_query, context: ContextTypes.DEFAULT_TYPE, custom_translation):
    if hasattr(update_or_query, 'from_user'):
        user_id = update_or_query.from_user.id
    else:
        user_id = update_or_query.effective_user.id

    text = context.user_data.get("pending_text")
    channel_id = context.user_data.get("target_channel")

    # ترجمه دستی: قبل از ارسال ذخیره می‌کنیم تا نیازی به edit نباشه
    if custom_translation:
        import time
        temp_id = f"{channel_id}_{int(time.time())}"
        save_translation(temp_id, custom_translation)
        tr_data = f"tr_manual|{temp_id}"
    else:
        tr_data = f"tr|{text}"

    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("🌐 Translate", callback_data=tr_data)]
    ])

    try:
        sent = await context.bot.send_message(
            chat_id=channel_id,
            text=text,
            reply_markup=keyboard,
        )
        increment_post_count(channel_id)

        channels = get_user_channels(user_id)
        ch_username = next((u for cid, _, u, _ in channels if cid == channel_id), None)
        link = f"https://t.me/{ch_username}/{sent.message_id}" if ch_username else f"پیام {sent.message_id} ارسال شد"

        kb = InlineKeyboardMarkup([[InlineKeyboardButton("📤 ارسال پیام جدید", callback_data="send_post")]])

        if hasattr(update_or_query, 'edit_message_text'):
            await update_or_query.edit_message_text(f"✅ پست ارسال شد!\n🔗 {link}", reply_markup=kb)
        else:
            await update_or_query.message.reply_text(f"✅ پست ارسال شد!\n🔗 {link}", reply_markup=kb)
    except Exception as e:
        logger.error(e)
        msg = f"❌ خطا:\n{e}"
        if hasattr(update_or_query, 'edit_message_text'):
            await update_or_query.edit_message_text(msg)
        else:
            await update_or_query.message.reply_text(msg)



async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await query.edit_message_text("❌ لغو شد.")
    return ConversationHandler.END


# ─── دکمه ترجمه ──────────────────────────────────────────────────────────────
async def translate_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    data = query.data
    logger.info(f"translate_callback fired: data={data}")

    if data.startswith("tr_manual|"):
        msg_id = data[10:]
        logger.info(f"Looking up translation for msg_id={msg_id}")
        translated = get_translation(msg_id)
        logger.info(f"Found translation: {translated}")
        if not translated:
            await query.answer(text="⚠️ ترجمه پیدا نشد.", show_alert=True)
            return
        if len(translated.encode("utf-8")) > 190:
            await query.answer(text="⚠️ متن ترجمه طولانیه، کوتاهتر کن.", show_alert=True)
            return
        await query.answer(text=translated, show_alert=True)
        return

    # ترجمه گوگل
    original_text = data[3:]
    if len(original_text.encode("utf-8")) > 190:
        await query.answer(text="⚠️ متن خیلی طولانیه.", show_alert=True)
        return
    try:
        from deep_translator import GoogleTranslator
        translated = GoogleTranslator(source="en", target="fa").translate(original_text)
        if len(translated.encode("utf-8")) > 190:
            await query.answer(text="⚠️ ترجمه طولانی شد، متن کوتاهتری بفرست.", show_alert=True)
            return
    except Exception as e:
        logger.error(e)
        await query.answer(text="⚠️ خطا در ترجمه.", show_alert=True)
        return

    await query.answer(text=translated, show_alert=True)

async def admin_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if user_id != SUPER_ADMIN_ID:
        return

    if user_id in admin_sessions:
        await show_admin_panel(update, context)
        return

    await update.message.reply_text("🔐 رمز عبور رو وارد کن:")
    return WAITING_FOR_PASSWORD


async def check_password(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if user_id != SUPER_ADMIN_ID:
        return ConversationHandler.END

    if update.message.text.strip() == ADMIN_PASSWORD:
        admin_sessions.add(user_id)
        await update.message.reply_text("✅ وارد شدی!")
        await show_admin_panel(update, context)
    else:
        await update.message.reply_text("❌ رمز اشتباهه.")

    return ConversationHandler.END


async def show_admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    channels = get_all_channels()
    total_channels = len(channels)
    total_posts = sum(c[5] for c in channels)
    owners = len(set(c[3] for c in channels))

    text = (
        f"👑 پنل ادمین\n\n"
        f"📊 آمار کلی:\n"
        f"• چنل‌ها: {total_channels}\n"
        f"• کاربران: {owners}\n"
        f"• کل پست‌ها: {total_posts}\n\n"
        f"{'─'*25}"
    )

    buttons = [
        [InlineKeyboardButton("📋 لیست چنل‌ها", callback_data="ap_channels")],
        [InlineKeyboardButton("👥 لیست کاربران", callback_data="ap_users")],
        [InlineKeyboardButton("🚫 بلاک/آنبلاک کاربر", callback_data="ap_block")],
    ]

    if update.message:
        await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup(buttons))
    else:
        await update.callback_query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(buttons))


async def admin_panel_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id

    if user_id != SUPER_ADMIN_ID or user_id not in admin_sessions:
        await query.answer("❌ دسترسی ندارید.", show_alert=True)
        return

    data = query.data

    if data == "ap_channels":
        channels = get_all_channels()
        if not channels:
            await query.edit_message_text("هیچ چنلی ثبت نشده.", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 بازگشت", callback_data="ap_back")]]))
            return

        buttons = []
        for ch_id, ch_title, ch_username, owner_id, owner_name, post_count, added_at in channels:
            label = f"📢 {ch_title} | {post_count} پست"
            buttons.append([InlineKeyboardButton(label, callback_data=f"ap_ch|{ch_id}")])
        buttons.append([InlineKeyboardButton("🔙 بازگشت", callback_data="ap_back")])
        await query.edit_message_text("📋 لیست چنل‌ها:", reply_markup=InlineKeyboardMarkup(buttons))

    elif data.startswith("ap_ch|"):
        ch_id = data.split("|", 1)[1]
        channels = get_all_channels()
        ch = next((c for c in channels if c[0] == ch_id), None)
        if not ch:
            await query.edit_message_text("چنل پیدا نشد.")
            return

        ch_id, ch_title, ch_username, owner_id, owner_name, post_count, added_at = ch
        display = f"@{ch_username}" if ch_username else "بدون یوزرنیم"
        text = (
            f"📢 {ch_title}\n"
            f"🔗 {display}\n"
            f"🆔 {ch_id}\n"
            f"👤 مالک: {owner_name} ({owner_id})\n"
            f"📝 پست‌ها: {post_count}\n"
            f"📅 ثبت: {added_at}"
        )
        buttons = [
            [InlineKeyboardButton("🧹 پاک‌سازی ممبرها", callback_data=f"ap_kick|{ch_id}")],
            [InlineKeyboardButton("🔙 بازگشت", callback_data="ap_channels")],
        ]
        await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(buttons))

    elif data.startswith("ap_kick|"):
        ch_id = data.split("|", 1)[1]
        context.user_data["kick_channel"] = ch_id
        buttons = [
            [InlineKeyboardButton("✅ بله، شروع کن", callback_data=f"ap_kick_confirm|{ch_id}")],
            [InlineKeyboardButton("❌ انصراف", callback_data=f"ap_ch|{ch_id}")],
        ]
        await query.edit_message_text(
            "⚠️ مطمئنی؟ تمام ممبرهای این چنل کیک می‌شن.\nاین عمل قابل برگشت نیست!",
            reply_markup=InlineKeyboardMarkup(buttons)
        )

    elif data.startswith("ap_kick_confirm|"):
        ch_id = data.split("|", 1)[1]
        await query.edit_message_text("🔄 شروع کردم... ممبرها رو آروم آروم کیک می‌کنم.")
        asyncio.create_task(kick_all_members(context, ch_id, query.message.chat_id))

    elif data == "ap_users":
        channels = get_all_channels()
        owners = {}
        for ch in channels:
            oid, oname = ch[3], ch[4]
            if oid not in owners:
                owners[oid] = {"name": oname, "channels": 0, "posts": 0}
            owners[oid]["channels"] += 1
            owners[oid]["posts"] += ch[5]

        if not owners:
            await query.edit_message_text("هیچ کاربری ثبت نشده.", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 بازگشت", callback_data="ap_back")]]))
            return

        text = "👥 کاربران:\n\n"
        for uid, info in owners.items():
            blocked = " 🚫" if is_blocked(uid) else ""
            text += f"• {info['name']}{blocked}\n  آیدی: {uid} | چنل: {info['channels']} | پست: {info['posts']}\n\n"

        await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 بازگشت", callback_data="ap_back")]]))

    elif data == "ap_block":
        await query.edit_message_text(
            "آیدی عددی کاربر رو بفرست:\n(برای آنبلاک هم همین کارو بکن)",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("❌ انصراف", callback_data="ap_back")]])
        )
        context.user_data["waiting_block_id"] = True

    elif data == "ap_back":
        await show_admin_panel(update, context)


async def kick_all_members(context: ContextTypes.DEFAULT_TYPE, channel_id: str, chat_id: int):
    try:
        kicked = 0
        failed = 0
        # گرفتن ادمین‌ها برای اینکه اونا رو کیک نکنیم
        admins = await context.bot.get_chat_administrators(channel_id)
        admin_ids = {a.user.id for a in admins}

        # متاسفانه Telegram API مستقیم لیست ممبر نمیده برای چنل‌ها
        # این روش برای سوپرگروپ‌ها کار می‌کنه
        async for member in context.bot.get_chat_members(channel_id):
            if member.user.id in admin_ids or member.user.is_bot:
                continue
            try:
                await context.bot.ban_chat_member(channel_id, member.user.id)
                await asyncio.sleep(0.5)  # ضد فلاد
                await context.bot.unban_chat_member(channel_id, member.user.id)
                kicked += 1
            except Exception:
                failed += 1

        await context.bot.send_message(
            chat_id=chat_id,
            text=f"✅ پاک‌سازی تموم شد!\n✅ کیک شدن: {kicked}\n❌ خطا: {failed}"
        )
    except Exception as e:
        await context.bot.send_message(
            chat_id=chat_id,
            text=f"❌ خطا در پاک‌سازی:\n{e}\n\nتوجه: این قابلیت فقط برای سوپرگروپ کار می‌کنه، نه چنل معمولی."
        )


async def handle_block_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if user_id != SUPER_ADMIN_ID or user_id not in admin_sessions:
        return
    if not context.user_data.get("waiting_block_id"):
        return

    context.user_data["waiting_block_id"] = False
    try:
        target_id = int(update.message.text.strip())
        if is_blocked(target_id):
            unblock_user(target_id)
            await update.message.reply_text(f"✅ کاربر {target_id} آنبلاک شد.")
        else:
            block_user(target_id)
            await update.message.reply_text(f"🚫 کاربر {target_id} بلاک شد.")
    except ValueError:
        await update.message.reply_text("❌ آیدی باید عدد باشه.")


# ─── وب سرور برای زنده نگه داشتن روی Render ────────────────────────────────
flask_app = Flask(__name__)

@flask_app.route("/")
def home():
    return "Bot is running!", 200

def run_flask():
    flask_app.run(host="0.0.0.0", port=8080)


# ─── اجرا ────────────────────────────────────────────────────────────────────
def main():
    init_db()

    # وب سرور رو توی thread جداگانه اجرا کن
    t = threading.Thread(target=run_flask, daemon=True)
    t.start()
    logger.info("Flask server started on port 8080")

    app = Application.builder().token(BOT_TOKEN).build()

    admin_conv = ConversationHandler(
        entry_points=[CommandHandler("admin", admin_command)],
        states={
            WAITING_FOR_PASSWORD: [MessageHandler(filters.TEXT & ~filters.COMMAND, check_password)],
        },
        fallbacks=[],
    )

    post_conv = ConversationHandler(
        entry_points=[CallbackQueryHandler(send_post_start, pattern="^send_post$")],
        states={
            CHOOSING_CHANNEL: [
                CallbackQueryHandler(channel_chosen, pattern=r"^pick\|"),
                CallbackQueryHandler(cancel, pattern="^cancel$"),
            ],
            WAITING_FOR_TEXT: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_text)
            ],
            CHOOSING_TRANSLATE: [
                CallbackQueryHandler(translation_choice, pattern=r"^trchoice\|"),
            ],
            WAITING_CUSTOM_TRANSLATE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_custom_translation)
            ],
        },
        fallbacks=[CallbackQueryHandler(cancel, pattern="^cancel$")],
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(ChatMemberHandler(track_channel, ChatMemberHandler.MY_CHAT_MEMBER))
    app.add_handler(admin_conv)
    app.add_handler(post_conv)
    app.add_handler(CallbackQueryHandler(admin_panel_callback, pattern=r"^ap_"))
    app.add_handler(CallbackQueryHandler(translate_callback, pattern=r"^tr"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_block_input))

    logger.info("ربات شروع به کار کرد...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()

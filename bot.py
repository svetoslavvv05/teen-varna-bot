import logging
import json
import os
import re
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, ChatJoinRequestHandler, filters, ContextTypes

# ==================== НАСТРОЙКИ (от Environment Variables) ====================
TOKEN = os.getenv("TOKEN")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
GROUP_ID = int(os.getenv("GROUP_ID", "0"))
REJECTED_FILE = "rejected.json"
# ============================================================================

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

pending_requests = {}
rejected_users = set()
rejected_info = {}

APPROVED_MSG = (
    "Здравейте! Аз съм админа на групата TEEN (Varna). "
    "Целта е да се съберем хора само от Варна между възраст 18-25. "
    "Вашата заявка за присъединяване е одобрена!😊"
)

REJECTED_MSG = (
    "Здравейте! Аз съм админа на групата TEEN (Varna). "
    "Целта е да се съберем хора само от Варна между възраст 18-25. "
    "Вашата заявка за присъединяване е отхвърлена!😊"
)

def load_rejected():
    global rejected_users, rejected_info
    if os.path.exists(REJECTED_FILE):
        try:
            with open(REJECTED_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                rejected_users = set(data.get("users", []))
                rejected_info = data.get("info", {})
                rejected_info = {int(k): v for k, v in rejected_info.items()}
        except Exception as e:
            logger.error(f"Грешка при зареждане: {e}")

def save_rejected():
    try:
        data = {
            "users": list(rejected_users),
            "info": rejected_info
        }
        with open(REJECTED_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.error(f"Грешка при запис: {e}")

def contains_age_and_city(text: str) -> bool:
    text = text.lower()
    
    # Търси 18-25 като отделни числа, дори да са залепени за букви (20г, 20години, 20., 20 години и т.н.)
    age_pattern = r'\b(1[8-9]|2[0-5])\b'
    has_age = bool(re.search(age_pattern, text))
    
    # Град
    cities = ["варна", "varna"]
    has_city = any(city in text for city in cities)
    
    return has_age and has_city

async def handle_join_request(update: Update, context: ContextTypes.DEFAULT_TYPE):
    join_request = update.chat_join_request
    user = join_request.from_user
    chat = join_request.chat

    if user.id in rejected_users:
        try:
            await context.bot.decline_chat_join_request(chat.id, user.id)
            await context.bot.send_message(
                ADMIN_ID,
                f"🚫 Повторна заявка от вече отхвърлен:\n"
                f"{user.full_name} (@{user.username or 'няма'}) | ID: {user.id}"
            )
        except Exception as e:
            logger.error(f"Грешка при автоматичен отказ: {e}")
        return

    pending_requests[user.id] = chat.id

    try:
        await context.bot.send_message(
            chat_id=user.id,
            text="Здравей! На колко си години? Откъде си?"
        )
    except Exception as e:
        logger.error(f"Не успях да пиша на {user.id}: {e}")
        await context.bot.decline_chat_join_request(chat.id, user.id)
        rejected_users.add(user.id)
        rejected_info[user.id] = [user.full_name, user.username]
        save_rejected()

async def handle_private_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text:
        return

    user = update.effective_user
    text = update.message.text

    if user.id not in pending_requests:
        return

    group_id = pending_requests[user.id]

    if contains_age_and_city(text):
        try:
            await context.bot.approve_chat_join_request(group_id, user.id)
            await update.message.reply_text(APPROVED_MSG)
            await context.bot.send_message(
                ADMIN_ID,
                f"✅ ОДОБРЕН\n"
                f"{user.full_name} (@{user.username or 'няма'})\n"
                f"ID: {user.id}\n"
                f"Отговор: {text}"
            )
        except Exception as e:
            logger.error(f"Грешка при одобряване: {e}")
            await context.bot.send_message(ADMIN_ID, f"Грешка при одобряване на {user.id}: {e}")
    else:
        try:
            await context.bot.decline_chat_join_request(group_id, user.id)
            await update.message.reply_text(REJECTED_MSG)
            rejected_users.add(user.id)
            rejected_info[user.id] = [user.full_name, user.username]
            save_rejected()
            await context.bot.send_message(
                ADMIN_ID,
                f"⚠️ ОТХВЪРЛЕН\n"
                f"{user.full_name} (@{user.username or 'няма'})\n"
                f"ID: {user.id}\n"
                f"Отговор: {text}"
            )
        except Exception as e:
            logger.error(f"Грешка при отказ: {e}")

    pending_requests.pop(user.id, None)

async def rejected_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return

    if not rejected_users:
        await update.message.reply_text("Няма отхвърлени потребители.")
        return

    lines = ["📋 Списък с отхвърлени:\n"]
    for uid in rejected_users:
        info = rejected_info.get(uid, ["Неизвестно", None])
        name = info[0]
        username = info[1]
        uname = f"@{username}" if username else "няма username"
        lines.append(f"• {name} ({uname}) | ID: {uid}")

    text = "\n".join(lines)
    if len(text) > 4000:
        for i in range(0, len(text), 4000):
            await update.message.reply_text(text[i:i+4000])
    else:
        await update.message.reply_text(text)

async def clear_rejected(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return

    rejected_users.clear()
    rejected_info.clear()
    save_rejected()
    await update.message.reply_text("Списъкът с отхвърлени е изчистен.")

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Ботът работи.")

def main():
    if not TOKEN or ADMIN_ID == 0 or GROUP_ID == 0:
        print("Грешка: Липсват TOKEN, ADMIN_ID или GROUP_ID в environment variables!")
        return

    load_rejected()
    print(f"Заредени {len(rejected_users)} отхвърлени потребители.")

    application = Application.builder().token(TOKEN).build()

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("rejected", rejected_list))
    application.add_handler(CommandHandler("clearrejected", clear_rejected))
    application.add_handler(ChatJoinRequestHandler(handle_join_request))
    application.add_handler(MessageHandler(
        filters.TEXT & ~filters.COMMAND & filters.ChatType.PRIVATE,
        handle_private_message
    ))

    print("Ботът е стартиран...")
    application.run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=True)
    
if __name__ == "__main__":
    main()

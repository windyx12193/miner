import os
import re
import html
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes

# === ТВОИ ДАННЫЕ ===
TELEGRAM_TOKEN = "8466030163:AAGMsDJbGTodyNVn81lVIvV9lKeU4qnGFss"
LOGS_PATH = r"C:\Users\to4no\OneDrive\Desktop\Twitch-Channel-Points-Miner-v2-2.0.0\logs"

# --- Экранирование символов для MarkdownV2 ---
def escape_md(text: str) -> str:
    escape_chars = r"_*[]()~`>#+-=|{}.!\\"
    return "".join("\\" + c if c in escape_chars else c for c in text)

# --- Чтение балансов из логов ---
def parse_balances():
    balances = {}
    if not os.path.exists(LOGS_PATH):
        return {"Ошибка": "Папка logs не найдена"}

    for file in os.listdir(LOGS_PATH):
        if not file.endswith(".log"):
            continue
        path = os.path.join(LOGS_PATH, file)
        try:
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    match = re.search(r"Streamer\(username=([\w\-]+).*?channel_points=(\d+)\)", line)
                    if match:
                        name = match.group(1)
                        pts = int(match.group(2))
                        balances[name] = pts
        except Exception as e:
            print(f"Ошибка при чтении {file}: {e}")

    return dict(sorted(balances.items(), key=lambda x: -x[1]))


# --- Команда /bal ---
async def bal(update: Update, context: ContextTypes.DEFAULT_TYPE):
    balances = parse_balances()
    if not balances:
        await update.message.reply_text("⚠️ Нет данных в логах.")
        return

    msg = "📊 *Текущий баланс каналов:*\n\n"
    for name, pts in list(balances.items())[:50]:
        msg += f"💰 {escape_md(name)} — {pts} pts\n"

    await update.message.reply_text(msg, parse_mode="MarkdownV2")


# --- Команда /top ---
async def top(update: Update, context: ContextTypes.DEFAULT_TYPE):
    balances = parse_balances()
    if not balances:
        await update.message.reply_text("⚠️ Нет данных в логах.")
        return

    msg = "🏆 *Топ 5 стримеров по очкам:*\n\n"
    for i, (name, pts) in enumerate(list(balances.items())[:5], start=1):
        msg += f"{i}\\.\ {escape_md(name)} — {pts} pts\n"

    await update.message.reply_text(msg, parse_mode="MarkdownV2")


# --- Запуск бота ---
def run_bot():
    app = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("bal", bal))
    app.add_handler(CommandHandler("top", top))
    print("🤖 Бот запущен. В Telegram пиши /bal или /top")
    app.run_polling()

if __name__ == "__main__":
    run_bot()

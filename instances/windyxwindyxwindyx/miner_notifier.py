import os
import requests
import time
import subprocess

# === ТВОИ ДАННЫЕ ===
TELEGRAM_TOKEN = "8466030163:AAGMsDJbGTodyNVn81lVIvV9lKeU4qnGFss"
CHAT_ID = 5998204757
MINER_PATH = r"C:\Users\to4no\OneDrive\Desktop\Twitch-Channel-Points-Miner-v2-2.0.0\run.py"

def send(msg):
    try:
        requests.post(
            f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage",
            data={"chat_id": CHAT_ID, "text": msg},
            timeout=10
        )
    except Exception as e:
        print("Ошибка отправки в Telegram:", e)

def main():
    send("🟢 Скрипт Twitch Miner запущен!")

    try:
        process = subprocess.Popen(["py", MINER_PATH])
        while True:
            ret = process.poll()
            if ret is not None:
                break
            time.sleep(5)
    except Exception as e:
        send(f"❌ Ошибка запуска: {e}")
    finally:
        if process.poll() is None:
            process.terminate()
        send("🔴 Скрипт Twitch Miner завершил работу!")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        send("⚠️ Скрипт остановлен вручную.")
    except Exception as e:
        send(f"🚨 Критическая ошибка: {e}")

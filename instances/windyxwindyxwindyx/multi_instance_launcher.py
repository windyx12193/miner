# multi_instance_launcher.py
import os
import sys
import shutil
import time
import subprocess
import threading
import requests
import logging
from typing import List
from pathlib import Path

# ================== НАСТРОЙКИ (отредактируй при необходимости) ==================
# Путь к основной папке майнера (где лежит miner_notifier.py и папка cookies)
BASE_MINER_DIR = r"C:\Users\to4no\OneDrive\Desktop\Twitch-Channel-Points-Miner-v2-2.0.0"

# Имя исполняемого скрипта майнера внутри каждой копии
MINER_SCRIPT_NAME = "miner_notifier.py"  # у тебя miner_notifier.py

# Telegram (используем текущие данные, которые ты давал)
TELEGRAM_TOKEN = "8466030163:AAGMsDJbGTodyNVn81lVIvV9lKeU4qnGFss"
CHAT_ID = 5998204757

# Папка куда будут создаваться изолированные инстансы
INSTANCES_DIR = os.path.join(BASE_MINER_DIR, "instances")

# Политика копирования: какие папки НЕ копировать
EXCLUDE_DIRS = {"logs", "analytics", ".git", "__pycache__"}

# Интервал опроса процессов (сек)
POLL_INTERVAL = 1.0

# Перезапускать упавшие процессы?
RESTART_ON_CRASH = False
MAX_RESTARTS = 3

# Отправлять ли heartbeat (каждую N минут) в Telegram чтобы подтвердить "OK"
HEARTBEAT_MINUTES = 60  # 0 или None чтобы отключить
# ==============================================================================

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")

def send_telegram(msg: str):
    try:
        requests.post(
            f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage",
            data={"chat_id": CHAT_ID, "text": msg},
            timeout=10
        )
    except Exception as e:
        logging.warning("Failed to send Telegram message: %s", e)

def list_cookie_files(base_dir: str) -> List[str]:
    cookies_dir = os.path.join(base_dir, "cookies")
    if not os.path.isdir(cookies_dir):
        logging.error("Cookies folder not found: %s", cookies_dir)
        return []
    # ищем только .pkl файлы (имя до .pkl возьмём как username)
    files = [f for f in os.listdir(cookies_dir) if f.lower().endswith(".pkl")]
    return [os.path.join(cookies_dir, f) for f in files]

def copy_miner_base(dest_dir: str):
    """
    Копируем всю структуру BASE_MINER_DIR в dest_dir, игнорируя EXCLUDE_DIRS.
    Если dest_dir уже существует - ничего не делаем (обновлять можно при необходимости).
    """
    base = Path(BASE_MINER_DIR)
    dest = Path(dest_dir)
    if dest.exists():
        logging.info("Instance folder already exists, skipping copy: %s", dest_dir)
        return
    logging.info("Copying base miner files to %s ...", dest_dir)

    def ignore_func(src, names):
        ignored = set()
        for d in EXCLUDE_DIRS:
            if d in names:
                ignored.add(d)
        # также исключаем сам instances/ чтобы не копировать рекурсивно
        if "instances" in names:
            ignored.add("instances")
        return ignored

    shutil.copytree(str(base), str(dest), ignore=ignore_func, dirs_exist_ok=False)
    # ensure cookies dir exists
    (dest / "cookies").mkdir(parents=True, exist_ok=True)

class Instance:
    def __init__(self, username: str, cookie_src_path: str):
        self.username = username
        self.cookie_src_path = cookie_src_path
        self.instance_dir = os.path.join(INSTANCES_DIR, username)
        self.logs_dir = os.path.join(self.instance_dir, "logs")
        self.proc: subprocess.Popen | None = None
        self.restarts = 0

    def prepare(self):
        copy_miner_base(self.instance_dir)
        # copy cookie into instance cookies folder
        dest_cookie = os.path.join(self.instance_dir, "cookies", os.path.basename(self.cookie_src_path))
        try:
            shutil.copy2(self.cookie_src_path, dest_cookie)
            logging.info("[%s] Copied cookie to instance: %s", self.username, dest_cookie)
        except Exception as e:
            logging.error("[%s] Failed to copy cookie: %s", self.username, e)
            raise

        # make logs dir
        os.makedirs(self.logs_dir, exist_ok=True)

    def start(self):
        # Start miner in the instance dir
        script_path = os.path.join(self.instance_dir, MINER_SCRIPT_NAME)
        if not os.path.isfile(script_path):
            logging.error("[%s] Miner script not found: %s", self.username, script_path)
            raise FileNotFoundError(script_path)

        out_path = os.path.join(self.logs_dir, f"{self.username}.out")
        err_path = os.path.join(self.logs_dir, f"{self.username}.err")
        out_f = open(out_path, "a", encoding="utf-8")
        err_f = open(err_path, "a", encoding="utf-8")

        # Запуск: используем 'py' чтобы явно запускать тот же Python
        cmd = ["py", MINER_SCRIPT_NAME]
        logging.info("[%s] Starting: %s (cwd=%s)", self.username, " ".join(cmd), self.instance_dir)
        send_telegram(f"🟢 [{self.username}] Запущен miner (cwd={self.instance_dir})")
        self.proc = subprocess.Popen(cmd, cwd=self.instance_dir, stdout=out_f, stderr=err_f, text=True)
        self.restarts = 0

    def stop(self):
        if self.proc and self.proc.poll() is None:
            try:
                logging.info("[%s] Terminating process pid=%s", self.username, self.proc.pid)
                self.proc.terminate()
                try:
                    self.proc.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    logging.info("[%s] Killing process pid=%s", self.username, self.proc.pid)
                    self.proc.kill()
            except Exception as e:
                logging.warning("[%s] Error stopping process: %s", self.username, e)
        self.proc = None
        send_telegram(f"🔴 [{self.username}] Остановлен")

    def check(self):
        if not self.proc:
            return
        ret = self.proc.poll()
        if ret is None:
            return  # alive
        # process ended
        logging.warning("[%s] Process ended with code %s", self.username, ret)
        send_telegram(f"🔻 [{self.username}] Завершился с кодом {ret}")
        self.proc = None
        if RESTART_ON_CRASH and self.restarts < MAX_RESTARTS:
            self.restarts += 1
            wait = min(10 * self.restarts, 60)
            send_telegram(f"♻️ [{self.username}] Перезапуск через {wait}s (попытка {self.restarts})")
            logging.info("[%s] Will restart in %s seconds", self.username, wait)
            time.sleep(wait)
            try:
                self.start()
            except Exception as e:
                logging.error("[%s] Restart failed: %s", self.username, e)
                send_telegram(f"❌ [{self.username}] Ошибка перезапуска: {e}")

def main():
    # ensure base dir exists
    if not os.path.isdir(BASE_MINER_DIR):
        logging.error("Base miner dir not found: %s", BASE_MINER_DIR)
        print("Base miner dir not found:", BASE_MINER_DIR)
        return

    os.makedirs(INSTANCES_DIR, exist_ok=True)

    cookie_files = list_cookie_files(BASE_MINER_DIR)
    if not cookie_files:
        logging.error("No cookie files found in cookies/ - place .pkl files named <username>.pkl")
        print("No cookie files found in cookies/ - place .pkl files named <username>.pkl")
        return

    instances: List[Instance] = []
    for c in cookie_files:
        username = os.path.splitext(os.path.basename(c))[0]
        inst = Instance(username, c)
        try:
            inst.prepare()
        except Exception as e:
            logging.error("Failed to prepare instance for %s: %s", username, e)
            continue
        instances.append(inst)

    # start all
    for inst in instances:
        try:
            inst.start()
        except Exception as e:
            logging.error("Failed to start instance %s: %s", inst.username, e)
            send_telegram(f"❌ [{inst.username}] Failed to start: {e}")

    # monitor loop + optional heartbeat
    last_heartbeat = time.time()
    try:
        while True:
            for inst in instances:
                inst.check()
            # heartbeat
            if HEARTBEAT_MINUTES and HEARTBEAT_MINUTES > 0:
                if time.time() - last_heartbeat > HEARTBEAT_MINUTES * 60:
                    send_telegram(f"✅ All instances running ({len(instances)}) — heartbeat")
                    last_heartbeat = time.time()
            time.sleep(POLL_INTERVAL)
    except KeyboardInterrupt:
        logging.info("Received KeyboardInterrupt, shutting down instances...")
        print("Shutting down...")
        for inst in instances:
            inst.stop()
        send_telegram("🔴 All instances stopped (keyboard interrupt).")
    except Exception as e:
        logging.exception("Main loop error: %s", e)
        send_telegram(f"🚨 Launcher crashed: {e}")
        for inst in instances:
            inst.stop()

if __name__ == "__main__":
    logging.info("Launcher starting, base dir: %s", BASE_MINER_DIR)
    send_telegram("🟢 Multi-instance launcher starting...")
    main()

#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import time
import random
import pickle
import json
import logging
from typing import List, Optional, Dict, Any

import requests

# --------------- Настройки ---------------
CHANNELS_FILE = "channels.txt"          # список целевых логинов (один в строке)
COOKIES_DIR = "cookies"                 # папка с cookies (pickle/json) — необязательно
TOKEN_FILE = "token.txt"                # альтернативный файл с токеном (если cookie не помогли)
LOG_FILE = "follow_api_log.txt"
CLIENT_ID = "kimne78kx3ncx6brgo4mv6wki5h1ko"  # Twitch web client-id (обычно используется вебом)
MIN_DELAY = 3.0    # минимальная пауза между follow (сек)
MAX_DELAY = 7.0    # максимальная пауза между follow (сек)
# -----------------------------------------

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")


def log_line(s: str):
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} | {s}\n")


def load_channels(fname: str) -> List[str]:
    if not os.path.exists(fname):
        logging.error("channels.txt не найден. Создай файл со списком логинов по одному в строке.")
        return []
    with open(fname, "r", encoding="utf-8") as f:
        lines = [ln.strip() for ln in f if ln.strip() and not ln.strip().startswith("#")]
    return lines


def read_token_from_token_file(path: str) -> Optional[str]:
    if not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8") as f:
        t = f.read().strip()
        return t if t else None


def try_extract_token_from_cookie_obj(data: Any) -> Optional[str]:
    """
    Попробуем достать токен из разных форматов:
    - список dicts [{'name':..., 'value':...}, ...]
    - dict name->value
    - requests.cookies.RequestsCookieJar
    """
    # если список словарей
    if isinstance(data, list):
        for item in data:
            if isinstance(item, dict):
                name = item.get("name", "").lower()
                val = item.get("value", "")
                # на вебе twitch обычно хранит токен в cookie "auth-token"
                if name in ("auth-token", "auth_token", "auth", "token"):
                    return val
    # если dict name->value
    if isinstance(data, dict):
        for k, v in data.items():
            if isinstance(k, str) and k.lower() in ("auth-token", "auth_token", "auth", "token"):
                return str(v)
        # иногда cookie представлено как {'cookies':[...]}
        if "cookies" in data and isinstance(data["cookies"], list):
            return try_extract_token_from_cookie_obj(data["cookies"])
    # RequestsCookieJar или similar: try to iterate
    try:
        for c in data:
            try:
                name = getattr(c, "name", None) or c.get("name")
                val = getattr(c, "value", None) or c.get("value")
                if isinstance(name, str) and name.lower() in ("auth-token", "auth_token", "auth", "token"):
                    return val
            except Exception:
                continue
    except Exception:
        pass
    return None


def find_token_in_cookies_dir(dirpath: str) -> Optional[str]:
    """Просмотреть все файлы в cookies/ и попытаться извлечь auth-token"""
    if not os.path.isdir(dirpath):
        return None
    for fn in os.listdir(dirpath):
        full = os.path.join(dirpath, fn)
        if not os.path.isfile(full):
            continue
        # пробуем как json
        try:
            with open(full, "r", encoding="utf-8") as f:
                txt = f.read()
                # быстрый фильтр — если файл явно json
                if txt.lstrip().startswith("{") or txt.lstrip().startswith("["):
                    try:
                        data = json.loads(txt)
                        tok = try_extract_token_from_cookie_obj(data)
                        if tok:
                            logging.info("Токен найден в %s", full)
                            return tok
                    except Exception:
                        pass
        except Exception:
            pass
        # пробуем как pickle
        try:
            with open(full, "rb") as f:
                data = pickle.load(f)
                tok = try_extract_token_from_cookie_obj(data)
                if tok:
                    logging.info("Токен найден в %s (pickle)", full)
                    return tok
        except Exception:
            pass
    return None


# ----------- Twitch API helpers -----------
def helix_get_user_by_login(login: str, token: str) -> Optional[Dict[str, Any]]:
    url = "https://api.twitch.tv/helix/users"
    headers = {"Authorization": f"Bearer {token}", "Client-Id": CLIENT_ID}
    params = {"login": login}
    r = requests.get(url, headers=headers, params=params, timeout=15)
    if r.status_code == 200:
        j = r.json()
        data = j.get("data", [])
        if data:
            return data[0]
        return None
    else:
        logging.warning("Ошибка получения user '%s' — статус %s, ответ: %s", login, r.status_code, r.text[:300])
        return None


def helix_get_me(token: str) -> Optional[Dict[str, Any]]:
    # если сделать GET /helix/users без params, вернёт данные пользователя, чей токен использован
    url = "https://api.twitch.tv/helix/users"
    headers = {"Authorization": f"Bearer {token}", "Client-Id": CLIENT_ID}
    r = requests.get(url, headers=headers, timeout=15)
    if r.status_code == 200:
        j = r.json()
        data = j.get("data", [])
        if data:
            return data[0]
    else:
        logging.warning("helix_get_me: status %s: %s", r.status_code, r.text[:300])
    return None


def helix_follow(from_id: str, to_id: str, token: str) -> (bool, int, str):
    """
    Создать follow: POST /helix/users/follows?from_id=&to_id=
    Возвращает (успех, статус_code, текст)
    """
    url = "https://api.twitch.tv/helix/users/follows"
    headers = {"Authorization": f"Bearer {token}", "Client-Id": CLIENT_ID, "Content-Type": "application/json"}
    params = {"from_id": from_id, "to_id": to_id}
    r = requests.post(url, headers=headers, params=params, timeout=20)
    ok = r.status_code in (204, 200)
    return ok, r.status_code, r.text


# -------------------------------------------

def main():
    channels = load_channels(CHANNELS_FILE)
    if not channels:
        return

    # 1) получаем токен: первым делом из token.txt
    token = read_token_from_token_file(TOKEN_FILE)
    if token:
        logging.info("Используем токен из %s", TOKEN_FILE)
    else:
        # 2) пробуем найти в cookies/
        token = find_token_in_cookies_dir(COOKIES_DIR)
        if token:
            logging.info("Токен извлечён из папки cookies/")
    if not token:
        logging.error("OAuth токен не найден. Положи auth-token в token.txt или экспортируй cookies в папку cookies/ (json/pickle).")
        logging.error("Инструкция: в браузере -> DevTools -> Application -> Cookies -> twitch.tv -> скопируй значение cookie 'auth-token' в token.txt")
        return

    # 3) найдём собственный from_id через helix
    me = helix_get_me(token)
    if not me:
        logging.error("Не удалось получить данные аккаунта (token неверный или нет доступа). Ответ сервера в лог.")
        log_line("ERROR: helix_get_me failed; token invalid or insufficient scope")
        return
    my_id = me.get("id")
    my_login = me.get("login")
    logging.info("Выполняем подписи от аккаунта: %s (%s)", my_login, my_id)
    log_line(f"START: from {my_login} ({my_id}) count={len(channels)}")

    # 4) обход списка
    for idx, login in enumerate(channels, start=1):
        logging.info("(%d/%d) Обработка: %s", idx, len(channels), login)
        # получить ID цели
        target = helix_get_user_by_login(login, token)
        if not target:
            logging.warning("Не найден юзер %s — пропуск", login)
            log_line(f"NOT_FOUND: {login}")
            # небольшая пауза и продолжение
            time.sleep(random.uniform(MIN_DELAY, MAX_DELAY))
            continue
        to_id = target.get("id")
        # выполнить follow
        ok, status, text = helix_follow(my_id, to_id, token)
        if ok:
            logging.info("[%s] Подписка успешна (HTTP %d)", login, status)
            log_line(f"FOLLOWED: {login} ({to_id}) status={status}")
        else:
            logging.warning("[%s] Не удалось подписаться — HTTP %d, ответ: %.200s", login, status, text)
            # логируем подробно
            log_line(f"ERROR: {login} status={status} resp={text[:600].replace(chr(10),' ')}")
            # Если 401/403 — проблема с токеном/доступом -> выходим
            if status in (401, 403):
                logging.error("Получен %d — токен не имеет прав или устарел. Прерывание.", status)
                break

        # рандомная задержка
        delay = random.uniform(MIN_DELAY, MAX_DELAY)
        logging.info("Пауза %.1f сек.", delay)
        time.sleep(delay)

    log_line("DONE")
    logging.info("Готово — лог записан в %s", LOG_FILE)


if __name__ == "__main__":
    main()

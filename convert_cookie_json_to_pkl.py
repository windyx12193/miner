import json
import pickle

# имя cookie-файла без расширения
ACCOUNT = "rengr1nqxgk2s"

src = f"{ACCOUNT}.pkl"   # на самом деле JSON
dst = f"{ACCOUNT}_fixed.pkl"

with open(src, "r", encoding="utf-8") as f:
    data = json.load(f)

# Twitch Miner ожидает список словарей с name/value
cookies = []
for c in data:
    cookies.append({
        "name": c.get("name"),
        "value": c.get("value"),
        "domain": c.get("domain", ".twitch.tv"),
        "path": c.get("path", "/"),
    })

with open(dst, "wb") as f:
    pickle.dump(cookies, f)

print(f"✅ Готово! Файл сохранён как: {dst}")

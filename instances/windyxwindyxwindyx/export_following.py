from selenium import webdriver
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.firefox.options import Options
from selenium.webdriver.common.by import By
from webdriver_manager.firefox import GeckoDriverManager
import time

# === НАСТРОЙКИ ===
USERNAME = "windyxwindyxwindyx"  # твой логин Twitch
SCROLL_PAUSE_TIME = 2            # задержка между прокрутками (сек)
MAX_SCROLLS = 50                 # максимум попыток прокрутки

# === НАСТРОЙКА FIREFOX ===
options = Options()
options.set_preference("dom.webnotifications.enabled", False)
options.set_preference("media.volume_scale", "0.0")
options.binary_location = r"C:\Users\to4no\AppData\Local\Mozilla Firefox\firefox.exe"

print("🚀 Открываем Firefox...")
driver = webdriver.Firefox(service=Service(GeckoDriverManager().install()), options=options)

url = f"https://www.twitch.tv/{USERNAME}/following"
driver.get(url)

print("👉 Войди в Twitch вручную (если не вошёл автоматически).")
print("⏳ После входа дождись загрузки страницы со списком фолловеров.")

input("Когда страница полностью загрузилась, нажми ENTER, чтобы начать парсинг...")

# === ПРОКРУТКА СТРАНИЦЫ ===
print("📜 Прокручиваем страницу, чтобы подгрузить всех фолловеров...")
last_height = driver.execute_script("return document.body.scrollHeight")

for i in range(MAX_SCROLLS):
    driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
    time.sleep(SCROLL_PAUSE_TIME)
    new_height = driver.execute_script("return document.body.scrollHeight")
    if new_height == last_height:
        print(f"✅ Конец списка достигнут после {i} прокруток.")
        break
    last_height = new_height

# === СБОР ДАННЫХ ===
print("🔍 Собираем ники...")
elements = driver.find_elements(By.CSS_SELECTOR, "a[data-a-id='card-username']")
followers = [el.text.strip() for el in elements if el.text.strip()]

# === СОХРАНЕНИЕ ===
with open("followers.txt", "w", encoding="utf-8") as f:
    for i, name in enumerate(followers, start=1):
        f.write(f"{i}. {name}\n")

print(f"✅ Найдено {len(followers)} фолловеров. Список сохранён в followers.txt")

driver.quit()

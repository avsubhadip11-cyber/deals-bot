import os
import re
import threading
import requests
from collections import deque
from urllib.parse import urlparse, parse_qs, quote
from flask import Flask
from telethon import TelegramClient, events
from telethon.sessions import StringSession

# === Configuration (Render Environment Variables থেকে নেবে, না থাকলে ডিফল্ট) ===
API_ID = int(os.environ.get("API_ID", "0"))
API_HASH = os.environ.get("API_HASH", "")
SESSION_STRING = os.environ.get("SESSION_STRING", "")
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")

SOURCE_CHANNELS = ["Eagletech Shopping Deals"]  # বা চ্যানেলের username
TARGET_CHANNEL = os.environ.get("TARGET_CHANNEL", "PocketSaveDeals")

AMAZON_TAG = os.environ.get("AMAZON_TAG", "subhadip0b28-21")
EARNKARO_ID = os.environ.get("EARNKARO_ID", "YOUR_EARNKARO_ID")  # এখানে তোমার EarnKaro আইডি বসাও

AMAZON_DOMAINS = ("amazon.", "amzn.to", "amzn.in", "link.amazon")
EARNKARO_DOMAINS = (
    "flipkart.com", "fkrt.it", "dl.flipkart.com", "fkrt.cc", "fkrt.co",
    "shopsy.in", "myntra.com", "myntr.it", "myntr.in"
)

RECENT_POSTED_KEYS = deque(maxlen=500)

# === Render Web Service Keep-Alive Server ===
app = Flask(__name__)

@app.route("/")
def home():
    return "Bot is running!"

def run_web():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)

# === Helper Functions ===
def shorten_url(long_url):
    try:
        api_url = f"https://is.gd/create.php?format=simple&url={quote(long_url, safe='')}"
        res = requests.get(api_url, headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
        if res.status_code == 200 and res.text.startswith("http"):
            return res.text.strip()
    except Exception:
        pass
    return long_url

def extract_clean_destination(url):
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
        "Accept-Language": "en-US,en;q=0.9"
    }
    current_url = url
    for _ in range(5):
        try:
            res = requests.get(current_url, headers=headers, allow_redirects=True, timeout=10)
            current_url = res.url
        except Exception:
            break
    return current_url

def clean_and_tag_amazon(url):
    clean_url = extract_clean_destination(url)
    asin_match = re.search(r"/(?:dp|gp/product)/([A-Z0-9]{10})", clean_url)
    if asin_match:
        asin = asin_match.group(1)
        tagged = f"https://www.amazon.in/dp/{asin}?tag={AMAZON_TAG}"
    else:
        base_url = clean_url.split("?")[0]
        tagged = f"{base_url}?tag={AMAZON_TAG}"
    return shorten_url(tagged)

def convert_to_earnkaro(url):
    clean_url = extract_clean_destination(url)
    encoded_url = quote(clean_url, safe="")
    # EarnKaro tracking redirect format
    ek_tracking_url = f"https://ekaro.in/enkr20230101s{EARNKARO_ID}?url={encoded_url}"
    return shorten_url(ek_tracking_url)

# === Telegram Client Setup ===
if SESSION_STRING:
    client = TelegramClient(StringSession(SESSION_STRING), API_ID, API_HASH)
else:
    client = TelegramClient("bot", API_ID, API_HASH)

@client.on(events.NewMessage(chats=SOURCE_CHANNELS))
async def handler(event):
    text = event.raw_text or ""

    # নন-শপিং প্রোমোশন বাদ দেওয়ার ফিল্টার
    if any(keyword in text.lower() for keyword in ["sign-up", "bonus", "wallet"]):
        return

    urls = re.findall(r"(https?://[^\s]+)", text)
    if not urls:
        return

    updated_text = text
    converted = False

    for url in urls:
        lower_url = url.lower()
        new_url = None

        if any(domain in lower_url for domain in AMAZON_DOMAINS):
            new_url = clean_and_tag_amazon(url)
            converted = True
        elif any(domain in lower_url for domain in EARNKARO_DOMAINS):
            new_url = convert_to_earnkaro(url)
            converted = True

        if new_url:
            updated_text = updated_text.replace(url, new_url)

    if not converted:
        return

    dedupe_key = updated_text.strip()[:120]
    if dedupe_key in RECENT_POSTED_KEYS:
        return
    RECENT_POSTED_KEYS.append(dedupe_key)

    if event.photo or event.media:
        await client.send_file(TARGET_CHANNEL, event.media, caption=updated_text)
    else:
        await client.send_message(TARGET_CHANNEL, updated_text)

if __name__ == "__main__":
    # Flask ওয়েব সার্ভার আলাদা থ্রেডে চালু করা (Render-এর জন্য জরুরি)
    threading.Thread(target=run_web, daemon=True).start()

    if SESSION_STRING:
        client.start()
    else:
        client.start(bot_token=BOT_TOKEN)

    print("Bot started successfully...")
    client.run_until_disconnected()

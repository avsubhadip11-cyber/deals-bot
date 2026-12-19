import os
import re
from collections import deque
from PIL import Image
import requests
from telethon import TelegramClient, events
from urllib.parse import urlparse, urlunparse

# Configuration
API_ID = 'YOUR_API_ID'
API_HASH = 'YOUR_API_HASH'
BOT_TOKEN = 'YOUR_BOT_TOKEN'
SOURCE_CHANNELS = [
    'EagleTech',  # Use username or invite link
]
TARGET_CHANNEL = 'YOUR_TARGET_CHANNEL'

AMAZON_TAG = 'subhadip0b28-21'
RECENT_POSTED_KEYS = deque(maxlen=500)

client = TelegramClient('bot', API_ID, API_HASH)

def is_valid_image(image_bytes):
    try:
                img = Image.open(image_bytes)
        img.verify()
        return True
    except Exception:
        return False

def process_amazon_link(url):
    parsed = urlparse(url)
    if 'amazon' in parsed.netloc:
        asin_match = re.search(r'/dp/([A-Z0-9]{10})', parsed.path)
        if asin_match:
            asin = asin_match.group(1)
            return f"https://www.amazon.in/dp/{asin}?tag={AMAZON_TAG}"
    return url

@client.on(events.NewMessage(chats=SOURCE_CHANNELS))
async def handler(event):
    text = event.raw_text or ""

    # Filter out non-shopping promotions
    if any(keyword in text.lower() for keyword in ['sign-up', 'bonus', 'wallet']):
        return

    urls = re.findall(r'(https?://[^\s]+)', text)
    if not urls:
        return

    processed_urls = []
    has_amazon = False
    for url in urls:
        if 'amazon' in url:
            new_url = process_amazon_link(url)
            processed_urls.append(new_url)
            has_amazon = True
        elif any(store in url for store in ['flipkart', 'myntra', 'ajio', 'youtube', 'is.gd', 'bit.ly']):
            return  # Block unwanted stores/shorteners
        else:
            processed_urls.append(url)

    if not has_amazon or not processed_urls:
        return

    product_key = tuple(sorted(processed_urls))
    if product_key in RECENT_POSTED_KEYS:
        return
    RECENT_POSTED_KEYS.append(product_key)

    # Check for image and filter out EagleTech watermarks
    image_bytes = None
    if event.photo:
        image_bytes = await event.download_media(bytes)
        if image_bytes and not is_valid_image(image_bytes):
            image_bytes = None

    new_text = text
    for old_url, new_url in zip(urls, processed_urls):
        new_text = new_text.replace(old_url, new_url)

    await client.send_message(TARGET_CHANNEL, new_text, file=image_bytes)

client.start(bot_token=BOT_TOKEN)
client.run_until_disconnected()

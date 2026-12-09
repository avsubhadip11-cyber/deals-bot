import threading
from flask import Flask

app = Flask(__name__)

@app.route('/')
def home():
    return "Bot is running!"

def run_web():
    app.run(host="0.0.0.0", port=10000)

threading.Thread(target=run_web).start()

import os
import re
import urllib.request
import urllib.parse
from telethon import TelegramClient, events
from telethon.sessions import StringSession

API_ID = 39216234
API_HASH = "34be32a21b4686f082dcfe8e200bfb5c"
SESSION_STRING = os.environ.get("SESSION_STRING")

SOURCE_NAME = "EagleTek Shopping Deals"
DEST_CHANNEL = "PocketSaveDeals"
AMAZON_TAG = "subhadip0b28-21"
EARNKARO_USER_ID = "327267"

client = TelegramClient(StringSession(SESSION_STRING), API_ID, API_HASH)

# শুধুমাত্র এই তিনটি প্ল্যাটফর্মের ডোমেইনই অনুমোদিত
AMAZON_DOMAINS = ["amazon.", "amzn.to", "amzn.in", "link.amazon"]
FLIPKART_DOMAINS = ["flipkart.com", "fkrt.it", "dl.flipkart.com", "fkrt.cc", "fkrt.co"]
MYNTRA_DOMAINS = ["myntra.com", "myntr.it", "myntr.in"]

def get_final_url(url):
    try:
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.9'
        }
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=8) as response:
            return response.geturl()
    except Exception:
        return url

def is_valid_image_url(img_url):
    if not img_url or not img_url.startswith("http"):
        return False
    lowered = img_url.lower()
    # ওয়েবসাইটের ডিফল্ট লোগো বা আইকন বাদ দেওয়া
    bad_keywords = ["logo", "icon", "default", "myntra-logo", "amazon-logo", "placeholder", "sprite", "1x1"]
    return not any(bad in lowered for bad in bad_keywords)

def get_clean_product_image(url):
    final_url = get_final_url(url)
    lowered_url = final_url.lower()

    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8',
        'Accept-Language': 'en-IN,en-GB;q=0.9,en-US;q=0.8,en;q=0.7',
        'Referer': 'https://www.google.com/'
    }

    # ১. HTML পেজ থেকে আসল প্রোডাক্টের ছবি খোঁজা (Amazon, Flipkart, Myntra সবার জন্য)
    try:
        req = urllib.request.Request(final_url, headers=headers)
        with urllib.request.urlopen(req, timeout=8) as response:
            html = response.read().decode('utf-8', errors='ignore')

        # Myntra-র হাই-রেজোলিউশন প্রোডাক্ট ইমেজ প্যাটার্ন
        if "myntra.com" in lowered_url:
            myntra_imgs = re.findall(r'https://assets\.myntassets\.com/[^"\'\s\\]+?\.(?:jpg|jpeg|webp|png)', html, re.I)
            for img in myntra_imgs:
                if is_valid_image_url(img) and ("/images/" in img or "/assets/images/" in img):
                    return img

        # Amazon-এর মেইন প্রোডাক্ট ইমেজ প্যাটার্ন
        if "amazon." in lowered_url:
            amz_match = re.search(r'"hiRes"\s*:\s*"(https://m\.media-amazon\.com/images/I/[^"]+)"', html)
            if not amz_match:
                amz_match = re.search(r'"large"\s*:\s*"(https://m\.media-amazon\.com/images/I/[^"]+)"', html)
            if amz_match and is_valid_image_url(amz_match.group(1)):
                return amz_match.group(1)

        # সাধারণ og:image বা twitter:image ট্যাগ চেক করা
        og_patterns = [
            r'<meta\s+property=["\']og:image["\']\s+content=["\'](.*?)["\']',
            r'<meta\s+content=["\'](.*?)["\']\s+property=["\']og:image["\']',
            r'<meta\s+name=["\']twitter:image["\']\s+content=["\'](.*?)["\']'
        ]
        for pat in og_patterns:
            m = re.search(pat, html, re.I)
            if m and is_valid_image_url(m.group(1)):
                return m.group(1)
    except Exception:
        pass

    # ২. Amazon-এর HTML ব্লক হলে ASIN ফলব্যাক ব্যবহার করা
    asin_match = re.search(r'/(?:dp|gp/product|d)/([A-Z0-9]{10})', final_url, re.I)
    if asin_match:
        asin = asin_match.group(1)
        return f"https://images-na.ssl-images-amazon.com/images/P/{asin}.01._SCLZZZZZZZ_.jpg"

    return None

def clean_and_tag_amazon(url):
    final_url = get_final_url(url)
    asin_match = re.search(r'/(?:dp|gp/product|d)/([A-Z0-9]{10})', final_url, re.I)
    if asin_match:
        asin = asin_match.group(1)
        return f"https://www.amazon.in/dp/{asin}?tag={AMAZON_TAG}"
    base_url = final_url.split('?')[0]
    return f"{base_url}?tag={AMAZON_TAG}"

def convert_to_earnkaro(url):
    final_url = get_final_url(url)
    encoded_url = urllib.parse.quote_plus(final_url)
    return f"https://earnkaro.com/deal?r={EARNKARO_USER_ID}&url={encoded_url}"

def process_message(text):
    if not text:
        return None, None, False

    pattern = r'https?://[^\s]+'
    first_target_url = None
    has_allowed_store = False

    def replacer(match):
        nonlocal first_target_url, has_allowed_store
        raw_url = match.group(0).rstrip('.,;()[]')
        lowered = raw_url.lower()

        if any(d in lowered for d in AMAZON_DOMAINS):
            has_allowed_store = True
            res = clean_and_tag_amazon(raw_url)
            if not first_target_url:
                first_target_url = res
            return res

        elif any(d in lowered for d in (FLIPKART_DOMAINS + MYNTRA_DOMAINS)):
            has_allowed_store = True
            res = convert_to_earnkaro(raw_url)
            if not first_target_url:
                first_target_url = raw_url
            return res

        return raw_url

    modified_text = re.sub(pattern, replacer, text)
    return modified_text, first_target_url, has_allowed_store

async def main():
    await client.start()

    target_entity = None
    async for dialog in client.iter_dialogs():
        if dialog.name == SOURCE_NAME or getattr(dialog.entity, 'username', '') == "Loot_shoppingdeals23":
            target_entity = dialog.entity
            break

    if not target_entity:
        print(f"Error: Channel '{SOURCE_NAME}' not found!")
        return

    print(f"\n[+] Koyeb Worker Active! Monitoring: {target_entity.title}")

    @client.on(events.NewMessage(chats=target_entity))
    async def handler(event):
        original_text = event.message.text or ""
        modified_text, target_url, is_allowed = process_message(original_text)

        # Amazon, Flipkart বা Myntra না হলে পোস্টটি পুরোপুরি ইগনোর করবে (প্রমোশনাল অ্যাড ব্লক)
        if not is_allowed:
            print("[-] Ignored non-shopping/promotional post.")
            return

        image_url = None
        if target_url:
            image_url = get_clean_product_image(target_url)

        try:
            # ১ম অগ্রাধিকার: ওয়েবসাইট থেকে পাওয়া আসল প্রোডাক্টের ছবি
            if image_url:
                await client.send_file(DEST_CHANNEL, file=image_url, caption=modified_text)
            # ২য় অগ্রাধিকার: সোর্স চ্যানেলের পোস্টে যদি অলরেডি প্রোডাক্টের ফটো থাকে
            elif event.message.photo:
                await client.send_file(DEST_CHANNEL, file=event.message.photo, caption=modified_text)
            # ৩য় অগ্রাধিকার: ছবি না পাওয়া গেলে টেক্সট পোস্ট (লিংক প্রিভিউ ছাড়া, যাতে লোগো না আসে)
            else:
                await client.send_message(DEST_CHANNEL, modified_text, link_preview=False)
        except Exception as e:
            print(f"[-] Error: {e}")

    await client.run_until_disconnected()

with client:
    client.loop.run_until_complete(main())

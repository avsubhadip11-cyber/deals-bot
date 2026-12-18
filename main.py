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
from collections import deque
from telethon import TelegramClient, events
from telethon.sessions import StringSession

API_ID = 39216234
API_HASH = "34be32a21b4686f082dcfe8e200bfb5c"
SESSION_STRING = os.environ.get("SESSION_STRING")

# সোর্স চ্যানেল: Kool Tech
SOURCE_USERNAME = "kooltech3"
DEST_CHANNEL = "PocketSaveDeals"
AMAZON_TAG = "subhadip0b28-21"

client = TelegramClient(StringSession(SESSION_STRING), API_ID, API_HASH)

# ডুপ্লিকেট পোস্ট বন্ধ করার মেমোরি
RECENT_POSTED_KEYS = deque(maxlen=100)

AMAZON_DOMAINS = ["amazon.", "amzn.to", "amzn.in", "amzn.clnk.in", "link.amazon"]

def extract_clean_destination(url):
    """অন্যের অ্যাফিলিয়েট রিডাইরেক্ট ভেঙে আসল Amazon প্রোডাক্ট লিঙ্ক বের করে"""
    current_url = url
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
        'Accept-Language': 'en-US,en;q=0.9'
    }

    for _ in range(4):
        try:
            req = urllib.request.Request(current_url, headers=headers)
            with urllib.request.urlopen(req, timeout=8) as response:
                current_url = response.geturl()
        except Exception:
            break

        parsed = urllib.parse.urlparse(current_url)
        params = urllib.parse.parse_qs(parsed.query)
        found_nested = False
        for key in ['dl', 'url', 'u', 'redirect', 'dest', 'target', 'lp']:
            if key in params and params[key][0].startswith('http'):
                current_url = urllib.parse.unquote(params[key][0])
                found_nested = True
                break
        if not found_nested:
            break

    return current_url

def is_valid_real_image(img_url):
    """ছবিটি আসল প্রোডাক্টের কি না এবং ব্ল্যাঙ্ক কি না তা যাচাই করে"""
    if not img_url or not img_url.startswith("http"):
        return False
    lowered = img_url.lower()
    bad_keywords = ["logo", "icon", "default", "amazon-logo", "placeholder", "sprite", "1x1", "banner"]
    if any(bad in lowered for bad in bad_keywords):
        return False

    try:
        req = urllib.request.Request(img_url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = resp.read(5000)
            if len(data) < 2500:
                return False
            return True
    except Exception:
        return False

def get_clean_amazon_image(clean_url):
    """Amazon পেজ থেকে সরাসরি প্রোডাক্টের পরিষ্কার হাই-রেজোলিউশন ছবি বের করে"""
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
        'Referer': 'https://www.google.com/'
    }

    try:
        req = urllib.request.Request(clean_url, headers=headers)
        with urllib.request.urlopen(req, timeout=8) as response:
            html = response.read().decode('utf-8', errors='ignore')

        amz_match = re.search(r'"hiRes"\s*:\s*"(https://m\.media-amazon\.com/images/I/[^"]+)"', html)
        if not amz_match:
            amz_match = re.search(r'"large"\s*:\s*"(https://m\.media-amazon\.com/images/I/[^"]+)"', html)
        if amz_match and is_valid_real_image(amz_match.group(1)):
            return amz_match.group(1)

        for pat in [
            r'<meta\s+property=["\']og:image["\']\s+content=["\'](.*?)["\']',
            r'<meta\s+content=["\'](.*?)["\']\s+property=["\']og:image["\']'
        ]:
            m = re.search(pat, html, re.I)
            if m and is_valid_real_image(m.group(1)):
                return m.group(1)
    except Exception:
        pass

    return None

def clean_and_tag_amazon(url):
    """ASIN বের করে সরাসরি আপনার ট্যাগসহ Amazon লিঙ্ক তৈরি করে"""
    clean_url = extract_clean_destination(url)
    asin_match = re.search(r'/(?:dp|gp/product|d)/([A-Z0-9]{10})', clean_url, re.I)
    if asin_match:
        asin = asin_match.group(1).upper()
        tagged = f"https://www.amazon.in/dp/{asin}?tag={AMAZON_TAG}"
        return tagged, f"https://www.amazon.in/dp/{asin}", f"amz_{asin}"
    else:
        return None, None, None

def process_message(text):
    if not text:
        return None, None, None, False

    # প্রাইম মেম্বারশিপ, গিফট কার্ড বা প্রমোশনাল পোস্ট ব্লক করা
    lower_text = text.lower()
    blocked_words = ["prime membership", "free trial", "free loot", "gift card", "youtube", "youtu.be", "t.me/", "credit card", "apply coupon"]
    if any(word in lower_text for word in blocked_words):
        return None, None, None, False

    pattern = r'https?://[^\s]+'
    first_clean_url = None
    first_unique_key = None
    has_amazon_product = False

    def replacer(match):
        nonlocal first_clean_url, first_unique_key, has_amazon_product
        raw_url = match.group(0).rstrip('.,;()[]')
        lowered = raw_url.lower()

        if any(d in lowered for d in AMAZON_DOMAINS):
            tagged_url, clean_dest, u_key = clean_and_tag_amazon(raw_url)
            if tagged_url:
                has_amazon_product = True
                if not first_clean_url:
                    first_clean_url = clean_dest
                    first_unique_key = u_key
                return tagged_url
        return raw_url

    modified_text = re.sub(pattern, replacer, text)

    # যদি টেক্সটে Amazon ছাড়া অন্য কোনো স্টোরের (যেমন Ajio/Flipkart/Myntra) লিঙ্ক থাকে, তবে স্কিপ করবে
    if not has_amazon_product:
        return None, None, None, False

    return modified_text, first_clean_url, first_unique_key, True

async def main():
    await client.start()

    target_entity = None
    async for dialog in client.iter_dialogs():
        uname = getattr(dialog.entity, 'username', '') or ''
        if uname.lower() == SOURCE_USERNAME.lower() or "kool tech" in (dialog.name or "").lower():
            target_entity = dialog.entity
            break

    if not target_entity:
        print(f"Error: Channel '{SOURCE_USERNAME}' not found!")
        return

    print(f"\n[+] Bot Active! Monitoring ONLY Amazon deals from: {target_entity.title}")

    @client.on(events.NewMessage(chats=target_entity))
    async def handler(event):
        if event.message.is_reply:
            return

        original_text = event.message.text or ""
        modified_text, clean_dest_url, unique_key, is_allowed = process_message(original_text)

        if not is_allowed:
            return

        if unique_key and unique_key in RECENT_POSTED_KEYS:
            return

        image_url = get_clean_amazon_image(clean_dest_url) if clean_dest_url else None

        try:
            # শুধু পরিষ্কার প্রোডাক্টের ছবি পেলেই পোস্ট করবে; ছবি না থাকলে বা সোর্সের ছবিতে ওয়াটারমার্ক থাকলে স্কিপ করবে
            if image_url:
                await client.send_file(DEST_CHANNEL, file=image_url, caption=modified_text)
                if unique_key:
                    RECENT_POSTED_KEYS.append(unique_key)
            elif event.message.photo:
                # Amazon পেজ ব্লক করলে Kool Tech-এর আসল প্রোডাক্ট ছবিটিই ব্যবহার করবে (Kool Tech-এ সাধারণত ওয়াটারমার্ক থাকে না)
                await client.send_file(DEST_CHANNEL, file=event.message.photo, caption=modified_text)
                if unique_key:
                    RECENT_POSTED_KEYS.append(unique_key)
        except Exception as e:
            print(f"[-] Error: {e}")

    await client.run_until_disconnected()

with client:
    client.loop.run_until_complete(main())


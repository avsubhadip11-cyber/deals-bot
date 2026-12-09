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

AMAZON_DOMAINS = ["amazon.", "amzn.to", "amzn.in", "link.amazon"]
FLIPKART_DOMAINS = ["flipkart.com", "fkrt.it", "dl.flipkart.com", "fkrt.cc", "fkrt.co"]
MYNTRA_DOMAINS = ["myntra.com", "myntr.it", "myntr.in"]

def shorten_url(long_url):
    """লম্বা EarnKaro বা Amazon লিঙ্ককে ছোট (TinyURL / is.gd) করে"""
    try:
        api_url = f"https://is.gd/create.php?format=simple&url={urllib.parse.quote_plus(long_url)}"
        req = urllib.request.Request(api_url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=5) as resp:
            short = resp.read().decode('utf-8').strip()
            if short.startswith("http"):
                return short
    except Exception:
        pass

    try:
        api_url = f"http://tinyurl.com/api-create.php?url={urllib.parse.quote_plus(long_url)}"
        req = urllib.request.Request(api_url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=5) as resp:
            short = resp.read().decode('utf-8').strip()
            if short.startswith("http"):
                return short
    except Exception:
        pass

    return long_url

def extract_clean_destination(url):
    """অন্যের অ্যাফিলিয়েট রিডাইরেক্ট (linkredirect/vcommission ইত্যাদি) থেকে আসল পরিষ্কার লিঙ্ক বের করে"""
    try:
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
            'Accept-Language': 'en-US,en;q=0.9'
        }
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=8) as response:
            url = response.geturl()
    except Exception:
        pass

    # যদি URL-এর ভেতরে dl= বা url= প্যারামিটারে আসল লিঙ্ক লুকানো থাকে, তা বের করা
    parsed = urllib.parse.urlparse(url)
    params = urllib.parse.parse_qs(parsed.query)
    for key in ['dl', 'url', 'u', 'redirect', 'dest', 'target']:
        if key in params and params[key][0].startswith('http'):
            url = urllib.parse.unquote(params[key][0])
            break

    # অপ্রয়োজনীয় ট্র্যাকিং প্যারামিটার (af_pmod, utm_, af_ref ইত্যাদি) বাদ দেওয়া
    parsed_clean = urllib.parse.urlparse(url)
    clean_query = urllib.parse.parse_qs(parsed_clean.query)
    keep_keys = ['f', 'rf', 'pid', 'lid', 'q'] # শুধুমাত্র জরুরি ফিল্টার রাখা
    filtered_query = {k: v for k, v in clean_query.items() if k in keep_keys}
    new_query = urllib.parse.urlencode(filtered_query, doseq=True)

    clean_url = urllib.parse.urlunparse((
        parsed_clean.scheme,
        parsed_clean.netloc,
        parsed_clean.path,
        '',
        new_query,
        ''
    ))
    return clean_url

def is_valid_image_url(img_url):
    if not img_url or not img_url.startswith("http"):
        return False
    lowered = img_url.lower()
    bad_keywords = ["logo", "icon", "default", "myntra-logo", "amazon-logo", "placeholder", "sprite", "1x1", "banner"]
    return not any(bad in lowered for bad in bad_keywords)

def get_clean_product_image(clean_url):
    lowered_url = clean_url.lower()
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
        'Referer': 'https://www.google.com/'
    }

    try:
        req = urllib.request.Request(clean_url, headers=headers)
        with urllib.request.urlopen(req, timeout=8) as response:
            html = response.read().decode('utf-8', errors='ignore')

        # Myntra প্রোডাক্ট ইমেজ
        if "myntra.com" in lowered_url:
            myntra_imgs = re.findall(r'https://assets\.myntassets\.com/[^"\'\s\\]+?\.(?:jpg|jpeg|webp|png)', html, re.I)
            for img in myntra_imgs:
                if is_valid_image_url(img) and ("/images/" in img or "/assets/images/" in img):
                    return img

        # Amazon প্রোডাক্ট ইমেজ
        if "amazon." in lowered_url:
            amz_match = re.search(r'"hiRes"\s*:\s*"(https://m\.media-amazon\.com/images/I/[^"]+)"', html)
            if not amz_match:
                amz_match = re.search(r'"large"\s*:\s*"(https://m\.media-amazon\.com/images/I/[^"]+)"', html)
            if amz_match and is_valid_image_url(amz_match.group(1)):
                return amz_match.group(1)

        # og:image চেক
        for pat in [
            r'<meta\s+property=["\']og:image["\']\s+content=["\'](.*?)["\']',
            r'<meta\s+content=["\'](.*?)["\']\s+property=["\']og:image["\']'
        ]:
            m = re.search(pat, html, re.I)
            if m and is_valid_image_url(m.group(1)):
                return m.group(1)
    except Exception:
        pass

    # Amazon ASIN ফলব্যাক
    asin_match = re.search(r'/(?:dp|gp/product|d)/([A-Z0-9]{10})', clean_url, re.I)
    if asin_match:
        asin = asin_match.group(1)
        return f"https://images-na.ssl-images-amazon.com/images/P/{asin}.01._SCLZZZZZZZ_.jpg"

    return None

def clean_and_tag_amazon(url):
    clean_url = extract_clean_destination(url)
    asin_match = re.search(r'/(?:dp|gp/product|d)/([A-Z0-9]{10})', clean_url, re.I)
    if asin_match:
        asin = asin_match.group(1)
        tagged = f"https://www.amazon.in/dp/{asin}?tag={AMAZON_TAG}"
    else:
        base_url = clean_url.split('?')[0]
        tagged = f"{base_url}?tag={AMAZON_TAG}"
    return tagged, clean_url

def convert_to_earnkaro(url):
    clean_url = extract_clean_destination(url)
    encoded_url = urllib.parse.quote_plus(clean_url)
    ek_long = f"https://earnkaro.com/deal?r={EARNKARO_USER_ID}&url={encoded_url}"
    # EarnKaro-র লম্বা লিঙ্কটিকে ছোট করা
    ek_short = shorten_url(ek_long)
    return ek_short, clean_url

def process_message(text):
    if not text:
        return None, None, False

    pattern = r'https?://[^\s]+'
    first_clean_url = None
    has_allowed_store = False

    def replacer(match):
        nonlocal first_clean_url, has_allowed_store
        raw_url = match.group(0).rstrip('.,;()[]')
        lowered = raw_url.lower()

        if any(d in lowered for d in AMAZON_DOMAINS):
            has_allowed_store = True
            tagged_url, clean_dest = clean_and_tag_amazon(raw_url)
            if not first_clean_url:
                first_clean_url = clean_dest
            return tagged_url

        elif any(d in lowered for d in (FLIPKART_DOMAINS + MYNTRA_DOMAINS)):
            has_allowed_store = True
            short_ek_url, clean_dest = convert_to_earnkaro(raw_url)
            if not first_clean_url:
                first_clean_url = clean_dest
            return short_ek_url

        return raw_url

    modified_text = re.sub(pattern, replacer, text)
    return modified_text, first_clean_url, has_allowed_store

def is_square_logo(photo):
    """সোর্স চ্যানেলের ছবিটি বর্গাকার (Square) লোগো কি না তা যাচাই করে"""
    try:
        if hasattr(photo, 'sizes') and photo.sizes:
            last_size = photo.sizes[-1]
            w = getattr(last_size, 'w', 0)
            h = getattr(last_size, 'h', 0)
            if w > 0 and h > 0:
                ratio = w / h
                # ঠিক 1:1 বর্গাকার ছবিগুলো সাধারণত Myntra/Amazon ব্র্যান্ড লোগো হয়
                if 0.95 <= ratio <= 1.05:
                    return True
    except Exception:
        pass
    return False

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
        modified_text, clean_dest_url, is_allowed = process_message(original_text)

        if not is_allowed:
            print("[-] Ignored non-shopping/promotional post.")
            return

        image_url = None
        if clean_dest_url:
            image_url = get_clean_product_image(clean_dest_url)

        try:
            if image_url:
                await client.send_file(DEST_CHANNEL, file=image_url, caption=modified_text)
            elif event.message.photo and not is_square_logo(event.message.photo):
                await client.send_file(DEST_CHANNEL, file=event.message.photo, caption=modified_text)
            else:
                await client.send_message(DEST_CHANNEL, modified_text, link_preview=False)
        except Exception as e:
            print(f"[-] Error: {e}")

    await client.run_until_disconnected()

with client:
    client.loop.run_until_complete(main())

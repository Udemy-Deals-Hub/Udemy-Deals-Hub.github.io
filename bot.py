import html
import json
import os
import re
import time
from urllib.parse import urljoin
import feedparser
import requests
from bs4 import BeautifulSoup

BOT_TOKEN = os.environ["BOT_TOKEN"].strip()
CHANNEL_ID = os.environ["CHANNEL_ID"].strip()

FEED_URLS = [
    "https://coursevania.com/feed/",
]

POSTED_FILE = "posted.json"
MAX_POSTS_PER_RUN = 5  # එක run එකකදී උපරිම පෝස්ට් ගණන (testing වලට 3–5 හොඳයි)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/128.0.0.0 Safari/537.36"
    )
}

CATEGORIES = {
    "tech": {
        "label": "💻 Tech, Coding & AI",
        "tags": "#Tech #Coding #AI #FreeUdemy",
        "keywords": [
            "python", "javascript", "java", "react", "web", "coding", "programming",
            "ai", "chatgpt", "llm", "machine learning", "data science", "sql", "linux",
            "cyber", "hacking", "aws", "azure", "docker", "flutter", "rust", "c++",
            "c#", "node", "devops", "html", "css", "android", "ios", "git", "api"
        ],
    },
    "design": {
        "label": "🎨 Design & Creative",
        "tags": "#Design #Creative #FreeUdemy",
        "keywords": [
            "photoshop", "illustrator", "figma", "ui/ux", "ui ux", "graphic",
            "video editing", "premiere", "after effects", "blender", "3d", "canva",
            "animation", "capcut", "photography", "logo", "design", "davinci",
            "autocad", "indesign", "lightroom", "drawing"
        ],
    },
    "business": {
        "label": "📈 Business & Marketing",
        "tags": "#Business #Marketing #FreeUdemy",
        "keywords": [
            "marketing", "seo", "excel", "business", "freelanc", "shopify",
            "dropshipping", "copywriting", "sales", "finance", "accounting",
            "management", "facebook ads", "google ads", "social media", "power bi",
            "ecommerce", "e-commerce", "entrepreneur", "leadership", "trading", "hr"
        ],
    },
}


def load_posted():
    if not os.path.exists(POSTED_FILE):
        return []
    with open(POSTED_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_posted(posted_list):
    with open(POSTED_FILE, "w", encoding="utf-8") as f:
        json.dump(posted_list[-1000:], f, indent=2)


def detect_category(title, summary=""):
    text = f"{title} {summary}".lower()
    for cat_key, cfg in CATEGORIES.items():
        if any(kw in text for kw in cfg["keywords"]):
            return cat_key
    return None


def get_udemy_slug(udemy_url):
    match = re.search(r"udemy\.com/course/([^/?#]+)", udemy_url, re.IGNORECASE)
    return match.group(1).lower() if match else udemy_url


def extract_course_details(post_url):
    resp = requests.get(post_url, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    image_url = None
    og_image = soup.find("meta", property="og:image")
    if og_image and og_image.get("content"):
        image_url = og_image["content"]

    udemy_pattern = re.compile(
        r"https?://(?:www\.)?udemy\.com/course/[^\s\"'<>]+couponCode=[^\s\"'<>]+",
        re.IGNORECASE,
    )
    match = udemy_pattern.search(resp.text)
    if match:
        return html.unescape(match.group(0)), image_url

    for a in soup.find_all("a", href=True):
        href = urljoin(post_url, a["href"])
        if any(k in href.lower() for k in ("/out/", "/go/", "coupon", "udemy.com/course")):
            try:
                r = requests.get(href, headers=HEADERS, allow_redirects=True, timeout=15)
                if "udemy.com/course/" in r.url.lower() and "couponcode=" in r.url.lower():
                    return r.url, image_url
                nested = udemy_pattern.search(r.text)
                if nested:
                    return html.unescape(nested.group(0)), image_url
            except requests.RequestException:
                continue

    return None, image_url


def send_to_telegram(title, udemy_url, category_key, image_url=None):
    cfg = CATEGORIES[category_key]
    safe_title = html.escape(title)
    caption = (
        f"{cfg['label']}\n\n"
        f"🎓 <b>{safe_title}</b>\n\n"
        f"💰 <b>Price:</b> FREE (100% Off Coupon)\n"
        f"⏳ <i>Limited time / enrollments — grab it fast!</i>\n\n"
        f"{cfg['tags']}"
    )

    reply_markup = {
        "inline_keyboard": [
            [{"text": "🚀 Enroll Now (Free)", "url": udemy_url}]
        ]
    }

    if image_url:
        r = requests.post(
            f"https://api.telegram.org/bot{BOT_TOKEN}/sendPhoto",
            json={
                "chat_id": CHANNEL_ID,
                "photo": image_url,
                "caption": caption,
                "parse_mode": "HTML",
                "reply_markup": reply_markup,
            },
            timeout=20,
        )
        if r.ok:
            return True
        print(f"sendPhoto failed ({r.status_code}): {r.text} — falling back to sendMessage")

    r = requests.post(
        f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
        json={
            "chat_id": CHANNEL_ID,
            "text": caption,
            "parse_mode": "HTML",
            "reply_markup": reply_markup,
            "disable_web_page_preview": False,
        },
        timeout=20,
    )
    if not r.ok:
        raise RuntimeError(f"Telegram API error ({r.status_code}): {r.text}")
    return True


def main():
    posted = load_posted()
    posted_set = set(posted)
    sent_count = 0

    for feed_url in FEED_URLS:
        if sent_count >= MAX_POSTS_PER_RUN:
            break

        print(f"Checking feed: {feed_url}")
        try:
            resp = requests.get(feed_url, headers=HEADERS, timeout=20)
            resp.raise_for_status()
            feed = feedparser.parse(resp.text)
            print(f"Found {len(feed.entries)} entries")
        except Exception as e:
            print(f"Feed error ({feed_url}): {e}")
            continue

        for entry in feed.entries:
            if sent_count >= MAX_POSTS_PER_RUN:
                break

            post_url = entry.get("link", "").strip()
            title = entry.get("title", "").strip()
            summary = entry.get("summary", "")

            if not post_url or post_url in posted_set:
                continue

            category = detect_category(title, summary)
            if not category:
                continue

            try:
                udemy_url, image_url = extract_course_details(post_url)
                if not udemy_url:
                    print(f"Skipping (no Udemy coupon link): {title}")
                    posted.append(post_url)
                    posted_set.add(post_url)
                    continue

                slug = get_udemy_slug(udemy_url)
                if slug in posted_set:
                    posted.append(post_url)
                    posted_set.add(post_url)
                    continue

                send_to_telegram(title, udemy_url, category, image_url)
                print(f"[{category.upper()}] Posted: {title}")

                posted.extend([post_url, slug])
                posted_set.update([post_url, slug])
                sent_count += 1
                time.sleep(3)
            except Exception as e:
                print(f"Error on '{title}': {e}")

    save_posted(posted)
    print(f"Run finished. Total posted: {sent_count}")


if __name__ == "__main__":
    main()

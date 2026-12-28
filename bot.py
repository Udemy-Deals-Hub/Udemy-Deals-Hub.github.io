import html
import json
import os
import re
import time
import feedparser
import requests
from bs4 import BeautifulSoup

BOT_TOKEN = os.environ["BOT_TOKEN"]

# Source RSS Feeds (අවශ්‍ය නම් තව coupon sites වල RSS links මෙතනට එකතු කරන්න)
FEED_URLS = [
    "https://coursevania.com/feed/",
]

POSTED_FILE = "posted.json"
MAX_POSTS_PER_CHANNEL = 3  # එක run එකකදී එක චැනල් එකකට උපරිම පෝස්ට් 3යි

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/128.0.0.0 Safari/537.36"
    )
}

# චැනල් 3 සහ ඒවාට අදාළ Keywords
CHANNELS = {
    "tech": {
        "chat_id": os.environ.get("CHANNEL_TECH", "").strip(),
        "tag": "#Tech #Coding #AI",
        "keywords": [
            "python", "javascript", "java", "react", "web", "coding", "programming",
            "ai", "chatgpt", "llm", "machine learning", "data science", "sql", "linux",
            "cyber", "hacking", "aws", "azure", "docker", "flutter", "rust", "c++",
            "c#", "node", "devops", "html", "css", "android", "ios", "git", "api"
        ],
    },
    "design": {
        "chat_id": os.environ.get("CHANNEL_DESIGN", "").strip(),
        "tag": "#Design #Creative",
        "keywords": [
            "photoshop", "illustrator", "figma", "ui/ux", "ui ux", "graphic",
            "video editing", "premiere", "after effects", "blender", "3d", "canva",
            "animation", "capcut", "photography", "logo", "design", "davinci",
            "autocad", "indesign", "lightroom", "drawing"
        ],
    },
    "business": {
        "chat_id": os.environ.get("CHANNEL_BUSINESS", "").strip(),
        "tag": "#Business #Marketing",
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
    for cat_name, config in CHANNELS.items():
        if not config["chat_id"]:
            continue
        if any(kw in text for kw in config["keywords"]):
            return cat_name
    return None


def get_udemy_slug(udemy_url):
    match = re.search(r"udemy\.com/course/([^/?#]+)", udemy_url)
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
        r"https?://(?:www\.)?udemy\.com/course/[^\s\"'<>]+couponCode=[^\s\"'<>]+"
    )
    match = udemy_pattern.search(resp.text)
    if match:
        return html.unescape(match.group(0)), image_url

    for a in soup.find_all("a", href=True):
        href = a["href"]
        if any(k in href.lower() for k in ("/out/", "/go/", "coupon", "udemy.com/course")):
            try:
                r = requests.get(href, headers=HEADERS, allow_redirects=True, timeout=15)
                if "udemy.com/course/" in r.url and "couponCode=" in r.url:
                    return r.url, image_url
                nested = udemy_pattern.search(r.text)
                if nested:
                    return html.unescape(nested.group(0)), image_url
            except requests.RequestException:
                continue

    return None, image_url


def send_to_telegram(chat_id, title, udemy_url, tags, image_url=None):
    safe_title = html.escape(title)
    caption = (
        f"🎓 <b>{safe_title}</b>\n\n"
        f"💰 <b>Price:</b> FREE (100% Off Coupon)\n"
        f"⏳ <i>Limited time / enrollments — grab it fast!</i>\n\n"
        f"{tags}"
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
                "chat_id": chat_id,
                "photo": image_url,
                "caption": caption,
                "parse_mode": "HTML",
                "reply_markup": reply_markup,
            },
            timeout=20,
        )
        if r.ok:
            return True

    r = requests.post(
        f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
        json={
            "chat_id": chat_id,
            "text": caption,
            "parse_mode": "HTML",
            "reply_markup": reply_markup,
            "disable_web_page_preview": False,
        },
        timeout=20,
    )
    r.raise_for_status()
    return True


def main():
    posted = load_posted()
    posted_set = set(posted)
    sent_per_channel = {cat: 0 for cat in CHANNELS}

    for feed_url in FEED_URLS:
        print(f"Checking feed: {feed_url}")
        try:
            resp = requests.get(feed_url, headers=HEADERS, timeout=20)
            resp.raise_for_status()
            feed = feedparser.parse(resp.text)
        except Exception as e:
            print(f"Feed error ({feed_url}): {e}")
            continue

        for entry in feed.entries:
            post_url = entry.get("link", "").strip()
            title = entry.get("title", "").strip()
            summary = entry.get("summary", "")

            if not post_url or post_url in posted_set:
                continue

            category = detect_category(title, summary)
            if not category:
                continue

            if sent_per_channel[category] >= MAX_POSTS_PER_CHANNEL:
                continue

            try:
                udemy_url, image_url = extract_course_details(post_url)
                if not udemy_url:
                    posted.append(post_url)
                    posted_set.add(post_url)
                    continue

                slug = get_udemy_slug(udemy_url)
                if slug in posted_set:
                    posted.append(post_url)
                    posted_set.add(post_url)
                    continue

                cfg = CHANNELS[category]
                send_to_telegram(cfg["chat_id"], title, udemy_url, cfg["tag"], image_url)
                print(f"[{category.upper()}] Posted: {title}")

                posted.extend([post_url, slug])
                posted_set.update([post_url, slug])
                sent_per_channel[category] += 1
                time.sleep(3)
            except Exception as e:
                print(f"Error on '{title}': {e}")

    save_posted(posted)
    print("Run finished:", sent_per_channel)


if __name__ == "__main__":
    main()

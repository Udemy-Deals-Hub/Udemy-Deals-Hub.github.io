import html
import json
import os
import re
import time
from urllib.parse import unquote, urljoin
from bs4 import BeautifulSoup
from curl_cffi import requests as cffi_requests
import requests

BOT_TOKEN = os.environ["BOT_TOKEN"].strip()
CHANNEL_ID = os.environ["CHANNEL_ID"].strip()

POSTED_FILE = "posted.json"
MAX_POSTS_PER_RUN = 5
TIMEOUT = 15

CATEGORIES = {
    "tech": {
        "label": "💻 Tech, Coding & AI",
        "tags": "#Tech #Coding #AI #FreeUdemy",
        "keywords": [
            "python", "javascript", "java", "react", "web", "coding", "programming",
            "ai", "chatgpt", "llm", "machine learning", "data science", "sql", "linux",
            "cyber", "hacking", "aws", "azure", "docker", "flutter", "rust", "c++",
            "c#", "node", "devops", "html", "css", "android", "ios", "git", "api",
            "software", "developer", "cloud", "network", "database", "angular", "vue"
        ],
    },
    "design": {
        "label": "🎨 Design & Creative",
        "tags": "#Design #Creative #FreeUdemy",
        "keywords": [
            "photoshop", "illustrator", "figma", "ui/ux", "ui ux", "graphic",
            "video editing", "premiere", "after effects", "blender", "3d", "canva",
            "animation", "capcut", "photography", "logo", "design", "davinci",
            "autocad", "indesign", "lightroom", "drawing", "adobe"
        ],
    },
    "business": {
        "label": "📈 Business & Marketing",
        "tags": "#Business #Marketing #FreeUdemy",
        "keywords": [
            "marketing", "seo", "excel", "business", "freelance", "shopify",
            "dropshipping", "copywriting", "sales", "finance", "accounting",
            "management", "facebook ads", "google ads", "social media", "power bi",
            "ecommerce", "e-commerce", "entrepreneur", "leadership", "trading", "hr",
            "project management", "scrum", "agile", "investing"
        ],
    },
}

UDEMY_RE = re.compile(
    r"https?://(?:www\.)?udemy\.com/course/([a-zA-Z0-9_-]+)/?\?[^\"'\s<>]*?couponCode=([a-zA-Z0-9_.-]+)",
    re.IGNORECASE,
)


def log(msg):
    print(msg, flush=True)


def fetch(url, allow_redirects=True):
    return cffi_requests.get(
        url,
        impersonate="chrome124",
        timeout=TIMEOUT,
        allow_redirects=allow_redirects,
    )


def load_posted():
    if not os.path.exists(POSTED_FILE):
        return []
    with open(POSTED_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_posted(posted_list):
    with open(POSTED_FILE, "w", encoding="utf-8") as f:
        json.dump(posted_list[-1000:], f, indent=2)


def detect_category(title, extra=""):
    text = f"{title} {extra}".lower()
    for cat_key, cfg in CATEGORIES.items():
        if any(re.search(rf"(?<!\w){re.escape(kw)}(?!\w)", text) for kw in cfg["keywords"]):
            return cat_key
    return None


def extract_clean_udemy_url(raw_text):
    """Affiliate/redirect wrappers අයින් කරලා පිරිසිදු Udemy coupon link එක හදනවා."""
    if not raw_text:
        return None, None
    text = html.unescape(raw_text)
    for candidate in (text, unquote(text), unquote(unquote(text))):
        match = UDEMY_RE.search(candidate)
        if match:
            slug, code = match.group(1), match.group(2)
            return f"https://www.udemy.com/course/{slug}/?couponCode={code}", slug.lower()
    return None, None


# ---------------------------------------------------------
# SOURCE 1: Real.Discount Direct JSON API (වේගවත්ම ක්‍රමය)
# ---------------------------------------------------------
def scrape_real_discount():
    courses = []
    api_url = (
        "https://www.real.discount/api-web/all-courses/"
        "?store=Udemy&page=1&per_page=25&orderby=date&free=1&language=English"
    )
    log("[Source 1] Fetching Real.Discount JSON API...")
    try:
        r = fetch(api_url)
        if r.status_code != 200:
            log(f" -> Failed (HTTP {r.status_code})")
            return courses
        data = r.json()
        items = data.get("results", [])
        log(f" -> Found {len(items)} items")

        for item in items:
            if item.get("sale_price", 1) != 0:
                continue
            title = (item.get("name") or "").strip()
            raw_url = item.get("url") or ""
            udemy_url, slug = extract_clean_udemy_url(raw_url)
            if not udemy_url or not title:
                continue
            courses.append({
                "title": title,
                "udemy_url": udemy_url,
                "slug": slug,
                "image": item.get("image"),
                "extra": f"{item.get('category', '')} {item.get('subcategory', '')}",
            })
    except Exception as e:
        log(f" -> Error: {e}")
    return courses


# ---------------------------------------------------------
# SOURCE 2: DiscUdemy Direct HTML Scraper
# ---------------------------------------------------------
def scrape_discudemy():
    courses = []
    list_url = "https://www.discudemy.com/all"
    log("[Source 2] Scraping DiscUdemy HTML...")
    try:
        r = fetch(list_url)
        if r.status_code != 200:
            log(f" -> Failed (HTTP {r.status_code})")
            return courses
        soup = BeautifulSoup(r.text, "html.parser")
        cards = soup.select("section.card")[:12]
        log(f" -> Found {len(cards)} cards")

        for card in cards:
            link_tag = card.select_one("a.card-header")
            if not link_tag or not link_tag.get("href"):
                continue
            title = link_tag.get_text(strip=True)
            href = link_tag["href"].rstrip("/")
            page_slug = href.split("/")[-1]

            img_tag = card.select_one("amp-img, img")
            image = img_tag.get("src") if img_tag else None

            try:
                go_resp = fetch(f"https://www.discudemy.com/go/{page_slug}")
                udemy_url, slug = extract_clean_udemy_url(go_resp.text)
                if udemy_url:
                    courses.append({
                        "title": title,
                        "udemy_url": udemy_url,
                        "slug": slug,
                        "image": image,
                        "extra": "",
                    })
            except Exception:
                continue
    except Exception as e:
        log(f" -> Error: {e}")
    return courses


# ---------------------------------------------------------
# SOURCE 3: UdemyFreebies Direct HTML Scraper
# ---------------------------------------------------------
def scrape_udemyfreebies():
    courses = []
    list_url = "https://www.udemyfreebies.com/free-udemy-courses"
    log("[Source 3] Scraping UdemyFreebies HTML...")
    try:
        r = fetch(list_url)
        if r.status_code != 200:
            log(f" -> Failed (HTTP {r.status_code})")
            return courses
        soup = BeautifulSoup(r.text, "html.parser")
        cards = soup.select(".theme-block")[:12]
        log(f" -> Found {len(cards)} cards")

        for card in cards:
            link_tag = card.select_one("h4 a, a.theme-img")
            if not link_tag or not link_tag.get("href"):
                continue
            title_tag = card.select_one("h4")
            title = title_tag.get_text(strip=True) if title_tag else link_tag.get_text(strip=True)
            detail_url = urljoin(list_url, link_tag["href"])

            img_tag = card.select_one("img")
            image = img_tag.get("src") if img_tag else None

            try:
                detail_resp = fetch(detail_url)
                udemy_url, slug = extract_clean_udemy_url(detail_resp.text)
                if not udemy_url:
                    detail_soup = BeautifulSoup(detail_resp.text, "html.parser")
                    out_link = detail_soup.select_one("a[href*='/out/']")
                    if out_link:
                        out_resp = fetch(urljoin(detail_url, out_link["href"]))
                        udemy_url, slug = extract_clean_udemy_url(out_resp.url)
                if udemy_url:
                    courses.append({
                        "title": title,
                        "udemy_url": udemy_url,
                        "slug": slug,
                        "image": image,
                        "extra": "",
                    })
            except Exception:
                continue
    except Exception as e:
        log(f" -> Error: {e}")
    return courses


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
            timeout=15,
        )
        if r.ok:
            return True
        log(f" -> sendPhoto failed ({r.status_code}), falling back to sendMessage")

    r = requests.post(
        f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
        json={
            "chat_id": CHANNEL_ID,
            "text": caption,
            "parse_mode": "HTML",
            "reply_markup": reply_markup,
            "disable_web_page_preview": False,
        },
        timeout=15,
    )
    if not r.ok:
        raise RuntimeError(f"Telegram API error ({r.status_code}): {r.text}")
    return True


def main():
    posted = load_posted()
    posted_set = set(posted)
    sent_count = 0

    scrapers = [scrape_real_discount, scrape_discudemy, scrape_udemyfreebies]

    for scraper in scrapers:
        if sent_count >= MAX_POSTS_PER_RUN:
            break

        courses = scraper()
        for c in courses:
            if sent_count >= MAX_POSTS_PER_RUN:
                break

            if c["slug"] in posted_set:
                continue

            category = detect_category(c["title"], c.get("extra", ""))
            if not category:
                continue

            try:
                send_to_telegram(c["title"], c["udemy_url"], category, c.get("image"))
                log(f" -> POSTED [{category.upper()}]: {c['title']}")
                posted.append(c["slug"])
                posted_set.add(c["slug"])
                sent_count += 1
                time.sleep(2)
            except Exception as e:
                log(f" -> Telegram Error on '{c['title']}': {e}")

    save_posted(posted)
    log(f"Run finished. Total posted: {sent_count}")


if __name__ == "__main__":
    main()

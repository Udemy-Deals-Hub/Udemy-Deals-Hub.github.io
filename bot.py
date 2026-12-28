import base64
import html
import json
import os
import re
import time
from urllib.parse import parse_qs, quote, unquote, urljoin, urlparse
from bs4 import BeautifulSoup
from curl_cffi import requests as cffi_requests
import requests

# =========================================================
# CONFIGURATION
# =========================================================
BOT_TOKEN = os.environ["BOT_TOKEN"].strip()
CHANNEL_ID = os.environ["CHANNEL_ID"].strip()

BRAND_NAME = "Udemy Deals Hub"  # පෝස්ට් එකේ යටින් පේන Brand නම
POSTED_FILE = "posted.json"
MAX_POSTS_PER_RUN = 10          # එක run එකකදී යවන උපරිම පෝස්ට් ගණන
MAX_ITEMS_PER_SOURCE = 15       # එක සයිට් එකකින් check කරන අලුත්ම කෝස් ගණන
TIMEOUT = 12

UDEMY_RE = re.compile(
    r"https?://(?:www\.)?udemy\.com/course/([a-zA-Z0-9_-]+)/?\?[^\"'\s<>]{0,300}?couponCode=([a-zA-Z0-9_.-]+)",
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
        json.dump(posted_list[-2000:], f, indent=2)


def clean_text(raw_text):
    text = BeautifulSoup(raw_text or "", "html.parser").get_text(" ", strip=True)
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def clean_description(raw_desc, title=""):
    text = clean_text(raw_desc)
    # WordPress excerpts වල අගට එන [...] / Read More කෑලි අයින් කරනවා
    text = re.sub(r"\s*(\[\u2026\]|\[\.\.\.\]|\u2026|read more|continue reading)\s*$", "", text, flags=re.IGNORECASE).strip()
    # Description එක title එකම ආයෙත් repeat වෙලා නම් අයින් කරනවා
    if title and text.lower() == title.lower():
        return ""
    if len(text) < 20:
        return ""
    return text


def trim_text(text, limit=150):
    text = re.sub(r"\s+", " ", (text or "")).strip()
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0].rstrip(".,;:- ") + "..."


def try_decode_base64(val):
    try:
        padded = val + "=" * (-len(val) % 4)
        return base64.b64decode(padded).decode("utf-8", errors="ignore")
    except Exception:
        return ""


def extract_clean_udemy_url(raw_text):
    """Affiliate/redirect wrappers අයින් කරලා පිරිසිදු Udemy coupon link එක ගන්නවා."""
    if not raw_text:
        return None, None
    text = html.unescape(raw_text)
    for candidate in (text, unquote(text), unquote(unquote(text))):
        match = UDEMY_RE.search(candidate)
        if match:
            slug, code = match.group(1), match.group(2)
            return f"https://www.udemy.com/course/{slug}/?couponCode={code}", slug.lower()
    return None, None


def extract_from_detail_page(post_url, fallback_image=None, fallback_desc="", title=""):
    """කෝස් පිටුවට ගිහින් Udemy coupon link, thumbnail සහ description එක ගන්නවා."""
    resp = fetch(post_url)
    if resp.status_code != 200:
        return None, None, fallback_image, fallback_desc

    soup = BeautifulSoup(resp.text, "html.parser")

    image_url = fallback_image
    if not image_url:
        og_image = soup.find("meta", property="og:image")
        if og_image and og_image.get("content"):
            image_url = og_image["content"]

    desc = fallback_desc
    if not desc:
        meta_desc = (
            soup.find("meta", property="og:description")
            or soup.find("meta", attrs={"name": "description"})
        )
        if meta_desc and meta_desc.get("content"):
            desc = clean_description(meta_desc["content"], title)

    # 1. කෙලින්ම HTML ඇතුළේ Udemy coupon link එක තියෙනවාද බලන්න
    udemy_url, slug = extract_clean_udemy_url(resp.text)
    if udemy_url:
        return udemy_url, slug, image_url, desc

    # 2. Enroll / Get Coupon / out.php redirect බටන් ටික පරීක්ෂා කරන්න
    post_host = urlparse(post_url).netloc.lower()
    candidates = []
    seen = set()

    for a in soup.find_all("a", href=True):
        href = urljoin(post_url, a["href"].strip())
        if href in seen or not href.startswith("http"):
            continue

        lower_href = href.lower()
        btn_text = a.get_text(" ", strip=True).lower()
        classes = " ".join(a.get("class") or []).lower()

        # CouponScorpion වගේ out.php?go=base64 ලින්ක්ස් decode කරලා බලන්න
        qs = parse_qs(urlparse(href).query)
        for param_key in ("go", "url", "u", "murl", "link"):
            for val in qs.get(param_key, []):
                u, s = extract_clean_udemy_url(val)
                if not u:
                    u, s = extract_clean_udemy_url(try_decode_base64(val))
                if u:
                    return u, s, image_url, desc

        is_coupon_btn = (
            "btn_offer_block" in classes
            or any(p in lower_href for p in ("out.php", "/out/", "/go/", "udemy.com/course", "linksynergy", "enroll"))
            or (
                urlparse(href).netloc.lower() != post_host
                and any(w in btn_text for w in ("get coupon", "enroll", "redeem", "take course", "go to course"))
            )
        )

        if is_coupon_btn:
            seen.add(href)
            candidates.append(href)

    # උපරිම redirect ලින්ක්ස් 3ක් විතරක් follow කරන්න (timeout වීම වළක්වන්න)
    for href in candidates[:3]:
        try:
            r = fetch(href, allow_redirects=True)
            u, s = extract_clean_udemy_url(r.url)
            if not u:
                u, s = extract_clean_udemy_url(r.text)
            if u:
                return u, s, image_url, desc
        except Exception:
            continue

    return None, None, image_url, desc


# =========================================================
# WORDPRESS SCRAPER: StudyBullet & CouponScorpion
# =========================================================
def scrape_wp_site(site_name, base_url, posted_set):
    courses = []
    base_url = base_url.rstrip("/")
    log(f"[{site_name}] Fetching posts...")

    # 1. මුලින් WordPress REST API එකෙන් ගන්න උත්සාහ කරනවා
    api_url = f"{base_url}/wp-json/wp/v2/posts?per_page={MAX_ITEMS_PER_SOURCE}&_embed"
    try:
        r = fetch(api_url)
        if r.status_code == 200 and r.text.strip().startswith("["):
            posts = r.json()
            log(f" -> WP API returned {len(posts)} posts")
            for post in posts:
                post_url = (post.get("link") or "").strip()
                if not post_url or post_url in posted_set:
                    continue

                title = clean_text(post.get("title", {}).get("rendered", ""))
                if not title:
                    continue

                desc = clean_description(post.get("excerpt", {}).get("rendered", ""), title)

                image_url = None
                media = post.get("_embedded", {}).get("wp:featuredmedia")
                if isinstance(media, list) and media and isinstance(media[0], dict):
                    image_url = media[0].get("source_url")

                content_html = post.get("content", {}).get("rendered", "")
                udemy_url, slug = extract_clean_udemy_url(content_html)

                if not udemy_url:
                    try:
                        udemy_url, slug, image_url, desc = extract_from_detail_page(
                            post_url, image_url, desc, title
                        )
                    except Exception:
                        continue

                if udemy_url and slug not in posted_set:
                    courses.append({
                        "title": title,
                        "desc": desc,
                        "udemy_url": udemy_url,
                        "slug": slug,
                        "post_url": post_url,
                        "image": image_url,
                        "source": site_name,
                    })
            return courses
        else:
            log(f" -> WP API returned HTTP {r.status_code}, switching to HTML...")
    except Exception as e:
        log(f" -> WP API error ({e}), switching to HTML...")

    # 2. WP API වැඩ නැත්නම් කෙලින්ම Homepage HTML scrape කරනවා
    try:
        r = fetch(base_url + "/")
        if r.status_code != 200:
            log(f" -> HTML failed (HTTP {r.status_code})")
            return courses

        soup = BeautifulSoup(r.text, "html.parser")
        seen_links = set()
        post_links = []

        for a in soup.select("article h2 a, article h3 a, h2.entry-title a, h3 a, .entry-title a"):
            href = urljoin(base_url + "/", a.get("href", "").strip())
            title = clean_text(a.get_text(" ", strip=True))
            if (
                not href
                or not title
                or len(title) < 8
                or href in seen_links
                or href in posted_set
                or urlparse(href).netloc != urlparse(base_url).netloc
                or any(skip in href.lower() for skip in ("/category/", "/tag/", "/author/", "/page/", "#"))
            ):
                continue
            seen_links.add(href)
            post_links.append((title, href))
            if len(post_links) >= MAX_ITEMS_PER_SOURCE:
                break

        log(f" -> HTML found {len(post_links)} candidate links")
        for title, post_url in post_links:
            try:
                udemy_url, slug, image_url, desc = extract_from_detail_page(post_url, title=title)
                if udemy_url and slug not in posted_set:
                    courses.append({
                        "title": title,
                        "desc": desc,
                        "udemy_url": udemy_url,
                        "slug": slug,
                        "post_url": post_url,
                        "image": image_url,
                        "source": site_name,
                    })
            except Exception:
                continue
    except Exception as e:
        log(f" -> HTML error: {e}")

    return courses


# =========================================================
# REAL.DISCOUNT SCRAPER (CDN API + HTML Fallback)
# =========================================================
def scrape_real_discount(posted_set):
    courses = []
    log("[Real.Discount] Fetching courses...")

    api_urls = [
        f"https://cdn.real.discount/api/courses?page=1&limit={MAX_ITEMS_PER_SOURCE}&sortBy=sale_start",
        f"https://www.real.discount/api-web/all-courses/?store=Udemy&page=1&per_page={MAX_ITEMS_PER_SOURCE}&orderby=date&free=1",
    ]
    for api_url in api_urls:
        try:
            r = fetch(api_url)
            if r.status_code != 200:
                continue
            data = r.json()
            items = data.get("items") or data.get("results") or (data if isinstance(data, list) else [])
            if not items:
                continue
            log(f" -> API returned {len(items)} items")
            for item in items:
                if not isinstance(item, dict):
                    continue
                if item.get("sale_price", 0) not in (0, 0.0, "0", None):
                    continue
                title = clean_text(item.get("name") or item.get("title") or "")
                raw_url = item.get("url") or item.get("course_url") or ""
                udemy_url, slug = extract_clean_udemy_url(raw_url)
                if not udemy_url or not title or slug in posted_set:
                    continue

                raw_desc = (
                    item.get("shoer_description")
                    or item.get("short_description")
                    or item.get("description")
                    or ""
                )
                desc = clean_description(raw_desc, title)

                courses.append({
                    "title": title,
                    "desc": desc,
                    "udemy_url": udemy_url,
                    "slug": slug,
                    "post_url": raw_url,
                    "image": item.get("image"),
                    "source": "Real.Discount",
                })
            if courses:
                return courses
        except Exception:
            continue

    log(" -> API unavailable, trying HTML...")
    for page_url in ("https://www.real.discount/udemy-coupon-code/", "https://www.real.discount/"):
        try:
            r = fetch(page_url)
            if r.status_code != 200:
                log(f" -> HTML ({page_url}) HTTP {r.status_code}")
                continue

            soup = BeautifulSoup(r.text, "html.parser")
            seen_offers = set()
            offer_links = []

            for a in soup.select("a[href*='/offer/']"):
                href = urljoin(page_url, a["href"].strip())
                if href in seen_offers or href in posted_set:
                    continue
                title = clean_text(a.get("title") or a.get_text(" ", strip=True))
                if not title or len(title) < 6:
                    h = a.find(["h2", "h3", "h4", "h5"])
                    title = clean_text(h.get_text(" ", strip=True)) if h else ""
                if not title:
                    continue
                seen_offers.add(href)
                offer_links.append((title, href))
                if len(offer_links) >= MAX_ITEMS_PER_SOURCE:
                    break

            log(f" -> HTML found {len(offer_links)} offers")
            for title, offer_url in offer_links:
                try:
                    udemy_url, slug, image_url, desc = extract_from_detail_page(offer_url, title=title)
                    if udemy_url and slug not in posted_set:
                        courses.append({
                            "title": title,
                            "desc": desc,
                            "udemy_url": udemy_url,
                            "slug": slug,
                            "post_url": offer_url,
                            "image": image_url,
                            "source": "Real.Discount",
                        })
                except Exception:
                    continue

            if courses:
                break
        except Exception as e:
            log(f" -> HTML error: {e}")

    return courses


# =========================================================
# TELEGRAM POST DESIGN & DELIVERY
# =========================================================
def send_to_telegram(title, udemy_url, image_url=None, description=""):
    safe_title = html.escape(trim_text(title, 140))

    # Udemy link එකෙන් කූපන් කෝඩ් එක auto extract කරගන්නවා
    qs = parse_qs(urlparse(udemy_url).query)
    coupon_code = next((v[0] for k, v in qs.items() if k.lower() == "couponcode" and v), "")

    # Description එකක් තියෙනවා නම් ඒක quote card එකට දානවා; නැත්නම් clean fallback එකක්
    clean_desc = trim_text(description, 155)
    if clean_desc:
        quote_box = f"<blockquote>{html.escape(clean_desc)}</blockquote>"
    else:
        quote_box = (
            "<blockquote>✅ 100% Off Verified Coupon  •  "
            "Lifetime Access  •  Certificate Included</blockquote>"
        )

    coupon_line = (
        f"🏷 <b>Coupon:</b> <code>{html.escape(coupon_code)}</code> <i>(tap to copy)</i>\n"
        if coupon_code
        else ""
    )

    channel_link = f"https://t.me/{CHANNEL_ID.lstrip('@')}" if CHANNEL_ID.startswith("@") else ""
    footer = (
        f'<i>via</i> <a href="{channel_link}"><b>{html.escape(BRAND_NAME)}</b></a>'
        if channel_link
        else f"<i>via</i> <b>{html.escape(BRAND_NAME)}</b>"
    )

    caption = (
        f"⚡ <b>FREE UDEMY DEAL</b>  •  <code>100% OFF</code>\n\n"
        f"<b>{safe_title}</b>\n\n"
        f"{quote_box}\n\n"
        f"{coupon_line}"
        f"⏳ <b>Status:</b> Limited Enrollments\n\n"
        f"{footer}"
    )

    # Interactive 2-Row Button Layout
    buttons = [
        [{"text": "🚀 Claim Free Course", "url": udemy_url}]
    ]
    if channel_link:
        share_text = f"⚡ Free Udemy Course: {trim_text(title, 80)}\nGrab it before the coupon expires!"
        share_url = f"https://t.me/share/url?url={quote(channel_link)}&text={quote(share_text)}"
        buttons.append([
            {"text": "📤 Share Deal", "url": share_url},
            {"text": "🔔 More Free Deals", "url": channel_link},
        ])

    reply_markup = {"inline_keyboard": buttons}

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
            "disable_web_page_preview": True,
        },
        timeout=15,
    )
    if not r.ok:
        raise RuntimeError(f"Telegram API error ({r.status_code}): {r.text}")
    return True


# =========================================================
# MAIN RUNNER
# =========================================================
def main():
    posted = load_posted()
    posted_set = set(posted)
    sent_count = 0

    sources = [
        lambda: scrape_wp_site("StudyBullet", "https://studybullet.com", posted_set),
        lambda: scrape_wp_site("CouponScorpion", "https://couponscorpion.com", posted_set),
        lambda: scrape_real_discount(posted_set),
    ]

    for get_courses in sources:
        if sent_count >= MAX_POSTS_PER_RUN:
            break

        courses = get_courses()
        for c in courses:
            if sent_count >= MAX_POSTS_PER_RUN:
                break

            if c["slug"] in posted_set:
                continue

            try:
                send_to_telegram(
                    c["title"],
                    c["udemy_url"],
                    c.get("image"),
                    c.get("desc", ""),
                )
                log(f" -> POSTED ({c['source']}): {c['title']}")

                posted.append(c["slug"])
                posted_set.add(c["slug"])
                if c.get("post_url"):
                    posted.append(c["post_url"])
                    posted_set.add(c["post_url"])

                sent_count += 1
                time.sleep(2.5)
            except Exception as e:
                log(f" -> Telegram Error on '{c['title']}': {e}")

    save_posted(posted)
    log(f"Run finished. Total posted: {sent_count}")


if __name__ == "__main__":
    main()

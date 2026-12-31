import base64
from datetime import datetime, timezone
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

# Telegram Admin DM error alerts (optional — GitHub Secret එකෙන් set කරන්න)
ADMIN_CHAT_ID = os.environ.get("ADMIN_CHAT_ID", "").strip()
GITHUB_RUN_URL = os.environ.get("GITHUB_RUN_URL", "").strip()
ADMIN_ALERT_MARKER = "/tmp/.admin_alert_sent"

BRAND_NAME = "Udemy Deals Hub"  # පෝස්ට් එකේ යටින් පේන Brand නම
POSTED_FILE = "posted.json"
MAX_POSTS_PER_RUN = 5           # එක run එකකදී යවන උපරිම පෝස්ට් ගණන (anti-spam)
POST_DELAY_SECONDS = 5          # පෝස්ට් 2ක් අතර පරතරය (තත්පර)
MAX_ITEMS_PER_SOURCE = 15       # එක සයිට් එකකින් check කරන අලුත්ම කෝස් ගණන
MAX_POST_AGE_HOURS = 24         # මේ පැය ගණනට වඩා පරණ කෝස් skip කරනවා (expired chance අඩු කරන්න)
MAX_HASHTAGS = 6                # Telegram SEO hashtag සීමාව (spam නොවෙන්න)
TELEGRAM_CAPTION_LIMIT = 1024   # Telegram sendPhoto caption උපරිම අක්ෂර ගණන
MAX_ALERT_ERRORS = 10           # එක Admin DM alert එකක දාන උපරිම errors ගණන
TIMEOUT = 12

RUN_ERRORS = []

GENERIC_CATEGORY_SLUGS = {
    "uncategorized",
    "100-off-coupons",
    "free-courses",
    "free-udemy-courses",
    "udemy",
    "udemy-coupons",
    "udemy-free-courses",
    "coupons",
    "all-courses",
    "other",
}

TOPIC_HASHTAGS = [
    (r"\bpython\b", "Python"),
    (r"\bjavascript\b", "JavaScript"),
    (r"\btypescript\b", "TypeScript"),
    (r"\breact(?:\.?js)?\b", "React"),
    (r"\bnext\.?js\b", "NextJS"),
    (r"\bnode\.?js\b", "NodeJS"),
    (r"\bdjango\b", "Django"),
    (r"\bflask\b", "Flask"),
    (r"\bflutter\b", "Flutter"),
    (r"\bkotlin\b", "Kotlin"),
    (r"\bswift\b", "Swift"),
    (r"\bphp\b", "PHP"),
    (r"\bcodeigniter\b", "CodeIgniter"),
    (r"\blaravel\b", "Laravel"),
    (r"\bjava\b", "Java"),
    (r"\bc\+\+(?!\w)|\bcpp\b", "Cpp"),
    (r"\bc#(?!\w)|\bcsharp\b", "CSharp"),
    (r"\bgolang\b", "Golang"),
    (r"\brust\b", "Rust"),
    (r"\bhtml5?\b", "HTML"),
    (r"\bcss3?\b", "CSS"),
    (r"\bsql\b|\bmysql\b|\bpostgresql\b", "SQL"),
    (r"\bmongodb\b", "MongoDB"),
    (r"\bgit\b|\bgithub\b", "Git"),
    (r"\blinux\b", "Linux"),
    (r"\baws\b|amazon web services", "AWS"),
    (r"\bazure\b|\baz-?\d{3}\b|\bdp-?\d{3}\b|\bpl-?\d{3}\b", "Azure"),
    (r"\bgcp\b|google cloud|vertex ai", "GoogleCloud"),
    (r"\bdocker\b", "Docker"),
    (r"\bkubernetes\b|\bk8s\b", "Kubernetes"),
    (r"\bdevops\b", "DevOps"),
    (r"\bterraform\b", "Terraform"),
    (r"\bgenerative\s*ai\b|\bgen\s*ai\b", "GenerativeAI"),
    (r"\bchatgpt\b|\bopenai\b", "ChatGPT"),
    (r"\bdeepseek\b", "DeepSeek"),
    (r"\b(?:ai\s+agents?|agentic\s+ai|crewai)\b", "AIAgents"),
    (r"\bai\s+workflow|\bprompt\s+engineering\b", "PromptEngineering"),
    (r"\belevenlabs\b", "ElevenLabs"),
    (r"\bheygen\b", "HeyGen"),
    (r"\bgoogle\s+veo\b|\bveo\s*\d", "GoogleVeo"),
    (r"\bmachine\s+learning\b", "MachineLearning"),
    (r"\bdeep\s+learning\b", "DeepLearning"),
    (r"\bdata\s+science\b", "DataScience"),
    (r"\bdata\s+analys(?:is|t|tics)\b", "DataAnalytics"),
    (r"\bartificial\s+intelligence\b|\bai\b", "AI"),
    (r"\bcyber\s*security\b|\binformation\s+security\b|\bsecops\b", "CyberSecurity"),
    (r"\bethical\s+hacking\b|\bpenetration\s+test", "EthicalHacking"),
    (r"\b(?:cissp|cism|crisc|soc\s*2|iso\s*\/?\s*iec\s*\d+|iso\s*\d{4,5})\b|\bcysa\+?(?!\w)", "InfoSec"),
    (r"\bcomptia\b", "CompTIA"),
    (r"\bexcel\b", "Excel"),
    (r"\bpower\s*bi\b", "PowerBI"),
    (r"\btableau\b", "Tableau"),
    (r"\bgoogle\s+docs\b|\bgoogle\s+sheets\b|\bgoogle\s+workspace\b", "GoogleWorkspace"),
    (r"\bfigma\b", "Figma"),
    (r"\bui\s*\/?\s*ux\b", "UIUX"),
    (r"\bcanva\b", "Canva"),
    (r"\bphotoshop\b", "Photoshop"),
    (r"\bpremiere\s+pro\b|\bfilmora\b|\bvideo\s+edit", "VideoEditing"),
    (r"\bgraphic\s+design\b", "GraphicDesign"),
    (r"\bwhiteboard\b|\banimation\b", "Animation"),
    (r"\bdigital\s+marketing\b|\badvertising\b", "DigitalMarketing"),
    (r"\bseo\b|search engine optimization", "SEO"),
    (r"\bgoogle\s+ads\b|\bgoogle\s+tag\s+manager\b", "GoogleAds"),
    (r"\bsocial\s+media\b", "SocialMedia"),
    (r"\bshopify\b|\bdropshipping\b|\be-?commerce\b", "Ecommerce"),
    (r"\bcapm\b", "CAPM"),
    (r"\bpmp\b", "PMP"),
    (r"\bproject\s+management\b|\bproject\s+governance\b", "ProjectManagement"),
    (r"\bagile\b|\bscrum\b", "Agile"),
    (r"\bcfa\b|\bfinance\b|\baccounting\b|\bfinancial\b", "Finance"),
    (r"\bforex\b|\btrading\b", "Trading"),
    (r"\bproductivity\b|\btimeboxing\b", "Productivity"),
    (r"\bweb\s+dev(?:elopment|eloper)?\b", "WebDevelopment"),
    (r"\bcloud\s+computing\b", "CloudComputing"),
    (r"\bpractice\s+(?:tests?|exams?)\b|\bmock\s+exams?\b|\bquestion\s+bank\b", "PracticeTests"),
    (r"\bcertif(?:ied|ication|icate)\b|\bexam\s+prep\b", "Certification"),
]

UDEMY_RE = re.compile(
    r"https?://(?:www\.)?udemy\.com/course/([a-zA-Z0-9_-]+)/?\?[^\"'\s<>]{0,300}?couponCode=([a-zA-Z0-9_.-]+)",
    re.IGNORECASE,
)

EXPIRED_RE = re.compile(
    r"(?:"
    r"\b(?:coupon|deal|offer|promo)\s+(?:has\s+|is\s+)?(?:expired|ended)\b|"
    r"[\[(]\s*expired\s*[\])]|"
    r"^\s*expired\b|"
    r"\bno\s+longer\s+(?:available|free|valid)\b|"
    r"\bout\s+of\s+stock\b|"
    r"\bsold\s+out\b"
    r")",
    re.IGNORECASE,
)

EXPIRED_TERM_SLUGS = {
    "expired",
    "ended",
    "offer-expired",
    "deal-expired",
    "coupon-expired",
}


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
    text = re.sub(
        r"\s*(\[\u2026\]|\[\.\.\.\]|\u2026|read more|continue reading)\s*$",
        "",
        text,
        flags=re.IGNORECASE,
    ).strip()
    # StudyBullet excerpt වල එන "⏱️ Length..." / "What you will learn..." වගේ අග කොටස් අයින් කරනවා
    m = re.search(
        r"(?:\s*[⏱⏳🕒]\uFE0F?\s*length\b|\s+length\s*:|\s+what you will learn\b|\s+course curriculum\b|\s+requirements\s*:)",
        text,
        flags=re.IGNORECASE,
    )
    if m and m.start() >= 40:
        text = text[:m.start()].rstrip(" .,;:-–—|")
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


def parse_datetime_utc(raw_value):
    """ISO, Real.Discount space-separated, හෝ epoch timestamp UTC datetime බවට හරවනවා."""
    if raw_value in (None, ""):
        return None
    if isinstance(raw_value, (int, float)):
        ts = float(raw_value)
        if ts > 1e12:  # milliseconds
            ts /= 1000.0
        try:
            return datetime.fromtimestamp(ts, tz=timezone.utc)
        except (OSError, OverflowError, ValueError):
            return None

    text = str(raw_value).strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"

    dt = None
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
            try:
                dt = datetime.strptime(text, fmt)
                break
            except ValueError:
                continue

    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def is_post_too_old(raw_date, max_age_hours=MAX_POST_AGE_HOURS):
    dt = parse_datetime_utc(raw_date)
    if dt is None:
        return False
    age_seconds = (datetime.now(timezone.utc) - dt).total_seconds()
    return age_seconds > max_age_hours * 3600


def is_past_expiration(raw_end_date):
    dt = parse_datetime_utc(raw_end_date)
    if dt is None:
        return False
    return dt <= datetime.now(timezone.utc)


def is_marked_expired(*texts):
    return any(EXPIRED_RE.search(str(t)) for t in texts if t)


def is_truthy_flag(val):
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return val != 0
    return str(val or "").strip().lower() in ("1", "true", "yes", "expired")


def is_free_price(val):
    if val in (None, ""):
        return False
    try:
        return float(val) == 0.0
    except (TypeError, ValueError):
        return False


def is_wp_post_expired(post, title="", desc=""):
    status = str(post.get("status") or "").strip().lower()
    if status and status != "publish":
        return True
    if is_marked_expired(title, desc):
        return True

    term_groups = post.get("_embedded", {}).get("wp:term") or []
    for group in term_groups:
        if not isinstance(group, list):
            continue
        for term in group:
            if not isinstance(term, dict):
                continue
            slug = str(term.get("slug") or "").strip().lower()
            name = str(term.get("name") or "").strip().lower()
            if slug in EXPIRED_TERM_SLUGS or name in EXPIRED_TERM_SLUGS:
                return True
    return False


def extract_wp_category(post):
    """WordPress _embedded wp:term වලින් ප්‍රධාන category නම ගන්නවා."""
    term_groups = post.get("_embedded", {}).get("wp:term") or []
    for group in term_groups:
        if not isinstance(group, list):
            continue
        for term in group:
            if not isinstance(term, dict):
                continue
            if term.get("taxonomy") and term.get("taxonomy") != "category":
                continue
            slug = str(term.get("slug") or "").strip().lower()
            name = clean_text(term.get("name") or "")
            if not name or slug in GENERIC_CATEGORY_SLUGS or name.lower() in GENERIC_CATEGORY_SLUGS:
                continue
            if slug in EXPIRED_TERM_SLUGS:
                continue
            return name
    return ""


def format_original_price(val):
    if val in (None, ""):
        return ""
    try:
        price = float(val)
    except (TypeError, ValueError):
        return ""
    if price <= 0:
        return ""
    return f"${price:.2f}"


def to_hashtag(text):
    words = re.findall(r"[A-Za-z0-9]+", str(text or ""))
    if not words:
        return ""
    tag = "".join(w if w.isupper() and len(w) <= 5 else w.capitalize() for w in words)
    tag = tag[:28]
    if not tag or not tag[0].isalpha() or len(tag) < 2:
        return ""
    return tag


def build_hashtags(title, category="", subcategory="", max_tags=MAX_HASHTAGS):
    """Telegram search සහ Google t.me/s/ SEO සඳහා අදාළ hashtags 4-6ක් හදනවා."""
    tags = ["FreeUdemyCourse", "UdemyCoupon"]
    seen = {t.lower() for t in tags}

    search_blob = f"{title} {category} {subcategory}".strip()
    for pattern, tag in TOPIC_HASHTAGS:
        if len(tags) >= max_tags:
            break
        if re.search(pattern, search_blob, re.IGNORECASE):
            key = tag.lower()
            if key not in seen:
                tags.append(tag)
                seen.add(key)

    for raw_cat in (category, subcategory):
        if len(tags) >= max_tags:
            break
        if not raw_cat:
            continue
        cat_slug = re.sub(r"[^a-z0-9]+", "-", raw_cat.lower()).strip("-")
        if cat_slug in GENERIC_CATEGORY_SLUGS:
            continue
        tag = to_hashtag(raw_cat)
        if tag and tag.lower() not in seen:
            tags.append(tag)
            seen.add(tag.lower())

    return " ".join(f"#{t}" for t in tags[:max_tags])


def sanitize_secret(text):
    """Logs සහ Admin DM alerts වල BOT_TOKEN leak වීම වළක්වනවා."""
    msg = str(text or "")
    if BOT_TOKEN:
        msg = msg.replace(BOT_TOKEN, "***")
    return msg


def record_error(msg):
    clean = re.sub(r"\s+", " ", sanitize_secret(msg)).strip()
    if len(clean) > 200:
        clean = clean[:197] + "..."
    RUN_ERRORS.append(clean)


def build_error_alert_html(errors, sent_count=0):
    lines = [f"⚠️ <b>{html.escape(BRAND_NAME)} Bot Alert</b>", ""]
    shown = errors[:MAX_ALERT_ERRORS]
    for i, err in enumerate(shown, 1):
        lines.append(f"{i}. {html.escape(err)}")
    extra = len(errors) - len(shown)
    if extra > 0:
        lines.append(f"<i>...and {extra} more error(s)</i>")
    lines.append("")
    lines.append(f"<i>Posted in this run: {sent_count}</i>")
    if GITHUB_RUN_URL:
        safe_url = html.escape(GITHUB_RUN_URL, quote=True)
        lines.append(f'🔗 <a href="{safe_url}">View GitHub Actions Log</a>')
    msg = "\n".join(lines)
    if len(msg) > 3900:
        msg = msg[:3897] + "..."
    return msg


def send_admin_alert(message_html):
    """Telegram BOT_TOKEN එකෙන්ම Admin ගේ personal DM එකට error alert එක යවනවා."""
    if not ADMIN_CHAT_ID:
        return False
    try:
        r = requests.post(
            f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
            json={
                "chat_id": ADMIN_CHAT_ID,
                "text": message_html,
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            },
            timeout=15,
        )
        if r.ok:
            log(" -> Admin DM alert sent")
            try:
                with open(ADMIN_ALERT_MARKER, "w", encoding="utf-8") as f:
                    f.write("sent\n")
            except OSError:
                pass
            return True
        log(f" -> Admin DM alert failed (HTTP {r.status_code})")
        return False
    except Exception as e:
        log(f" -> Admin DM alert error: {sanitize_secret(e)}")
        return False


def caption_plain_length(html_caption):
    """HTML tags අයින් කරලා unescape කරපු Telegram caption අක්ෂර ගණන."""
    plain = re.sub(r"<[^>]+>", "", html_caption)
    return len(html.unescape(plain))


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

    udemy_url, slug = extract_clean_udemy_url(resp.text)
    if udemy_url:
        return udemy_url, slug, image_url, desc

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

    for href in candidates[:3]:
        try:
            # මුලින් redirect එක follow නොකර Location header එක බලනවා (Udemy Cloudflare hit වෙන්නේ නෑ)
            r = fetch(href, allow_redirects=False)
            location = r.headers.get("location") or r.headers.get("Location")
            if location:
                next_url = urljoin(href, location.strip())
                u, s = extract_clean_udemy_url(next_url)
                if u:
                    return u, s, image_url, desc
                href = next_url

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

    api_url = f"{base_url}/wp-json/wp/v2/posts?per_page={MAX_ITEMS_PER_SOURCE}&_embed"
    api_error = ""
    try:
        r = fetch(api_url)
        if r.status_code == 200 and r.text.strip().startswith("["):
            posts = r.json()
            skipped_old = 0
            skipped_expired = 0
            log(f" -> WP API returned {len(posts)} posts")
            for post in posts:
                post_url = (post.get("link") or "").strip()
                if not post_url or post_url in posted_set:
                    continue

                raw_date = post.get("date_gmt") or post.get("date")
                if is_post_too_old(raw_date):
                    skipped_old += 1
                    continue

                title = clean_text(post.get("title", {}).get("rendered", ""))
                if not title:
                    continue

                desc = clean_description(post.get("excerpt", {}).get("rendered", ""), title)
                if is_wp_post_expired(post, title, desc):
                    skipped_expired += 1
                    continue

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
                    if is_marked_expired(title, desc):
                        skipped_expired += 1
                        continue

                category = extract_wp_category(post)

                if udemy_url and slug not in posted_set:
                    courses.append({
                        "title": title,
                        "desc": desc,
                        "udemy_url": udemy_url,
                        "slug": slug,
                        "post_url": post_url,
                        "image": image_url,
                        "category": category,
                        "source": site_name,
                    })
            if skipped_old or skipped_expired:
                log(f" -> Filtered out: old={skipped_old}, expired={skipped_expired}")
            return courses
        else:
            api_error = f"WP API HTTP {r.status_code}"
            log(f" -> {api_error}, switching to HTML...")
    except Exception as e:
        api_error = f"WP API error: {e}"
        log(f" -> {api_error}, switching to HTML...")

    try:
        r = fetch(base_url + "/")
        if r.status_code != 200:
            err_msg = f"[{site_name}] {api_error} | HTML HTTP {r.status_code}" if api_error else f"[{site_name}] HTML HTTP {r.status_code}"
            log(f" -> HTML failed (HTTP {r.status_code})")
            record_error(err_msg)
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
            if is_marked_expired(title):
                continue
            try:
                udemy_url, slug, image_url, desc = extract_from_detail_page(post_url, title=title)
                if is_marked_expired(title, desc):
                    continue
                if udemy_url and slug not in posted_set:
                    courses.append({
                        "title": title,
                        "desc": desc,
                        "udemy_url": udemy_url,
                        "slug": slug,
                        "post_url": post_url,
                        "image": image_url,
                        "category": "",
                        "source": site_name,
                    })
            except Exception:
                continue
    except Exception as e:
        err_msg = f"[{site_name}] {api_error} | HTML error: {e}" if api_error else f"[{site_name}] HTML error: {e}"
        log(f" -> HTML error: {e}")
        record_error(err_msg)

    return courses


# =========================================================
# REAL.DISCOUNT SCRAPER (CDN API + HTML Fallback)
# =========================================================
def scrape_real_discount(posted_set):
    courses = []
    log("[Real.Discount] Fetching courses...")

    api_urls = [
        f"https://cdn.real.discount/api/courses?page=1&limit={MAX_ITEMS_PER_SOURCE}&sortBy=sale_start&store=Udemy&free=1",
    ]
    api_error = ""
    api_succeeded = False
    for api_url in api_urls:
        try:
            r = fetch(api_url)
            if r.status_code != 200:
                api_error = f"API HTTP {r.status_code}"
                log(f" -> {api_error}")
                continue
            data = r.json()
            items = data.get("items") or data.get("results") or (data if isinstance(data, list) else [])
            if not items:
                api_error = "API returned empty items"
                continue
            api_succeeded = True
            skipped_filtered = 0
            skipped_old = 0
            skipped_expired = 0
            log(f" -> API returned {len(items)} items")
            for item in items:
                if not isinstance(item, dict):
                    continue

                store = str(item.get("store") or "").strip().lower()
                if store and store != "udemy":
                    skipped_filtered += 1
                    continue

                if not is_free_price(item.get("sale_price")):
                    skipped_filtered += 1
                    continue

                if any(is_truthy_flag(item.get(k)) for k in ("isexpired", "is_expired", "expired")):
                    skipped_expired += 1
                    continue

                end_date = (
                    item.get("sale_end")
                    or item.get("expiration")
                    or item.get("expires_at")
                    or item.get("end_date")
                )
                if is_past_expiration(end_date):
                    skipped_expired += 1
                    continue

                remain = next(
                    (
                        item.get(k)
                        for k in ("remain", "remaining", "remaining_uses", "uses_left")
                        if item.get(k) not in (None, "")
                    ),
                    None,
                )
                if remain is not None:
                    try:
                        if float(remain) <= 0:
                            skipped_expired += 1
                            continue
                    except (TypeError, ValueError):
                        pass

                if is_post_too_old(item.get("sale_start")):
                    skipped_old += 1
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
                if is_marked_expired(title, desc):
                    skipped_expired += 1
                    continue

                courses.append({
                    "title": title,
                    "desc": desc,
                    "udemy_url": udemy_url,
                    "slug": slug,
                    "post_url": raw_url,
                    "image": item.get("image"),
                    "category": clean_text(item.get("category") or ""),
                    "subcategory": clean_text(item.get("subcategory") or ""),
                    "original_price": format_original_price(item.get("price")),
                    "language": clean_text(item.get("language") or ""),
                    "source": "Real.Discount",
                })
            if skipped_filtered or skipped_old or skipped_expired:
                log(
                    f" -> Filtered out: non_udemy/paid={skipped_filtered}, "
                    f"old={skipped_old}, expired={skipped_expired}"
                )
            if courses:
                return courses
            # API හරියට 200 return වුණා (ඔක්කොම already posted / filtered), error එකක් නෙවෙයි
            if api_succeeded:
                return courses
        except Exception as e:
            api_error = f"API error: {e}"
            log(f" -> {api_error}")
            continue

    log(" -> API unavailable, trying HTML...")
    html_errors = []
    for page_url in ("https://www.real.discount/udemy-coupon-code/", "https://www.real.discount/"):
        try:
            r = fetch(page_url)
            if r.status_code != 200:
                html_errors.append(f"HTML HTTP {r.status_code}")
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
                if is_marked_expired(title):
                    continue
                try:
                    udemy_url, slug, image_url, desc = extract_from_detail_page(offer_url, title=title)
                    if is_marked_expired(title, desc):
                        continue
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
            html_errors.append(f"HTML error: {e}")
            log(f" -> HTML error: {e}")

    if api_error and not courses:
        detail = f"{api_error} | {'; '.join(html_errors)}" if html_errors else f"{api_error} | HTML returned 0 courses"
        record_error(f"[Real.Discount] {detail}")

    return courses


# =========================================================
# TELEGRAM POST DESIGN & SMART SILENT DELIVERY (SEO-Optimized)
# =========================================================
def build_telegram_caption(
    title,
    udemy_url,
    description="",
    category="",
    subcategory="",
    original_price="",
    language="",
):
    safe_title = html.escape(trim_text(title, 140))

    qs = parse_qs(urlparse(udemy_url).query)
    coupon_code = next((v[0] for k, v in qs.items() if k.lower() == "couponcode" and v), "")

    meta_lines = []
    if category:
        cat_label = f"{category} • {subcategory}" if subcategory and subcategory.lower() != category.lower() else category
        meta_lines.append(f"📚 <b>Category:</b> {html.escape(trim_text(cat_label, 60))}")
    if original_price:
        meta_lines.append(f"💰 <b>Price:</b> <s>{html.escape(original_price)}</s> → <b>FREE</b>")
    if language and language.lower() != "english":
        meta_lines.append(f"🌐 <b>Language:</b> {html.escape(language)}")
    if coupon_code:
        meta_lines.append(f"🏷 <b>Coupon:</b> <code>{html.escape(coupon_code)}</code> <i>(tap to copy)</i>")
    meta_lines.append("⏳ <b>Status:</b> Limited Enrollments")
    meta_block = "\n".join(meta_lines)

    hashtags = build_hashtags(title, category=category, subcategory=subcategory)

    channel_link = f"https://t.me/{CHANNEL_ID.lstrip('@')}" if CHANNEL_ID.startswith("@") else ""
    footer = (
        f'<i>via</i> <a href="{channel_link}"><b>{html.escape(BRAND_NAME)}</b></a>'
        if channel_link
        else f"<i>via</i> <b>{html.escape(BRAND_NAME)}</b>"
    )

    def render(desc_text):
        if desc_text:
            quote_box = f"<blockquote>{html.escape(desc_text)}</blockquote>"
        else:
            quote_box = (
                "<blockquote>✅ 100% Off Free Udemy Coupon  •  "
                "Lifetime Access  •  Certificate Included</blockquote>"
            )
        return (
            f"⚡ <b>FREE UDEMY COURSE</b>  •  <code>100% OFF</code>\n\n"
            f"<b>{safe_title}</b>\n\n"
            f"{quote_box}\n\n"
            f"{meta_block}\n\n"
            f"{hashtags}\n\n"
            f"{footer}"
        )

    desc_limit = 180
    caption = render(trim_text(description, desc_limit))
    while caption_plain_length(caption) > TELEGRAM_CAPTION_LIMIT and desc_limit > 40:
        desc_limit -= 30
        caption = render(trim_text(description, desc_limit))
    if caption_plain_length(caption) > TELEGRAM_CAPTION_LIMIT:
        caption = render("")

    return caption, channel_link


def send_to_telegram(
    title,
    udemy_url,
    image_url=None,
    description="",
    silent=False,
    category="",
    subcategory="",
    original_price="",
    language="",
):
    caption, channel_link = build_telegram_caption(
        title=title,
        udemy_url=udemy_url,
        description=description,
        category=category,
        subcategory=subcategory,
        original_price=original_price,
        language=language,
    )

    buttons = [
        [{"text": "🚀 Claim Free Course", "url": udemy_url}]
    ]
    if channel_link:
        share_text = (
            f"⚡ Free Udemy Course (100% OFF): {trim_text(title, 80)}\n"
            f"Grab this coupon before it expires!"
        )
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
                "disable_notification": silent,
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
            "disable_notification": silent,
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

    try:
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

                is_silent = sent_count > 0  # පළවෙනි පෝස්ට් එක විතරක් සද්දෙත් එක්ක, අනිත් ටික silent

                try:
                    send_to_telegram(
                        c["title"],
                        c["udemy_url"],
                        c.get("image"),
                        c.get("desc", ""),
                        silent=is_silent,
                        category=c.get("category", ""),
                        subcategory=c.get("subcategory", ""),
                        original_price=c.get("original_price", ""),
                        language=c.get("language", ""),
                    )
                    mode = "SILENT" if is_silent else "NOTIFY"
                    log(f" -> POSTED [{mode}] ({c['source']}): {c['title']}")

                    posted.append(c["slug"])
                    posted_set.add(c["slug"])
                    if c.get("post_url"):
                        posted.append(c["post_url"])
                        posted_set.add(c["post_url"])

                    sent_count += 1
                    time.sleep(POST_DELAY_SECONDS)
                except Exception as e:
                    safe_err = sanitize_secret(e)
                    log(f" -> Telegram Error on '{c['title']}': {safe_err}")
                    record_error(f"[Telegram] {trim_text(c['title'], 55)} - {safe_err}")

        save_posted(posted)
        log(f"Run finished. Total posted: {sent_count}")
    except Exception as e:
        record_error(f"[Crash] {type(e).__name__}: {e}")
        raise
    finally:
        if RUN_ERRORS:
            send_admin_alert(build_error_alert_html(RUN_ERRORS, sent_count=sent_count))


if __name__ == "__main__":
    main()

import os
import json
import textwrap
import feedparser
import requests
from datetime import datetime
from google import genai
from PIL import Image, ImageDraw, ImageFont

# ---------------- CONFIG ----------------
HISTORY_FILE = "history.json"
LOGO_FILE = "logo.png"
POSTER_FILE = "poster.png"
WEBSITE_URL = "https://unionoftaxpayers.in/"
LINKEDIN_URL = "https://linkedin.com/company/112680109/"
X_HANDLE = "@IN_TaxPayers"

RSS_FEEDS = [
    "https://news.google.com/rss/search?q=Income+Tax+India+OR+GST+India+OR+CBDT&hl=en-IN&gl=IN&ceid=IN:en",
    "https://news.google.com/rss/search?q=Indian+taxpayers+OR+ITR+filing+India+OR+Budget+2027+tax&hl=en-IN&gl=IN&ceid=IN:en",
    "https://news.google.com/rss/search?q=middle+class+tax+India+OR+TDS+OR+tax+notice+India&hl=en-IN&gl=IN&ceid=IN:en",
]

SOURCE_HANDLES = {
    "livemint": "@livemint",
    "mint": "@livemint",
    "economic times": "@EconomicTimes",
    "times of india": "@timesofindia",
    "business standard": "@bsindia",
    "moneycontrol": "@moneycontrolcom",
    "ndtv": "@ndtvprofit",
    "cnbc": "@CNBCTV18Live",
    "financial express": "@FinancialXpress",
    "hindustan times": "@htTweets",
    "indian express": "@IndianExpress",
    "the hindu": "@the_hindu",
    "business today": "@business_today",
    "india today": "@IndiaToday",
    "dd news": "@DDNewslive",
    "taxmann": "@TaxmannIndia",
    "cleartax": "@cleartax_in",
}

GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
TELEGRAM_BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
TELEGRAM_CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]


# ---------------- HELPERS ----------------
def load_history():
    if os.path.exists(HISTORY_FILE):
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return []


def save_history(history):
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history[-200:], f, indent=2, ensure_ascii=False)


def detect_source_handle(title, source_obj=None):
    source_name = ""
    if source_obj and hasattr(source_obj, "title"):
        source_name = source_obj.title
    elif " - " in title:
        source_name = title.rsplit(" - ", 1)[-1]

    low = source_name.lower()
    for key, handle in SOURCE_HANDLES.items():
        if key in low:
            return source_name.strip(), handle
    return source_name.strip() or "News Desk", ""


def fetch_latest_news(history):
    seen_links = {item.get("link") for item in history if isinstance(item, dict)}
    seen_titles = {item.get("title", "").lower().strip() for item in history if isinstance(item, dict)}

    for url in RSS_FEEDS:
        feed = feedparser.parse(url)
        for entry in feed.entries[:15]:
            title_clean = entry.title.strip()
            if entry.link not in seen_links and title_clean.lower() not in seen_titles:
                source_name, source_handle = detect_source_handle(
                    title_clean, getattr(entry, "source", None)
                )
                return {
                    "title": title_clean,
                    "link": entry.link,
                    "summary": getattr(entry, "summary", ""),
                    "source_name": source_name,
                    "source_handle": source_handle,
                }
    return None


def generate_posts(news):
    client = genai.Client(api_key=GEMINI_API_KEY)
    source_tag_instruction = (
        f"Tag the news source ({news['source_name']}) using {news['source_handle']}."
        if news["source_handle"]
        else f"Mention the news source ({news['source_name']}) naturally."
    )

    prompt = f"""
You are the chief social media strategist for 'Union of Indian Taxpayers' ({X_HANDLE}, {WEBSITE_URL}).
This is a BLUE-TICK X account (NO 280-character limit). Create a high-reach, follower-growth post from this Indian tax/policy news:

Headline: {news['title']}
Summary: {news['summary']}
Source: {news['source_name']} ({news['source_handle']})

Return ONLY a valid JSON object (no markdown fences) with these exact keys:
1. "poster_tag": 2-3 word uppercase badge (e.g., "TAX ALERT", "TAXPAYER VOICE", "GST UPDATE").
2. "poster_headline": Short, punchy graphic headline (max 10 words) highlighting the taxpayer impact.
3. "poster_subtext": 1 crisp supporting line (max 18 words) for the image poster.
4. "x_post": Powerful LONG-FORM X post (140-220 words):
   - Strong opening hook about salaried & middle-class taxpayer burden (use 🇮🇳).
   - Brief context ({source_tag_instruction}).
   - 3 numbered bullet points (1️⃣, 2️⃣, 3️⃣) covering pocket pain, compliance burden, or taxpayer rights.
   - Short punchy closing insight + Repost/Comment CTA.
   - Tag 2-3 relevant handles (pick accurately from: @IncomeTaxIndia, @cbic_india, @FinMinIndia, @nsitharamanoffc, {news['source_handle']}).
   - End with:
     Join the Union. Join the Movement.
     𝕏 {X_HANDLE}
   - 4-5 trending hashtags (#TaxpayerRights #IndianTaxpayers #IncomeTax #GST #MiddleClassIndia).
   - NO external URLs inside "x_post".
5. "x_reply": 3-line FIRST REPLY containing links:
   Join the Union. Stay informed:
   🌐 {WEBSITE_URL}
   💼 {LINKEDIN_URL}
   📰 Source: {news['source_name']}
6. "linkedin_post": Professional LinkedIn post (140-180 words) with short paragraphs, takeaway for taxpayers, question at the end, and 4-5 hashtags.
"""
    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt,
    )
    raw = response.text.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    return json.loads(raw.strip())


def load_font(size, bold=False):
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def create_branded_poster(badge, headline, subtext, source_name):
    W, H = 1200, 675
    bg_color = (11, 25, 48)  # Dark navy UIT theme
    img = Image.new("RGB", (W, H), bg_color)
    draw = ImageDraw.Draw(img)

    # Top tricolour accent strip
    draw.rectangle([0, 0, W // 3, 10], fill=(255, 153, 51))       # Saffron
    draw.rectangle([W // 3, 0, 2 * W // 3, 10], fill=(255, 255, 255))  # White
    draw.rectangle([2 * W // 3, 0, W, 10], fill=(19, 136, 8))     # Green

    # Subtle outer border box
    draw.rectangle([30, 35, W - 30, H - 35], outline=(40, 70, 115), width=2)

    # Paste circular logo if present
    if os.path.exists(LOGO_FILE):
        logo = Image.open(LOGO_FILE).convert("RGBA").resize((110, 110))
        mask = Image.new("L", (110, 110), 0)
        ImageDraw.Draw(mask).ellipse((0, 0, 110, 110), fill=255)
        img.paste(logo, (65, 65), mask)
        brand_x = 195
    else:
        brand_x = 65

    # Brand header
    draw.text((brand_x, 82), "UNION OF INDIAN TAXPAYERS", font=load_font(28, bold=True), fill=(255, 255, 255))
    draw.text((brand_x, 120), f"{X_HANDLE}  •  unionoftaxpayers.in", font=load_font(20), fill=(180, 200, 225))

    # Badge pill
    badge_font = load_font(22, bold=True)
    badge_text = badge.upper()[:22]
    bbox = draw.textbbox((0, 0), badge_text, font=badge_font)
    bw = bbox[2] - bbox[0] + 40
    draw.rounded_rectangle([65, 210, 65 + bw, 256], radius=22, fill=(212, 175, 55))
    draw.text((85, 220), badge_text, font=badge_font, fill=(11, 25, 48))

    # Main Headline
    head_font = load_font(50, bold=True)
    wrapped_head = textwrap.fill(headline, width=32)
    draw.multiline_text((65, 290), wrapped_head, font=head_font, fill=(255, 255, 255), spacing=14)

    # Subtext
    sub_font = load_font(26)
    wrapped_sub = textwrap.fill(subtext, width=62)
    draw.multiline_text((65, 485), wrapped_sub, font=sub_font, fill=(200, 215, 235), spacing=10)

    # Footer bar
    draw.line([65, H - 90, W - 65, H - 90], fill=(45, 75, 120), width=2)
    draw.text((65, H - 72), f"Source: {source_name}", font=load_font(20), fill=(160, 180, 205))
    draw.text((W - 330, H - 72), "Share to raise your voice", font=load_font(20, bold=True), fill=(212, 175, 55))

    img.save(POSTER_FILE)
    return POSTER_FILE


def send_telegram_photo(image_path, caption):
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendPhoto"
    with open(image_path, "rb") as photo:
        r = requests.post(
            url,
            data={"chat_id": TELEGRAM_CHAT_ID, "caption": caption[:1024]},
            files={"photo": photo},
            timeout=30,
        )
    print(f"Telegram Photo Status: {r.status_code}")
    r.raise_for_status()


def send_telegram_text(text):
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": text,
        "disable_web_page_preview": True,
    }
    r = requests.post(url, json=payload, timeout=20)
    print(f"Telegram Text Status: {r.status_code}")
    r.raise_for_status()


# ---------------- MAIN ----------------
def main():
    history = load_history()
    news = fetch_latest_news(history)
    if not news:
        print("No new tax news found right now.")
        return

    print(f"Selected News: {news['title']} | Source: {news['source_name']}")
    content = generate_posts(news)

    poster_path = create_branded_poster(
        content.get("poster_tag", "TAXPAYER ALERT"),
        content.get("poster_headline", news["title"][:65]),
        content.get("poster_subtext", "Stay informed. Know your rights as an Indian taxpayer."),
        news["source_name"],
    )

    send_telegram_photo(poster_path, f"🖼️ POSTER FOR:\n{news['title']}")
    send_telegram_text(f"🐦 X POST (Blue-Tick Copy-Paste):\n\n{content['x_post']}")
    send_telegram_text(f"💬 X FIRST REPLY (Paste Under Tweet):\n\n{content['x_reply']}")
    send_telegram_text(f"💼 LINKEDIN POST:\n\n{content['linkedin_post']}")

    history.append({
        "date": datetime.utcnow().isoformat(),
        "title": news["title"],
        "link": news["link"],
    })
    save_history(history)
    print("Done! Poster and drafts sent to Telegram.")


if __name__ == "__main__":
    main()

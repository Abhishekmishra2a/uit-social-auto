import os
import json
import feedparser
import requests
from datetime import datetime
from google import genai

# ---------------- CONFIG ----------------
HISTORY_FILE = "history.json"
WEBSITE_URL = "https://unionoftaxpayers.in/"
LINKEDIN_URL = "https://linkedin.com/company/112680109/"
X_HANDLE = "@IN_TaxPayers"

RSS_FEEDS = [
    "https://news.google.com/rss/search?q=Income+Tax+India+OR+GST+India+OR+CBDT&hl=en-IN&gl=IN&ceid=IN:en",
    "https://news.google.com/rss/search?q=Indian+taxpayers+OR+ITR+filing+India+OR+Budget+2027+tax&hl=en-IN&gl=IN&ceid=IN:en",
]

# News source name -> Official X handle mapping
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
        json.dump(history[-100:], f, indent=2, ensure_ascii=False)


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
    seen_links = {item["link"] for item in history if isinstance(item, dict)}
    for url in RSS_FEEDS:
        feed = feedparser.parse(url)
        for entry in feed.entries[:10]:
            if entry.link not in seen_links:
                source_name, source_handle = detect_source_handle(
                    entry.title, getattr(entry, "source", None)
                )
                return {
                    "title": entry.title,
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
This is a BLUE-TICK X account (NO 280-character limit). Write a high-reach, follower-growth post based on this Indian tax/policy news:

Headline: {news['title']}
Summary: {news['summary']}
Source: {news['source_name']} ({news['source_handle']})

Return ONLY a valid JSON object (no markdown fences) with these exact keys:
1. "x_post": A crisp, powerful LONG-FORM X post (140-220 words) formatted for maximum readability and reposts:
   - Strong emotional/relatable opening hook about salaried & middle-class taxpayer burden (use 🇮🇳).
   - Brief context referencing the update ({source_tag_instruction}).
   - 3 numbered bullet points using 1️⃣, 2️⃣, 3️⃣ highlighting real pocket pain, compliance burden, or taxpayer rights.
   - Short punchy closing insight (2 lines) contrasting compliance enforcement vs. taxpayer fairness.
   - Engaging Repost/Comment CTA asking taxpayers to make their voice heard.
   - Tag 2-3 relevant official/news handles (pick accurately from: @IncomeTaxIndia, @cbic_india, @FinMinIndia, @nsitharamanoffc, {news['source_handle']}).
   - End with:
     Join the Union. Join the Movement.
     𝕏 {X_HANDLE}
   - Add 4-5 trending, relevant hashtags (e.g. #TaxpayerRights #IndianTaxpayers #IncomeTax #GST #MiddleClassIndia #Budget2027).
   - IMPORTANT: Do NOT put any URLs (http/https) inside "x_post" so X algorithm doesn't reduce reach.

2. "x_reply": A crisp 3-line FIRST REPLY containing the links to paste right under the tweet:
   Join the Union. Stay informed. Be part of the conversation:
   🌐 {WEBSITE_URL}
   💼 {LINKEDIN_URL}
   📰 Source: {news['source_name']}

3. "linkedin_post": A professional, engaging LinkedIn post (140-180 words) with short paragraphs, practical takeaway for salaried/middle-class taxpayers, a discussion question at the end, and 4-5 hashtags.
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


def send_telegram(text):
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": text,
        "disable_web_page_preview": True,
    }
    r = requests.post(url, json=payload, timeout=20)
    print(f"Telegram Status: {r.status_code} | {r.text}")
    r.raise_for_status()


# ---------------- MAIN ----------------
def main():
    history = load_history()
    news = fetch_latest_news(history)
    if not news:
        print("No new tax news found today.")
        return

    print(f"Selected News: {news['title']} | Source: {news['source_name']}")
    content = generate_posts(news)

    # Split into clean copy-paste friendly messages for Telegram
    x_msg = (
        f"📰 NEWS ({news['source_name']}):\n{news['title']}\n\n"
        f"🐦 X POST (Blue-Tick Copy-Paste):\n\n{content['x_post']}"
    )
    reply_msg = f"💬 X FIRST REPLY (Paste Under Tweet):\n\n{content['x_reply']}"
    linkedin_msg = f"💼 LINKEDIN POST:\n\n{content['linkedin_post']}"

    send_telegram(x_msg)
    send_telegram(reply_msg)
    send_telegram(linkedin_msg)

    history.append({
        "date": datetime.utcnow().isoformat(),
        "title": news["title"],
        "link": news["link"],
    })
    save_history(history)
    print("Done! Sent upgraded drafts to Telegram and history updated.")


if __name__ == "__main__":
    main()

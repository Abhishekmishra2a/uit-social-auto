import os
import json
import feedparser
import requests
from datetime import datetime
from google import genai

# ---------------- CONFIG ----------------
HISTORY_FILE = "history.json"
WEBSITE_URL = "https://unionoftaxpayers.in/"
RSS_FEEDS = [
    "https://news.google.com/rss/search?q=Income+Tax+India+OR+GST+India+OR+CBDT&hl=en-IN&gl=IN&ceid=IN:en",
    "https://news.google.com/rss/search?q=Indian+taxpayers+OR+ITR+filing+India&hl=en-IN&gl=IN&ceid=IN:en",
]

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


def fetch_latest_news(history):
    seen_links = {item["link"] for item in history if isinstance(item, dict)}
    for url in RSS_FEEDS:
        feed = feedparser.parse(url)
        for entry in feed.entries[:10]:
            if entry.link not in seen_links:
                return {
                    "title": entry.title,
                    "link": entry.link,
                    "summary": getattr(entry, "summary", ""),
                }
    return None


def generate_posts(news):
    client = genai.Client(api_key=GEMINI_API_KEY)
    prompt = f"""
You are the social media strategist for 'Union of Indian Taxpayers' (@IN_TaxPayers, unionoftaxpayers.in).
Write high-engagement posts based on this Indian tax/policy update:

Headline: {news['title']}
Summary: {news['summary']}

Return ONLY a valid JSON object (no markdown fences) with these exact keys:
1. "x_post": Crisp, relatable X post (max 250 characters). NO external URLs. Start with a strong hook about pocket pain / taxpayer rights, end with a short engaging question + #TaxpayerRights #India.
2. "x_reply": 1-line auto-reply encouraging readers to join at {WEBSITE_URL}.
3. "linkedin_post": A professional, engaging LinkedIn post (120-160 words) with short paragraphs, actionable takeaway for salaried/middle-class taxpayers, a question at the end, and 3-4 hashtags.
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

    print(f"Selected News: {news['title']}")
    content = generate_posts(news)

    msg = (
        f"📰 NEWS:\n{news['title']}\n\n"
        f"🐦 X POST (Copy-Paste):\n{content['x_post']}\n\n"
        f"💬 X REPLY (With Link):\n{content['x_reply']}\n\n"
        f"💼 LINKEDIN POST:\n{content['linkedin_post']}"
    )
    send_telegram(msg)

    history.append({
        "date": datetime.utcnow().isoformat(),
        "title": news["title"],
        "link": news["link"],
    })
    save_history(history)
    print("Done! Sent to Telegram and history updated.")


if __name__ == "__main__":
    main()

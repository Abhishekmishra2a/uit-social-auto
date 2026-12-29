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
X_CLIENT_ID = os.environ["X_CLIENT_ID"]
X_CLIENT_SECRET = os.environ["X_CLIENT_SECRET"]
X_REFRESH_TOKEN = os.environ["X_REFRESH_TOKEN"]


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
Write a high-engagement X (Twitter) post based on this Indian tax/policy update:

Headline: {news['title']}
Summary: {news['summary']}

Return ONLY a valid JSON object (no markdown fences) with these exact keys:
1. "x_post": A crisp, relatable X post (max 250 characters). NO external URLs. Start with a strong hook about pocket pain / taxpayer rights, end with a short engaging question + #TaxpayerRights #India.
2. "x_reply": A 1-line auto-reply encouraging readers to read more and join at {WEBSITE_URL}.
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


def refresh_x_access_token():
    url = "https://api.x.com/2/oauth2/token"
    data = {
        "grant_type": "refresh_token",
        "refresh_token": X_REFRESH_TOKEN,
        "client_id": X_CLIENT_ID,
    }
    r = requests.post(
        url,
        data=data,
        auth=(X_CLIENT_ID, X_CLIENT_SECRET),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        timeout=20,
    )
    if r.status_code != 200:
        raise RuntimeError(f"Token refresh failed ({r.status_code}): {r.text}")
    return r.json()["access_token"]


def post_to_x(access_token, x_text, x_reply):
    url = "https://api.x.com/2/tweets"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
    }
    # Main post
    r1 = requests.post(url, headers=headers, json={"text": x_text}, timeout=20)
    print(f"X Main Post: {r1.status_code} | {r1.text}")
    if r1.status_code not in (200, 201):
        return

    tweet_id = r1.json()["data"]["id"]
    # Auto-reply with website link
    reply_payload = {
        "text": x_reply,
        "reply": {"in_reply_to_tweet_id": tweet_id},
    }
    r2 = requests.post(url, headers=headers, json=reply_payload, timeout=20)
    print(f"X Auto-Reply: {r2.status_code} | {r2.text}")


# ---------------- MAIN ----------------
def main():
    history = load_history()
    news = fetch_latest_news(history)
    if not news:
        print("No new tax news found today.")
        return

    print(f"Selected News: {news['title']}")
    content = generate_posts(news)

    access_token = refresh_x_access_token()
    post_to_x(access_token, content["x_post"], content["x_reply"])

    history.append({
        "date": datetime.utcnow().isoformat(),
        "title": news["title"],
        "link": news["link"],
    })
    save_history(history)
    print("Done! History updated.")


if __name__ == "__main__":
    main()

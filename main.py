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
Summary

import os
import json
import html
import time
from datetime import datetime, timezone, timedelta
import feedparser
import trafilatura
from googlenewsdecoder import gnewsdecoder
from google import genai
from google.genai import types

GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
ai_client = genai.Client(api_key=GEMINI_API_KEY)

# စောင့်ကြည့်လိုသော ခေါင်းစဉ် ၉ ခု (Google News RSS URLs)
GOOGLE_NEWS_FEEDS = [
    ("Cybersecurity", "https://news.google.com/rss/search?q=cybersecurity+when:1d&hl=en-US&gl=US&ceid=US:en"),
    ("AI", "https://news.google.com/rss/search?q=%22artificial+intelligence%22+OR+AI+when:1d&hl=en-US&gl=US&ceid=US:en"),
    ("Cyber Attack", "https://news.google.com/rss/search?q=%22cyber+attack%22+OR+ransomware+when:1d&hl=en-US&gl=US&ceid=US:en"),
    ("Data Breach", "https://news.google.com/rss/search?q=%22data+breach%22+when:1d&hl=en-US&gl=US&ceid=US:en"),
    ("Crypto", "https://news.google.com/rss/search?q=cryptocurrency+OR+bitcoin+when:1d&hl=en-US&gl=US&ceid=US:en"),
    ("World Politics", "https://news.google.com/rss/search?q=international+politics+OR+geopolitics+when:1d&hl=en-US&gl=US&ceid=US:en"),
    ("Wars & Conflict", "https://news.google.com/rss/search?q=war+OR+military+conflict+when:1d&hl=en-US&gl=US&ceid=US:en"),
    ("Myanmar", "https://news.google.com/rss/search?q=Myanmar+when:1d&hl=en-US&gl=US&ceid=US:en"),
    ("Asia", "https://news.google.com/rss/search?q=Asia+news+when:1d&hl=en-US&gl=US&ceid=US:en"),
]

DATA_FILE = "news_data.json"
HTML_FILE = "index.html"
MAX_ARTICLES = 120
ARTICLES_PER_FEED = 2

def load_articles():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return []

def save_articles(articles):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(articles[:MAX_ARTICLES], f, ensure_ascii=False, indent=2)

def decode_google_url(gnews_url):
    try:
        decoded = gnewsdecoder(gnews_url, interval=1)
        if decoded.get("status"):
            return decoded["decoded_url"]
    except Exception as e:
        print(f"Decode error: {e}")
    return gnews_url

def summarize_bilingual(real_url, title, desc):
    """English နှင့် မြန်မာ ၂ ဘာသာစလုံးဖြင့် အကျဉ်းချုပ်ကို ထုတ်ယူသည်"""
    downloaded = trafilatura.fetch_url(real_url)
    article_text = trafilatura.extract(downloaded) if downloaded else None
    content = article_text if article_text else f"{title}\n{desc}"

    prompt = (
        "Summarize this news article in 3 short, clear bullet points (under 80 words total). "
        "Provide BOTH an English summary and a natural, accurate Burmese (Myanmar) translation.\n"
        "Return ONLY valid JSON with exact keys: "
        '{"en": "• point 1\\n• point 2\\n• point 3", "my": "• အချက် ၁\\n• အချက် ၂\\n• အချက် ၃", "title_my": "မြန်မာဘာသာပြန် ခေါင်းစဉ

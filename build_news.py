import os
import re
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

def clean_html_tags(raw_html):
    """RSS description ထဲမှ <a href=...> နှင့် HTML tag များကို ဖယ်ရှားသည်"""
    text = re.sub(r"<[^>]+>", " ", raw_html or "")
    return " ".join(html.unescape(text).split())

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
    clean_desc = clean_html_tags(desc)
    downloaded = trafilatura.fetch_url(real_url)
    article_text = trafilatura.extract(downloaded) if downloaded else None

    if article_text and len(article_text.strip()) > 100:
        content = article_text[:12000]
    else:
        content = f"Headline: {title}\nContext: {clean_desc}"

    prompt = (
        "You are a news editor. Based on the provided headline and text, write a concise 3-bullet summary (under 80 words) "
        "in English AND translate both the headline and summary into natural Burmese (Myanmar).\n"
        "Even if the text is brief, summarize the key event indicated by the headline.\n"
        "Return ONLY valid JSON with exact keys:\n"
        '{"en": "• point 1\\n• point 2\\n• point 3", "my": "• အချက် ၁\\n• အချက် ၂\\n• အချက် ၃", "title_my": "မြန်မာဘာသာပြန် ခေါင်းစဉ်"}\n\n'
        f"Title: {title}\nContent:\n{content}"
    )

    try:
        response = ai_client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
            ),
        )
        data = json.loads(response.text)
        return {
            "en": data.get("en", clean_desc or title),
            "my": data.get("my", clean_desc or title),
            "title_my": data.get("title_my", title),
        }
    except Exception as e:
        print(f"GEMINI API ERROR for '{title}': {e}")
        fallback = clean_desc if clean_desc else title
        return {"en": fallback, "my": fallback, "title_my": title}

def generate_html(articles, last_updated):
    filter_buttons = '<button class="filter-btn active" onclick="filterNews(\'ALL\', this)">All</button>\n'
    for category, _ in GOOGLE_NEWS_FEEDS:
        safe_cat = html.escape(category)
        filter_buttons += f'            <button class="filter-btn" onclick="filterNews(\'{safe_cat}\', this)">{safe_cat}</button>\n'

    cards_html = ""
    for item in articles:
        safe_title_en = html.escape(item["title"])
        safe_title_my = html.escape(item.get("title_my", item["title"]))
        safe_cat = html.escape(item["category"])
        safe_time = html.escape(item["added_at"])
        safe_url = html.escape(item["url"])

        if isinstance(item.get("summary"), dict):
            raw_en = item["summary"].get("en", "")
            raw_my = item["summary"].get("my", raw_en)
        else:
            raw_en = clean_html_tags(str(item.get("summary", "")))
            raw_my = raw_en

        safe_sum_en = html.escape(raw_en).replace("\n", "<br>")
        safe_sum_my = html.escape(raw_my).replace("\n", "<br>")

        cards_html += f"""
        <article class="card" data-category="{safe_cat}">
            <div class="meta">
                <span class="badge">{safe_cat}</span>
                <span class="time">{safe_time}</span>
            </div>
            <h2>
                <a href="{safe_url}" target="_blank" rel="noopener">
                    <span class="lang-en">{safe_title_en}</span>
                    <span class="lang-my" style="display:none;">{safe_title_my}</span>
                </a>
            </h2>
            <div class="summary lang-en">{safe_sum_en}</div>
            <div class="summary lang-my" style="display:none;">{safe_sum_my}</div>
            <div class="card-footer">
                <a class="original-btn" href="{safe_url}" target="_blank" rel="noopener">Original News ↗</a>
            </div>
        </article>
        """

    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Daily News Digest (EN / မြန်မာ)</title>
    <style>
        :root {{
            --bg: #0f172a;
            --card: #1e293b;
            --text: #f1f5f9;
            --muted: #94a3b8;
            --accent: #38bdf8;
            --border: #334155;
        }}
        * {{ box-sizing: border-box; margin: 0; padding: 0; }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Pyidaungsu", "Noto Sans Myanmar", sans-serif;
            background: var(--bg);
            color: var(--text);
            line-height: 1.7;
            padding: 20px;
        }}
        .container {{ max-width: 860px; margin: 0 auto; }}
        header {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 12px;
            padding-bottom: 16px;
            margin-bottom: 20px;
            border-bottom: 1px solid var(--border);
        }}
        header h1 {{ font-size: 1.5rem; color: var(--accent); }}
        .header-right {{ display: flex; align-items: center; gap: 14px; flex-wrap: wrap; }}
        .updated {{ font-size: 0.85rem; color: var(--muted); }}
        .lang-switch {{
            display: inline-flex;
            background: var(--card);
            border: 1px solid var(--border);
            border-radius: 20px;
            padding: 3px;
        }}
        .lang-btn {{
            background: transparent;
            color: var(--muted);
            border: none;
            padding: 4px 12px;
            border-radius: 16px;
            cursor: pointer;
            font-size: 0.85rem;
            font-weight: 600;
        }}
        .lang-btn.active {{ background: var(--accent); color: #0f172a; }}
        .filters {{ display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 20px; }}
        .filter-btn {{
            background: var(--card);
            color: var(--text);
            border: 1px solid var(--border);
            padding: 6px 14px;
            border-radius: 20px;
            cursor: pointer;
            font-size: 0.85rem;
        }}
        .filter-btn.active {{ background: var(--accent); color: #0f172a; font-weight: 600; border-color: var(--accent); }}
        .card {{
            background: var(--card);
            border: 1px solid var(--border);
            border-radius: 12px;
            padding: 20px;
            margin-bottom: 16px;
            overflow-wrap: break-word;
        }}
        .meta {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; }}
        .badge {{
            background: rgba(56, 189, 248, 0.15);
            color: var(--accent);
            font-size: 0.75rem;
            font-weight: 600;
            padding: 3px 10px;
            border-radius: 6px;
        }}
        .time {{ font-size: 0.8rem; color: var(--muted); }}
        h2 {{ font-size: 1.15rem; margin-bottom: 12px; }}
        h2 a {{ color: var(--text); text-decoration: none; }}
        h2 a:hover {{ color: var(--accent); }}
        .summary {{ font-size: 0.95rem; color: #cbd5e1; margin-bottom: 16px; }}
        .card-footer {{ display: flex; justify-content: flex-start; }}
        .original-btn {{
            display: inline-block;
            background: rgba(56, 189, 248, 0.12);
            color: var(--accent);
            border: 1px solid rgba(56, 189, 248, 0.35);
            padding: 6px 14px;
            border-radius: 8px;
            font-size: 0.85rem;
            font-weight: 600;
            text-decoration: none;
        }}
        .original-btn:hover {{ background: var(--accent); color: #0f172a; }}
    </style>
</head>
<body>
    <div class="container">
        <header>
            <h1>📰 Daily News Digest</h1>
            <div class="header-right">
                <span class="updated">Updated: {last_updated} (MMT)</span>
                <div class="lang-switch">
                    <button id="btn-en" class="lang-btn active" onclick="setLang('en')">EN</button>
                    <button id="btn-my" class="lang-btn" onclick="setLang('my')">မြန်မာ</button>
                </div>
            </div>
        </header>
        <div class="filters">
            {filter_buttons}
        </div>
        <main id="news-list">
            {cards_html if cards_html else "<p>No news articles loaded yet.</p>"}
        </main>
    </div>
    <script>
        function filterNews(cat, btn) {{
            document.querySelectorAll('.filter-btn').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            document.querySelectorAll('.card').forEach(card => {{
                card.style.display = (cat === 'ALL' || card.dataset.category === cat) ? 'block' : 'none';
            }});
        }}
        function setLang(lang) {{
            localStorage.setItem('news_lang', lang);
            document.getElementById('btn-en').classList.toggle('active', lang === 'en');
            document.getElementById('btn-my').classList.toggle('active', lang === 'my');
            document.querySelectorAll('.lang-en').forEach(el => el.style.display = (lang === 'en') ? '' : 'none');
            document.querySelectorAll('.lang-my').forEach(el => el.style.display = (lang === 'my') ? '' : 'none');
        }}
        setLang(localStorage.getItem('news_lang') || 'en');
    </script>
</body>
</html>
"""
    with open(HTML_FILE, "w", encoding="utf-8") as f:
        f.write(page)

def main():
    articles = load_articles()
    seen_glinks = {item["glink"] for item in articles}
    mmt = timezone(timedelta(hours=6, minutes=30))
    now_str = datetime.now(mmt).strftime("%Y-%m-%d %I:%M %p")

    new_items = []
    for category, feed_url in GOOGLE_NEWS_FEEDS:
        feed = feedparser.parse(feed_url)
        for entry in feed.entries[:ARTICLES_PER_FEED]:
            glink = entry.get("link")
            title = entry.get("title", "No Title")
            desc = entry.get("summary", "")

            if not glink or glink in seen_glinks:
                continue

            print(f"Processing [{category}]: {title}")
            real_url = decode_google_url(glink)
            bilingual = summarize_bilingual(real_url, title, desc)

            new_items.append({
                "glink": glink,
                "url": real_url,
                "title": title,
                "title_my": bilingual["title_my"],
                "category": category,
                "summary": {
                    "en": bilingual["en"],
                    "my": bilingual["my"],
                },
                "added_at": now_str,
            })
            seen_glinks.add(glink)
            time.sleep(4)

    all_articles = new_items + articles
    save_articles(all_articles)
    generate_html(all_articles[:MAX_ARTICLES], now_str)
    print(f"Done. Added {len(new_items)} new articles.")

if __name__ == "__main__":
    main()

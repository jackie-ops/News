import os
import json
import html
import time
from datetime import datetime, timezone, timedelta
import feedparser
import trafilatura
from googlenewsdecoder import gnewsdecoder
from google import genai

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
ARTICLES_PER_FEED = 2  # တစ်ကြိမ် Run လျှင် ခေါင်းစဉ်တစ်ခုမှ ယူမည့် အရေအတွက်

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

def summarize_article(real_url, title, desc):
    downloaded = trafilatura.fetch_url(real_url)
    article_text = trafilatura.extract(downloaded) if downloaded else None
    content = article_text if article_text else f"{title}\n{desc}"

    prompt = (
        "Summarize this news article in 3 short, clear bullet points. "
        "Keep it objective, informative, and under 80 words total.\n\n"
        f"Article:\n{content[:12000]}"
    )

    try:
        response = ai_client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
        )
        return response.text.strip()
    except Exception as e:
        print(f"Gemini error: {e}")
        return desc[:250] + "..."

def generate_html(articles, last_updated):
    # GOOGLE_NEWS_FEEDS ထဲမှ Category ခလုတ်များကို အလိုအလျောက် တည်ဆောက်သည်
    filter_buttons = '<button class="filter-btn active" onclick="filterNews(\'ALL\', this)">All</button>\n'
    for category, _ in GOOGLE_NEWS_FEEDS:
        safe_cat = html.escape(category)
        filter_buttons += f'            <button class="filter-btn" onclick="filterNews(\'{safe_cat}\', this)">{safe_cat}</button>\n'

    cards_html = ""
    for item in articles:
        safe_title = html.escape(item["title"])
        safe_cat = html.escape(item["category"])
        safe_time = html.escape(item["added_at"])
        safe_url = html.escape(item["url"])
        safe_summary = html.escape(item["summary"]).replace("\n", "<br>")

        cards_html += f"""
        <article class="card" data-category="{safe_cat}">
            <div class="meta">
                <span class="badge">{safe_cat}</span>
                <span class="time">{safe_time}</span>
            </div>
            <h2><a href="{safe_url}" target="_blank" rel="noopener">{safe_title}</a></h2>
            <div class="summary">{safe_summary}</div>
            <a class="read-more" href="{safe_url}" target="_blank" rel="noopener">Read full article →</a>
        </article>
        """

    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>AI Global & Security News Digest</title>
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
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            background: var(--bg);
            color: var(--text);
            line-height: 1.6;
            padding: 20px;
        }}
        .container {{ max-width: 860px; margin: 0 auto; }}
        header {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 10px;
            padding-bottom: 16px;
            margin-bottom: 20px;
            border-bottom: 1px solid var(--border);
        }}
        header h1 {{ font-size: 1.5rem; color: var(--accent); }}
        .updated {{ font-size: 0.85rem; color: var(--muted); }}
        .filters {{ display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 20px; }}
        .filter-btn {{
            background: var(--card);
            color: var(--text);
            border: 1px solid var(--border);
            padding: 6px 14px;
            border-radius: 20px;
            cursor: pointer;
            font-size: 0.85rem;
            transition: all 0.15s ease;
        }}
        .filter-btn:hover {{ border-color: var(--accent); }}
        .filter-btn.active {{ background: var(--accent); color: #0f172a; font-weight: 600; border-color: var(--accent); }}
        .card {{
            background: var(--card);
            border: 1px solid var(--border);
            border-radius: 12px;
            padding: 20px;
            margin-bottom: 16px;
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
        .summary {{ font-size: 0.95rem; color: #cbd5e1; margin-bottom: 14px; }}
        .read-more {{ font-size: 0.85rem; color: var(--accent); text-decoration: none; font-weight: 500; }}
        .read-more:hover {{ text-decoration: underline; }}
    </style>
</head>
<body>
    <div class="container">
        <header>
            <h1>📰 Daily News Digest</h1>
            <span class="updated">Last updated: {last_updated} (MMT)</span>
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
            summary = summarize_article(real_url, title, desc)

            new_items.append({
                "glink": glink,
                "url": real_url,
                "title": title,
                "category": category,
                "summary": summary,
                "added_at": now_str,
            })
            seen_glinks.add(glink)
            # Gemini Free Tier rate limit မကျော်စေရန် စက္ကန့်အနည်းငယ်ခြားသည်
            time.sleep(3)

    all_articles = new_items + articles
    save_articles(all_articles)
    generate_html(all_articles[:MAX_ARTICLES], now_str)
    print(f"Done. Added {len(new_items)} new articles.")

if __name__ == "__main__":
    main()

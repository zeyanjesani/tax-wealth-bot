# data_sources.py
# Pulls the raw text and prices the bot reads:
#   - Reddit posts that mention a ticker
#   - News headlines about the company
#   - Recent daily closing prices
# Each function has a "demo" path that reads sample files from data/,
# so the program runs with no API keys and no internet.

import json
import os

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")


# ---------------- Reddit ----------------

def get_reddit_posts(ticker, subreddits, demo=False, limit=25):
    """Return a list of post texts (title + body) that mention the ticker."""
    if demo:
        return _load_sample("sample_reddit.json").get(ticker, [])

    client_id = os.environ.get("REDDIT_CLIENT_ID")
    client_secret = os.environ.get("REDDIT_CLIENT_SECRET")
    if not client_id or not client_secret:
        print("  [reddit] REDDIT_CLIENT_ID / REDDIT_CLIENT_SECRET not set, skipping Reddit")
        return []

    import praw  # pip install praw
    reddit = praw.Reddit(
        client_id=client_id,
        client_secret=client_secret,
        user_agent="tax-wealth-bot/1.0 (student project)",
    )

    texts = []
    for sub in subreddits:
        results = reddit.subreddit(sub).search(f"${ticker} OR {ticker}", time_filter="week", limit=limit)
        for post in results:
            text = post.title + " " + (post.selftext or "")
            texts.append(text[:1000])
    return texts


# ---------------- News ----------------

def get_news_headlines(ticker, company_name, demo=False, limit=30):
    """Return a list of headline + description strings from the last week."""
    if demo:
        return _load_sample("sample_news.json").get(ticker, [])

    api_key = os.environ.get("NEWSAPI_KEY")
    if api_key:
        import requests
        response = requests.get(
            "https://newsapi.org/v2/everything",
            params={
                "q": f'"{company_name}" OR {ticker}',
                "language": "en",
                "sortBy": "publishedAt",
                "pageSize": limit,
                "apiKey": api_key,
            },
            timeout=15,
        )
        response.raise_for_status()
        headlines = []
        for article in response.json().get("articles", []):
            title = article.get("title") or ""
            desc = article.get("description") or ""
            headlines.append(title + ". " + desc)
        return headlines

    # No NewsAPI key: fall back to Yahoo Finance's free news feed
    try:
        import yfinance as yf
        headlines = []
        for item in yf.Ticker(ticker).news[:limit]:
            content = item.get("content", item)
            headlines.append(content.get("title", "") + ". " + (content.get("summary") or ""))
        return headlines
    except Exception as error:
        print(f"  [news] could not fetch news for {ticker}: {error}")
        return []


# ---------------- Prices ----------------

def get_closing_prices(ticker, demo=False, days=90):
    """Return a list of daily closing prices, oldest first."""
    if demo:
        return _load_sample("sample_prices.json").get(ticker, [])

    import yfinance as yf  # pip install yfinance
    history = yf.Ticker(ticker).history(period=f"{days}d")
    return [float(price) for price in history["Close"].tolist()]


def _load_sample(filename):
    path = os.path.join(DATA_DIR, filename)
    with open(path) as file:
        return json.load(file)

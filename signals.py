# signals.py
# Turns Reddit posts, news headlines, and prices into one signal per stock:
#   UP / DOWN / HOLD, plus a confidence between 0.50 and 0.95.
#
# Be honest about what this is: sentiment and momentum are weak, noisy hints.
# Nobody can reliably say whether a stock will go up tomorrow. That's why
# portfolio.py only lets these signals steer a small slice of the money,
# and why every signal is logged so you can measure if it actually works.

from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

import config
import data_sources

# VADER is a general sentiment model. These words mean something specific
# in stock talk, so we tell VADER how positive (+) or negative (-) they are.
FINANCE_WORDS = {
    "bullish": 2.5, "bearish": -2.5, "moon": 2.0, "mooning": 2.0,
    "calls": 1.0, "puts": -1.0, "beat": 1.8, "beats": 1.8, "miss": -1.8,
    "misses": -1.8, "upgrade": 2.0, "upgraded": 2.0, "downgrade": -2.0,
    "downgraded": -2.0, "outperform": 1.8, "underperform": -1.8,
    "rally": 1.8, "surge": 2.0, "soar": 2.0, "plunge": -2.5, "tank": -2.2,
    "tanking": -2.2, "crash": -2.8, "layoffs": -1.5, "lawsuit": -1.5,
    "probe": -1.5, "recall": -1.6, "record": 1.2, "guidance": 0.0,
    "bagholder": -2.0, "dump": -2.0, "short": -0.8, "squeeze": 0.8,
    "buyback": 1.5, "dividend": 0.8,
}

_analyzer = SentimentIntensityAnalyzer()
_analyzer.lexicon.update(FINANCE_WORDS)


def vader_scores(texts):
    """VADER compound score per text (-1 = very negative, +1 = very positive)."""
    scores = []
    for text in texts:
        scores.append(_analyzer.polarity_scores(text)["compound"])
    return scores


_finbert = None


def finbert_scores(texts):
    """
    FinBERT: a BERT model trained on financial news (ProsusAI/finbert).
    Score = P(positive) - P(negative), so it's on the same -1..+1 scale as VADER.
    Needs: pip install transformers torch   (downloads the model on first use)
    """
    global _finbert
    if _finbert is None:
        from transformers import pipeline
        _finbert = pipeline("text-classification", model="ProsusAI/finbert", top_k=None, truncation=True)
    scores = []
    for result in _finbert(list(texts), batch_size=16):
        probabilities = {}
        for item in result:
            probabilities[item["label"].lower()] = item["score"]
        scores.append(probabilities.get("positive", 0.0) - probabilities.get("negative", 0.0))
    return scores


def average_sentiment(texts):
    """Average sentiment of a list of texts, using the model chosen in config.py."""
    if len(texts) == 0:
        return 0.0
    if config.SENTIMENT_MODEL == "finbert":
        scores = finbert_scores(texts)
    else:
        scores = vader_scores(texts)
    return sum(scores) / len(scores)


def momentum_score(prices):
    """
    Price trend squeezed into -1..+1.
    Uses the 20-day return and whether price is above its 50-day average.
    """
    if len(prices) < 50:
        return 0.0

    today = prices[-1]
    twenty_days_ago = prices[-21]
    return_20d = (today - twenty_days_ago) / twenty_days_ago

    last_50 = prices[-50:]
    avg_50 = sum(last_50) / len(last_50)
    if today > avg_50:
        trend = 0.5
    else:
        trend = -0.5

    # A 10% move in 20 days counts as a full +/-0.5
    move = return_20d / 0.10 * 0.5
    if move > 0.5:
        move = 0.5
    if move < -0.5:
        move = -0.5

    return trend + move


def build_signal(ticker, demo=False):
    """Collect data for one ticker and combine it into a single signal."""
    posts = data_sources.get_reddit_posts(ticker, config.SUBREDDITS, demo=demo)
    news = data_sources.get_news_headlines(ticker, ticker, demo=demo)
    prices = data_sources.get_closing_prices(ticker, demo=demo)

    reddit_score = average_sentiment(posts)
    news_score = average_sentiment(news)
    mom_score = momentum_score(prices)

    combined = (
        config.WEIGHT_NEWS * news_score
        + config.WEIGHT_REDDIT * reddit_score
        + config.WEIGHT_MOMENTUM * mom_score
    )

    if combined > 0.10:
        direction = "UP"
    elif combined < -0.10:
        direction = "DOWN"
    else:
        direction = "HOLD"

    # Confidence grows with signal strength, but shrinks when there's
    # little data to go on (few posts or headlines).
    amount_of_data = len(posts) + len(news)
    data_factor = amount_of_data / 20
    if data_factor > 1:
        data_factor = 1
    confidence = 0.50 + abs(combined) * 0.45 * data_factor
    if confidence > 0.95:
        confidence = 0.95

    if len(prices) > 0:
        last_price = prices[-1]
    else:
        last_price = None

    return {
        "ticker": ticker,
        "direction": direction,
        "confidence": round(confidence, 2),
        "score": round(combined, 2),
        "news_score": round(news_score, 2),
        "reddit_score": round(reddit_score, 2),
        "momentum_score": round(mom_score, 2),
        "posts_read": len(posts),
        "headlines_read": len(news),
        "price": last_price,
    }


def scan_watchlist(demo=False):
    signals = []
    for ticker in config.WATCHLIST:
        signals.append(build_signal(ticker, demo=demo))
    return signals

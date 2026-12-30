# backtest/run_backtest.py
# Does the bot's stock signal actually work? This replays history day by day
# and checks, without cheating (no peeking at the future).
#
# Data: 2007-2016, top 25 daily world-news headlines (from Reddit's r/worldnews)
# plus daily S&P 500 prices. See backtest/data/SOURCES.md.
#
# Each day, after the close, a strategy decides: hold the S&P 500 tomorrow, or sit in cash.
# Strategies compared:
#   1. Buy and hold          - always invested (the benchmark to beat)
#   2. Bot rule              - the live bot's hand-picked formula (signals.py weights)
#   3. Momentum only         - invested when price is above its 50-day average
#   4. Logistic regression   - learns the weights from sentiment + price features
#   5. XGBoost               - same features, a more flexible tree model
#   6. Text model            - learns which WORDS in headlines predict up days (TF-IDF)
#
# Walk-forward testing: train on the first 2 years, predict the next month,
# then retrain on everything so far and predict the following month, and so on.
# The model never sees a day before it has to predict it.
#
# Usage:  python backtest/run_backtest.py            (VADER sentiment)
#         python backtest/run_backtest.py --finbert  (FinBERT; needs transformers + model download)

import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import config   # noqa: E402
import signals  # noqa: E402

from sklearn.feature_extraction.text import TfidfVectorizer  # noqa: E402
from sklearn.linear_model import LogisticRegression          # noqa: E402
from sklearn.pipeline import make_pipeline                   # noqa: E402
from sklearn.preprocessing import StandardScaler             # noqa: E402
from xgboost import XGBClassifier                            # noqa: E402

TRAIN_DAYS = 504        # first ~2 years are training only
RETRAIN_EVERY = 21      # retrain about once a month
TRADING_COST = 0.0005   # 0.05% each time the strategy buys or sells
DAYS_PER_YEAR = 252

NUMERIC_FEATURES = ["sent_mean", "sent_neg_share", "sent_min", "momentum",
                    "ret_5", "ret_20", "vol_20", "above_ma50"]
FEATURE_LABELS = {
    "sent_mean": "Average headline sentiment",
    "sent_neg_share": "Share of negative headlines",
    "sent_min": "Most negative headline",
    "momentum": "Bot momentum score",
    "ret_5": "5-day return",
    "ret_20": "20-day return",
    "vol_20": "20-day volatility",
    "above_ma50": "Price above 50-day average",
}


# ---------------- data ----------------

def clean_headline(text):
    """Some years in the dataset are stored like b'Headline' - strip that."""
    text = str(text)
    if text == "nan":
        return ""
    if (text.startswith("b'") or text.startswith('b"')) and len(text) > 3:
        text = text[2:-1]
    return text.strip()


def load_data(sentiment_scorer):
    news = pd.read_csv(os.path.join(HERE, "data", "headlines_djia.csv"), encoding="latin-1")
    news["Date"] = pd.to_datetime(news["Date"])
    headline_columns = ["Top" + str(i) for i in range(1, 26)]

    prices = pd.read_csv(os.path.join(HERE, "data", "stock_prices.csv"))
    prices["Date"] = pd.to_datetime(prices["Date"])

    data = prices.merge(news, on="Date", how="inner").sort_values("Date").reset_index(drop=True)

    # Sentiment of each day's 25 headlines
    print(f"Scoring {len(data) * 25:,} headlines for sentiment...")
    sent_mean, sent_neg, sent_min, texts = [], [], [], []
    for _, row in data.iterrows():
        headlines = [clean_headline(row[c]) for c in headline_columns]
        headlines = [h for h in headlines if h]
        scores = sentiment_scorer(headlines) if headlines else [0.0]
        sent_mean.append(sum(scores) / len(scores))
        negatives = [s for s in scores if s < -0.05]
        sent_neg.append(len(negatives) / len(scores))
        sent_min.append(min(scores))
        texts.append(" ".join(headlines))
    data["sent_mean"] = sent_mean
    data["sent_neg_share"] = sent_neg
    data["sent_min"] = sent_min
    data["text"] = texts

    # Price features from the S&P 500 index, using only prices up to that day
    close = data["GSPC"]
    data["ret_5"] = close.pct_change(5)
    data["ret_20"] = close.pct_change(20)
    data["vol_20"] = close.pct_change().rolling(20).std()
    data["above_ma50"] = (close > close.rolling(50).mean()).astype(float)
    momentum = []
    prices_list = close.tolist()
    for i in range(len(prices_list)):
        momentum.append(signals.momentum_score(prices_list[: i + 1]))
    data["momentum"] = momentum

    # What we try to predict: does the S&P go up TOMORROW?
    data["next_return"] = close.shift(-1) / close - 1
    data["target"] = (data["next_return"] > 0).astype(int)

    data = data.dropna(subset=NUMERIC_FEATURES + ["next_return"]).reset_index(drop=True)
    return data


# ---------------- strategies ----------------

def bot_rule_positions(data):
    """The live bot's formula. These headlines are Reddit posts of news, so they
    stand in for both the news and the Reddit part of the score."""
    score = ((config.WEIGHT_NEWS + config.WEIGHT_REDDIT) * data["sent_mean"]
             + config.WEIGHT_MOMENTUM * data["momentum"])
    return (score > 0.10).astype(float), score


def walk_forward(data, make_model, use_text=False):
    """Probability that tomorrow is an up day, predicted month by month."""
    probability = pd.Series(np.nan, index=data.index)
    for start in range(TRAIN_DAYS, len(data), RETRAIN_EVERY):
        train = data.iloc[:start]
        test = data.iloc[start:start + RETRAIN_EVERY]
        model = make_model()
        if use_text:
            model.fit(train["text"], train["target"])
            probability.iloc[start:start + RETRAIN_EVERY] = model.predict_proba(test["text"])[:, 1]
        else:
            model.fit(train[NUMERIC_FEATURES], train["target"])
            probability.iloc[start:start + RETRAIN_EVERY] = model.predict_proba(test[NUMERIC_FEATURES])[:, 1]
    return probability


def make_logistic():
    return make_pipeline(StandardScaler(), LogisticRegression(C=0.5, max_iter=1000))


def make_xgboost():
    return XGBClassifier(n_estimators=200, max_depth=3, learning_rate=0.05,
                         subsample=0.8, colsample_bytree=0.8, eval_metric="logloss", verbosity=0)


def make_text_model():
    return make_pipeline(
        TfidfVectorizer(ngram_range=(1, 2), min_df=5, max_features=20000, sublinear_tf=True),
        LogisticRegression(C=0.5, max_iter=1000),
    )


# ---------------- scoring a strategy ----------------

def evaluate(name, positions, next_returns, targets):
    """positions: 1 = invested tomorrow, 0 = cash."""
    trades = positions.diff().abs().fillna(positions.iloc[0])
    daily = positions * next_returns - trades * TRADING_COST
    equity = (1 + daily).cumprod()

    years = len(daily) / DAYS_PER_YEAR
    total = equity.iloc[-1] - 1
    cagr = equity.iloc[-1] ** (1 / years) - 1
    sharpe = daily.mean() / daily.std() * np.sqrt(DAYS_PER_YEAR) if daily.std() > 0 else 0.0
    drawdown = (equity / equity.cummax() - 1).min()

    predicted_up = positions == 1
    called_right = ((positions == 1) & (targets == 1)) | ((positions == 0) & (targets == 0))
    return {
        "strategy": name,
        "total_return": float(total),
        "yearly_return": float(cagr),
        "sharpe": float(sharpe),
        "max_drawdown": float(drawdown),
        "time_invested": float(predicted_up.mean()),
        "accuracy": float(called_right.mean()),
        "trades": int(trades.sum()),
    }, equity


def learned_weights(data):
    """Fit once on all data to see which features the model leans on."""
    model = make_logistic()
    model.fit(data[NUMERIC_FEATURES], data["target"])
    coefficients = model.named_steps["logisticregression"].coef_[0]
    weights = {}
    for feature, coef in zip(NUMERIC_FEATURES, coefficients):
        weights[FEATURE_LABELS[feature]] = round(float(coef), 4)
    return dict(sorted(weights.items(), key=lambda kv: -abs(kv[1])))


def single_stock_momentum(test_dates):
    """Bot momentum rule on individual stocks: hold when momentum > 0, else cash."""
    prices = pd.read_csv(os.path.join(HERE, "data", "stock_prices.csv"))
    prices["Date"] = pd.to_datetime(prices["Date"])
    rows = []
    for ticker in ["AAPL", "MSFT", "IBM", "SBUX"]:
        close = prices[ticker].tolist()
        momentum = [signals.momentum_score(close[: i + 1]) for i in range(len(close))]
        frame = pd.DataFrame({"Date": prices["Date"], "momentum": momentum,
                              "next_return": prices[ticker].shift(-1) / prices[ticker] - 1})
        frame = frame[frame["Date"].isin(test_dates)].dropna()
        targets = (frame["next_return"] > 0).astype(int)
        hold, _ = evaluate("hold", pd.Series(1.0, index=frame.index), frame["next_return"], targets)
        rule, _ = evaluate("rule", (frame["momentum"] > 0).astype(float), frame["next_return"], targets)
        rows.append({"ticker": ticker, "buy_and_hold": hold, "momentum_rule": rule})
    return rows


# ---------------- report ----------------

def pct(x):
    return f"{x * 100:.2f}%"


def write_report(results, weights, stock_rows, data, test, backend):
    lines = ["# Backtest results", ""]
    lines.append(f"Test period: {test['Date'].iloc[0].date()} to {test['Date'].iloc[-1].date()} "
                 f"({len(test):,} trading days), walk-forward, retrained every {RETRAIN_EVERY} days, "
                 f"{TRADING_COST * 100:.2f}% cost per trade. Sentiment: {backend}.")
    lines.append(f"S&P 500 went up on {pct(test['target'].mean())} of test days, so always guessing "
                 f"'up' is {pct(test['target'].mean())} accurate.")
    lines.append("")
    lines.append("| Strategy | Total return | Per year | Sharpe | Worst drop | Time invested | Accuracy | Trades |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for r in results:
        lines.append(f"| {r['strategy']} | {pct(r['total_return'])} | {pct(r['yearly_return'])} | "
                     f"{r['sharpe']:.2f} | {pct(r['max_drawdown'])} | {pct(r['time_invested'])} | "
                     f"{pct(r['accuracy'])} | {r['trades']} |")
    lines.append("")
    lines.append("## What the logistic model learned (standardized weights, all data)")
    lines.append("Positive = pushes toward 'up tomorrow'. Bigger = matters more.")
    lines.append("")
    for name, w in weights.items():
        lines.append(f"- {name}: {w:+.4f}")
    lines.append("")
    lines.append("## Bot momentum rule on single stocks (same test period)")
    lines.append("| Stock | Buy and hold per year | Momentum rule per year | Hold Sharpe | Rule Sharpe | Rule worst drop |")
    lines.append("|---|---|---|---|---|---|")
    for row in stock_rows:
        h, m = row["buy_and_hold"], row["momentum_rule"]
        lines.append(f"| {row['ticker']} | {pct(h['yearly_return'])} | {pct(m['yearly_return'])} | "
                     f"{h['sharpe']:.2f} | {m['sharpe']:.2f} | {pct(m['max_drawdown'])} |")
    return "\n".join(lines)


def plot(equities, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    colors = ["#3d4a42", "#2a78d6", "#eb6834", "#1baf7a", "#6250d6", "#eda100"]
    fig, ax = plt.subplots(figsize=(10, 5.5), dpi=150)
    for (name, (dates, equity)), color in zip(equities.items(), colors):
        width = 2.6 if name == "Buy and hold" else 1.8
        ax.plot(dates, equity * 10000, label=name, color=color, linewidth=width)
        ax.annotate(f"${equity.iloc[-1] * 10000:,.0f}", (dates.iloc[-1], equity.iloc[-1] * 10000),
                    xytext=(4, 0), textcoords="offset points", fontsize=8, color="#3d4a42", va="center")
    ax.set_title("$10,000 invested in the S&P 500, 2009-2016: which signal helps?", loc="left", fontsize=12)
    ax.set_ylabel("Portfolio value ($)")
    ax.grid(axis="y", color="#e2e8e3", linewidth=0.8)
    for side in ["top", "right"]:
        ax.spines[side].set_visible(False)
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"${v:,.0f}"))
    ax.legend(frameon=False, fontsize=9, loc="upper left")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--finbert", action="store_true", help="score headlines with FinBERT instead of VADER")
    args = parser.parse_args()

    if args.finbert:
        scorer, backend = signals.finbert_scores, "FinBERT"
    else:
        scorer, backend = signals.vader_scores, "VADER + finance words"

    data = load_data(scorer)
    test_mask = data.index >= TRAIN_DAYS
    test = data[test_mask]

    print("Running walk-forward models (this takes a minute)...")
    bot_positions, _ = bot_rule_positions(data)
    strategies = {
        "Buy and hold": pd.Series(1.0, index=data.index),
        "Bot rule (hand weights)": bot_positions,
        "Momentum only": data["above_ma50"],
        "Logistic regression": (walk_forward(data, make_logistic) > 0.5).astype(float),
        "XGBoost": (walk_forward(data, make_xgboost) > 0.5).astype(float),
        "Text model (TF-IDF)": (walk_forward(data, make_text_model, use_text=True) > 0.5).astype(float),
    }

    results, equities = [], {}
    for name, positions in strategies.items():
        result, equity = evaluate(name, positions[test_mask], test["next_return"], test["target"])
        results.append(result)
        equities[name] = (test["Date"], equity)
        print(f"  {name:<26} {pct(result['yearly_return']):>8}/yr  Sharpe {result['sharpe']:.2f}  "
              f"accuracy {pct(result['accuracy'])}")

    weights = learned_weights(data)
    stock_rows = single_stock_momentum(set(test["Date"]))

    out = os.path.join(HERE, "results")
    os.makedirs(out, exist_ok=True)
    report = write_report(results, weights, stock_rows, data, test, backend)
    with open(os.path.join(out, "backtest_results.md"), "w") as file:
        file.write(report)
    with open(os.path.join(out, "backtest_results.json"), "w") as file:
        json.dump({"results": results, "learned_weights": weights, "single_stocks": stock_rows}, file, indent=2)
    plot(equities, os.path.join(out, "equity_curves.png"))
    print(f"\nWrote {out}/backtest_results.md and equity_curves.png")


if __name__ == "__main__":
    main()

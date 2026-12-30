# Backtest data sources

| File | What it is | Source |
|---|---|---|
| `headlines_djia.csv` | Top 25 daily news headlines (from Reddit's r/worldnews) and whether the Dow went up (1) or down (0), 2000-01-03 to 2016-07-01 | Kaggle "Daily News for Stock Market Prediction" (Aaron7sun), copy from github.com/krishnaik06/Stock-Sentiment-Analysis (`Data.csv`) |
| `stock_prices.csv` | Daily closing prices for MSFT, IBM, SBUX, AAPL and the S&P 500 index (GSPC), 2007-01-03 to 2016-03-01 | github.com/plotly/datasets (`stockdata.csv`) |

The backtest only uses the dates where both files overlap: 2007-01-03 to 2016-03-01.
Public datasets for learning and research. Check each source's license before any commercial use.

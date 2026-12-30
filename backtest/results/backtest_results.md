# Backtest results

Test period: 2009-02-02 to 2016-02-29 (1,781 trading days), walk-forward, retrained every 21 days, 0.05% cost per trade. Sentiment: VADER + finance words.
S&P 500 went up on 54.58% of test days, so always guessing 'up' is 54.58% accurate.

| Strategy | Total return | Per year | Sharpe | Worst drop | Time invested | Accuracy | Trades |
|---|---|---|---|---|---|---|---|
| Buy and hold | 139.55% | 13.16% | 0.79 | -22.23% | 100.00% | 54.58% | 1 |
| Bot rule (hand weights) | -19.89% | -3.09% | -0.46 | -20.39% | 15.55% | 45.59% | 362 |
| Momentum only | 23.73% | 3.06% | 0.32 | -19.66% | 69.17% | 49.80% | 136 |
| Logistic regression | 89.93% | 9.50% | 0.63 | -22.35% | 95.73% | 54.01% | 89 |
| XGBoost | 66.83% | 7.51% | 0.54 | -19.80% | 76.31% | 52.33% | 489 |
| Text model (TF-IDF) | 109.70% | 11.05% | 0.71 | -19.39% | 95.23% | 53.96% | 119 |

## What the logistic model learned (standardized weights, all data)
Positive = pushes toward 'up tomorrow'. Bigger = matters more.

- Bot momentum score: -0.1057
- Average headline sentiment: -0.0936
- Share of negative headlines: -0.0823
- 20-day volatility: -0.0738
- 5-day return: -0.0504
- Price above 50-day average: +0.0333
- Most negative headline: -0.0267
- 20-day return: +0.0002

## Bot momentum rule on single stocks (same test period)
| Stock | Buy and hold per year | Momentum rule per year | Hold Sharpe | Rule Sharpe | Rule worst drop |
|---|---|---|---|---|---|
| AAPL | 34.91% | 16.01% | 1.22 | 0.83 | -25.49% |
| MSFT | 19.68% | 11.60% | 0.84 | 0.69 | -23.63% |
| IBM | 8.06% | -1.91% | 0.49 | -0.06 | -37.91% |
| SBUX | 45.08% | 24.12% | 1.39 | 0.99 | -26.63% |
# News stock picker: rules set before any test (2026-12-28)

Written before training or testing any model on this news data.

- **Question:** does company news help pick S&P 500 stocks that beat the index?
- **Data:** FINSABER V2 news (2010-2025) and prices. Only companies in the S&P 500 on each date.
- **Model:** text model on the first 150 characters of each article. Words tied to only a few companies are removed, so it can't just memorize winners.
- **Training:** only on years before the year being tested, with a one-month gap. Retrained every year.
- **Test years:** 2013 to 2025.
- **Trading:** once a month, hold the 50 best-scoring stocks equally. A stock is kept while it stays in the top 100, to cut trading. News from day D is only used from the next trading day's close.
- **Costs:** 0.10% per trade. **Taxes:** top bracket, 40.8% short-term and 23.8% long-term.

## It must pass all four
1. Higher yearly return than SPY, after trading costs.
2. Higher Sharpe ratio than SPY (return for the risk taken).
3. More money than SPY after taxes.
4. Scores really predict: monthly rank correlation with next month's returns is positive with t above 2.

All four pass: it goes in the bot. Any fail: it stays off and the tax savings go to the index fund. One main strategy only; anything else is shown for comparison and can't pass.

## Known limits
- About 16% of S&P 500 members have no prices in 2010, falling to under 2% by 2020.
- Bad prices were fixed by hand before testing: 12 wrong one-day moves, two mislabeled symbols (EP, RX), and the final loss for Silicon Valley Bank.
- News has dates but no times, and its style changes around 2020 and 2024.

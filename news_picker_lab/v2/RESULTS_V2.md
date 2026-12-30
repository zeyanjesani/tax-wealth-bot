# Stock picker version 2: results (2026-12-29)

**Decision: stopped at step 1. It failed both checks in RULES_V2.md, so there is no live test and stock picking stays off.**

FinBERT scored 676,595 headlines. Each month the 4 best-scored stocks were bought and held 13 months, with 80% of the money in the S&P 500 fund. Tested on 2013 to 2025.

| Check | Version 2 | Needed | Pass? |
|---|---|---|---|
| Random pickers beaten by the stock part | 30 of 100 | 95 of 100 | No |
| $1 became, after taxes (80/20 mix) | $4.44 | More than the index fund's $4.81 | No |

| After trading costs, before taxes | Per year | Sharpe |
|---|---|---|
| S&P 500 fund | 14.80% | 0.90 |
| 80/20 mix | 14.22% | 0.87 |
| Average random picker | 11.99% | - |
| Good-news stocks alone | 11.42% | 0.72 |

- **No predictive power:** the link between a stock's news score and its next-month return was -0.001 (t = -0.17). Over one year it was also about zero.
- **What worked:** holding longer and starting from the index cut the gap to the S&P 500 from 2.67 points a year (version 1) to 0.59. That came from owning mostly the index, not from the picks.
- **Not tested:** exact news times. The history has dates only, and the rules allow a live test only after passing step 1.
- These years were already seen in version 1, so a pass would not have been proof. A fail is still a fail.

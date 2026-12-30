# News stock picker: results (2026-12-29)

**Decision: switched off. It failed all four rules in RULES.md.**

2.4 million articles, 13 yearly models, tested on 156 months (2013-2025) the models never trained on.

| Rule | News picker | S&P 500 (SPY) | Pass? |
|---|---|---|---|
| 1. Return per year, after trading costs | 12.13% | 14.80% | No |
| 2. Sharpe ratio | 0.70 | 0.90 | No |
| 3. $1 became, after taxes | $2.53 | $4.81 | No |
| 4. Scores predict returns (t above 2) | 1.43 | - | No |

- Worst drop: picker -37.86%, SPY -33.72%.
- The 50 best-scored stocks (12.13%) beat the 50 worst-scored (8.95%), but not simply owning every S&P 500 stock equally (12.47%).
- It replaced about 38% of its holdings each month, so most gains were taxed at the short-term rate.
- It beat SPY in 6 of 13 years: 2013 to 2015, 2017, 2019 and 2020. It lost every year from 2021 to 2025.

## Checks
- A "perfect crystal ball" version earned 294% a year, so the test can detect skill.
- Eight random pickers earned 9.28% to 11.35% a year.
- One data error was found after the first run and fixed: the price file had a fake trading day (Thanksgiving 2024). The first run failed the same rules it could measure.

## Limits
- News has dates but no times, so trades wait until the next trading day's close. Faster reactions weren't tested.
- About 16% of S&P 500 members have no prices in 2010, under 2% by 2020.
- The model reads the first 150 characters only. A larger language model wasn't tested.

## Rerun
Put the FINSABER V2 files in `~/Downloads/finsaber`, clone github.com/fja05680/sp500 into this folder, save SPY adjusted closes as `SPY.pkl`, then run scripts 1 to 5 in order. The data isn't included because its license is unclear.

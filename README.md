# Tax Wealth Bot

![tests](https://github.com/zeyanjesani/tax-wealth-bot/actions/workflows/tests.yml/badge.svg)

Reads a person's tax forms, finds legal ways to cut their tax bill, explains each one in plain English, and invests the money saved. A trained model reads the forms, a rule engine checked against the IRS's own tables does the tax math, and the stock-picking signals are backtested on real data, with the results reported honestly.

![demo](docs/demo.gif)

## Results at a glance

| Part | Result |
|---|---|
| Tax engine | Matches every row of the IRS 2026 rate tables (Rev. Proc. 2025-32) to the cent |
| Example $2M client | $146,434.74 of federal tax saved with 6 legal strategies. Deferring pay postpones another $111,525.00, which is shown separately and never counted as saved |
| ML form reader | 100.00% of boxes read right on new forms, 87.08% with wording it never saw, 87.82% on blurry scans. The rule-based reader gets 44.31%, 4.46% and 32.05% |
| News stock picker (2.4 million articles, tested on 2013–2025) | **Failed all four pre-set rules, so it is switched off.** It earned 12.13% a year vs. 14.80% for the S&P 500. Version 2 (FinBERT, 80% index, 13-month holds) also failed: its picks beat only 30 of 100 random pickers. See `news_picker_lab/` |
| Older signals (2009–2016 backtest) | **No signal beat buy-and-hold.** The bot's hand-tuned rule turned $10,000 into $8,011, while the S&P 500 turned it into $23,955 |

## How it fits together

```mermaid
flowchart LR
    subgraph Read["1. Read documents"]
        D[W-2, 1099s, 1098,<br/>receipts: PDF or photo] --> R{Reader}
        R -->|rules| RX[regex + OCR]
        R -->|--ml| ML[trained model<br/>form_ai/]
        R -->|--ai| AI[Claude API]
    end
    subgraph Tax["2. Tax engine"]
        C[client profile] --> E[tax_optimizer.py<br/>brackets, cap gains, NIIT,<br/>SE tax, QBI, AMT, state]
        E --> A[advisor.py<br/>ranked ideas + report]
    end
    subgraph Invest["3. Invest the savings"]
        S[signals.py<br/>news + Reddit + momentum] --> P[portfolio.py<br/>100% VOO, picks are off]
        P --> B[broker.py<br/>paper / Alpaca]
    end
    RX & ML & AI --> C
    A -->|tax saved| P
    BT[backtest/<br/>walk-forward test] -.checks.-> S
```

## Quick start

```bash
pip install -r requirements.txt          # OCR also needs Tesseract: brew/apt install tesseract
python make_sample_data.py               # fake market data for --demo
python make_sample_docs.py               # fake tax forms for the $2M example client
python main.py --demo --docs docs/sample_2m        # read forms (rules), advise, invest
python main.py --demo --ml --docs docs/sample_2m   # same, with the trained form reader
python -m unittest test_bot.py                     # 50 tests
```

Or with Docker: `docker build -t tax-wealth-bot . && docker run --rm tax-wealth-bot`

## 1. Reading tax documents

`document_reader.py` works out which form each file is and pulls out the boxes. For example, it reads W-2 box 12 code D to see how much is already going into the 401(k). Three ways to read:

| Method | How | Best for |
|---|---|---|
| rules (default) | Regular expressions on PDF text, plus Tesseract OCR for photos | Clean, computer-made PDFs |
| `--ml` | Trained model (below) | Unusual wording, scans |
| `--ai` | Sends the file to the Claude API and gets back JSON (needs `ANTHROPIC_API_KEY`) | Anything messy |

Add an `answers.json` file for facts no form shows, such as age, health plan type and business expenses. See `docs/sample_2m/answers.json`.

### The ML form reader (`form_ai/`)

- **Training data:** `form_ai/synth.py` generates fake W-2, 1099-NEC/B/INT/DIV, 1098 and charity receipts in 4 layouts (inline, stacked, IRS-style grid, tight). The label wording varies, the number formats vary, and decoy boxes like Social Security wages sit right next to the real answers.
- **Model:** every dollar amount on the page becomes a candidate. It's described by the words to its left, above and right (character n-grams), plus where it sits and how it's formatted. A logistic regression decides which box each candidate is, or none. A separate TF-IDF classifier decides the form type.
- **Testing:** four test sets the model never trained on. Retrain with `python form_ai/train.py` (about 2 minutes).

| Test | ML: boxes right | Rules: boxes right |
|---|---|---|
| A. New forms, familiar wording | 100.00% | 44.31% |
| B. Label wording never seen in training | 87.08% | 4.46% |
| C. Blurry, rotated scans read with OCR | 87.82% | 32.05% |
| D. A whole layout style left out of training | 56.75% | 10.73% |

Limits: the training forms are generated, so test A is easy. Test D shows the real weakness: a layout the model never saw. Adding real (blanked-out) forms to training is the next step. Full breakdown in `form_ai/results.md`.

## 2. The tax engine

`tax_optimizer.py` uses only mainstream, legal strategies, and checks every amount against the 2026 rule:

| Strategy | Rule the code enforces |
|---|---|
| Pre-tax 401(k) | $24,500 (+$8,000 at 50+, +$11,250 at 60–63), never above wages. Catch-up money is left out for people who earned over $150,000 last year, because it must go in as Roth |
| HSA | $4,400 self / $8,750 family (+$1,000 at 55+), only with a high-deductible plan |
| Solo 401(k) / SEP | 20% of business profit after half the self-employment tax, max $72,000. Held to 6% of pay if a cash balance plan is also used |
| Cash balance plan | Needs business income. Age-based ceiling; the real number comes from an actuary |
| Deferred compensation | Up to the employer plan's limit. Tax is postponed, not erased, so it is left out of the savings total and never invested |
| Donor-advised fund | Bunches several years of giving. 0.5%-of-AGI floor and 60% cap applied |
| Tax-loss harvesting | Only real losses. Offsets gains, then up to $3,000 of ordinary income ($1,500 if filing separately) |

Filing statuses: single, married filing jointly, head of household (`hoh`) and married filing separately (`mfs`).

Tax credits: child tax credit (with the refundable part), other dependents, college (American Opportunity and Lifetime Learning, one student), and foreign tax up to the no-Form-1116 limit. The earned income and child care credits are not included.

It also calculates: long-term gains at 0/15/20%, the 3.8% net investment income tax, self-employment tax, the 0.9% extra Medicare tax, the 20% QBI deduction (with service-business and wage limits, and the 2026 $400 minimum), the AMT (incentive stock options trigger it), the SALT cap phase-down, the 2026 trim on itemized deductions in the 37% bracket, and a state tax estimate.

`advisor.py` compares what the person already does with what the law allows, then writes `reports/tax_report.md`. For each idea, it covers what it is, how to do it, the **deadline**, the catch, and the dollars saved. It also includes a pre-tax vs. Roth comparison and the expected refund or amount owed.

## 3. Investing the savings and testing the signals

Only the tax saved gets invested, and all of it goes to an S&P 500 fund (VOO).

### Why the stock picker is off

`news_picker_lab/` trains a text model on 2.4 million company news articles and tests it on 13 years it never saw. The pass rules were written down first. It failed all four, so `PICK_STOCKS = False` in `config.py`.

Version 2 used FinBERT on 676,595 headlines, kept 80% in the index and held each stock 13 months. Its news scores had no link to later returns, so it stays off too (`news_picker_lab/v2/RESULTS_V2.md`).

![news picker vs S&P 500](news_picker_lab/results/news_picker_vs_sp500.png)

The live signals are still scored and logged as an experiment. If picks were turned on, up to 20% would follow UP signals (at most 5% per stock, and never shorting). Signals combine news sentiment (VADER, or FinBERT via `SENTIMENT_MODEL`), Reddit sentiment and price momentum.

### Backtest (`backtest/run_backtest.py`)

Uses real data: 2007–2016 daily S&P 500 prices and the top 25 daily Reddit r/worldnews headlines (sources in `backtest/data/SOURCES.md`). The test is walk-forward: train on the past, predict the next month, retrain and repeat, with a 0.05% cost per trade.

![backtest](backtest/results/equity_curves.png)

| Strategy | Per year | Sharpe | Accuracy |
|---|---|---|---|
| Buy and hold | 13.16% | 0.79 | 54.58% |
| Text model (TF-IDF on headlines) | 11.05% | 0.71 | 53.96% |
| Logistic regression (sentiment + price features) | 9.50% | 0.63 | 54.01% |
| XGBoost (same features) | 7.51% | 0.54 | 52.33% |
| Momentum only | 3.06% | 0.32 | 49.80% |
| Bot rule (hand weights) | −3.09% | −0.46 | 45.59% |

**What this means:** none of these models predicted next-day moves better than always guessing "up" (54.58%). The hand-tuned rule did worst. World headlines lean negative, so it sat in cash 84% of the time during a bull market. The live bot logs every prediction (`python main.py --score`) so its real accuracy can be measured. This test used index-level world news; `news_picker_lab/` repeats it with company news, and the answer was the same.

## Paper trading vs. real trading

Set `BROKER_MODE` in `config.py` to `"paper"` (fake money on disk), `"alpaca_paper"` or `"alpaca_live"`, then set `ALPACA_API_KEY` / `ALPACA_SECRET_KEY`. Only use live mode with your own money. Managing other people's investments requires registering as an investment adviser.

## Automation

- `.github/workflows/tests.yml`: runs the tests, both demos and a model retrain on every push.
- `.github/workflows/daily_signals.yml`: scores the watchlist with live data and commits the signal log. It only runs when started by hand from the Actions tab. Add `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET` and optionally `NEWSAPI_KEY` as repo secrets.

## Project layout

```
main.py               run everything (see --help)
config.py             every tax limit, rate and setting in one place
tax_optimizer.py      tax engine
advisor.py            plain-English savings advice + report
document_reader.py    reads tax forms (rules / ML / Claude API)
form_ai/              synthetic forms, features, training, trained model
signals.py            news + Reddit + momentum signals (VADER or FinBERT)
data_sources.py       Reddit, NewsAPI / Yahoo news, prices
portfolio.py          how the savings get split
broker.py             paper trading or Alpaca
signal_log.py         logs predictions and scores them later
news_picker_lab/      two news stock-picker experiments: rules, code, results
backtest/             historical data, walk-forward backtest, results
tools/                demo GIF maker
test_bot.py           50 unit tests
```

## Ideas for later

- Train the form reader on real, blanked-out forms, and try LayoutLMv3.
- Real state tax brackets for the biggest states.
- A web app (FastAPI) and cloud deployment.

This is a learning project, not tax or investment advice. Have a CPA review anything before filing.

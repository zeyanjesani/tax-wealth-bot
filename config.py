# config.py
# All the numbers the program depends on, in one place.
# Tax figures are the 2026 IRS limits (IRS Rev. Proc. 2025-32, Notice 2025-67).
# Update these every fall when the IRS publishes next year's numbers.

TAX_YEAR = 2026

# ---------- Federal income tax brackets ----------
# Each entry is (top of bracket, rate). The last bracket has no top.
BRACKETS = {
    "single": [
        (12400, 0.10),
        (50400, 0.12),
        (105700, 0.22),
        (201775, 0.24),
        (256225, 0.32),
        (640600, 0.35),
        (float("inf"), 0.37),
    ],
    "mfj": [
        (24800, 0.10),
        (100800, 0.12),
        (211400, 0.22),
        (403550, 0.24),
        (512450, 0.32),
        (768700, 0.35),
        (float("inf"), 0.37),
    ],
    # hoh = head of household
    "hoh": [
        (17700, 0.10),
        (67450, 0.12),
        (105700, 0.22),
        (201750, 0.24),
        (256200, 0.32),
        (640600, 0.35),
        (float("inf"), 0.37),
    ],
    # mfs = married filing separately
    "mfs": [
        (12400, 0.10),
        (50400, 0.12),
        (105700, 0.22),
        (201775, 0.24),
        (256225, 0.32),
        (384350, 0.35),
        (float("inf"), 0.37),
    ],
}

STANDARD_DEDUCTION = {"single": 16100, "mfj": 32200, "hoh": 24150, "mfs": 16100}

# ---------- Contribution limits (the legal maximums) ----------
LIMIT_401K = 24500            # employee pre-tax deferral
LIMIT_401K_CATCHUP_50 = 8000  # extra if age 50+
LIMIT_401K_CATCHUP_60 = 11250 # extra if age 60 to 63
# If last year's pay from the employer was above this, catch-up money must go in
# as Roth: allowed, but with no tax break now (Notice 2025-67)
ROTH_CATCHUP_WAGES = 150000
LIMIT_HSA_SELF = 4400
LIMIT_HSA_FAMILY = 8750
LIMIT_HSA_CATCHUP_55 = 1000
LIMIT_SEP_TOTAL = 72000       # overall cap on SEP / solo-401(k) employer money
SEP_RATE_OF_PROFIT = 0.20     # self-employed: 20% of profit after half the SE tax

# Cash balance (defined benefit) plan: the IRS caps the yearly BENEFIT at $290,000.
# The yearly contribution that funds it depends on age and must be set by an
# actuary. These are rough industry estimates, used only as a ceiling here.
CASH_BALANCE_MAX_BY_AGE = [(40, 130000), (45, 170000), (50, 230000), (55, 300000), (60, 400000)]
COMP_LIMIT = 360000               # max pay a retirement plan can count (2026)
SEP_RATE_WITH_DB_PLAN = 0.06      # with a cash balance plan, profit-sharing is held to 6% of pay

# Long-term capital gains rates (taxable income where each rate starts)
LTCG_BRACKETS = {
    "single": [(49450, 0.0), (545500, 0.15), (float("inf"), 0.20)],
    "mfj": [(98900, 0.0), (613700, 0.15), (float("inf"), 0.20)],
    "hoh": [(66200, 0.0), (579600, 0.15), (float("inf"), 0.20)],
    "mfs": [(49450, 0.0), (306850, 0.15), (float("inf"), 0.20)],
}
NIIT_RATE = 0.038                 # net investment income tax
NIIT_THRESHOLD = {"single": 200000, "mfj": 250000, "hoh": 200000, "mfs": 125000}
# Extra losses can offset up to $3,000 of salary ($1,500 if filing separately)
CAPITAL_LOSS_VS_ORDINARY = {"single": 3000, "mfj": 3000, "hoh": 3000, "mfs": 1500}

# Charitable giving rules starting 2026
CHARITY_FLOOR_RATE = 0.005        # first 0.5% of AGI in gifts isn't deductible
CHARITY_CASH_LIMIT = 0.60         # cash gifts deductible up to 60% of AGI
TOP_BRACKET_START = {"single": 640600, "mfj": 768700, "hoh": 640600, "mfs": 384350}
TOP_BRACKET_ITEMIZED_CUT = 2 / 37 # itemized deductions in the 37% bracket are worth 35%

# Self-employment tax (Social Security + Medicare for business owners)
SS_WAGE_BASE = 184500             # Social Security tax stops above this much pay (2026)
SE_EARNINGS_SHARE = 0.9235        # SE tax is charged on 92.35% of business profit
SE_SS_RATE = 0.124
SE_MEDICARE_RATE = 0.029
ADDITIONAL_MEDICARE_RATE = 0.009
ADDITIONAL_MEDICARE_THRESHOLD = {"single": 200000, "mfj": 250000, "hoh": 200000, "mfs": 125000}

# Qualified business income (QBI / Section 199A) deduction: 20% of business profit,
# limited for high earners. Above the range, "specified service" businesses
# (consulting, law, medicine, finance...) get nothing.
QBI_RATE = 0.20
QBI_THRESHOLD = {"single": 201750, "mfj": 403500, "hoh": 201750, "mfs": 201775}
QBI_PHASE_IN_RANGE = {"single": 75000, "mfj": 150000, "hoh": 75000, "mfs": 75000}
QBI_MINIMUM = 400                 # new in 2026, for $1,000+ of QBI from an active business
QBI_MINIMUM_INCOME = 1000

# Alternative minimum tax (a second tax calculation; you pay whichever is higher)
AMT_EXEMPTION = {"single": 90100, "mfj": 140200, "hoh": 90100, "mfs": 70100}
AMT_PHASEOUT_START = {"single": 500000, "mfj": 1000000, "hoh": 500000, "mfs": 500000}
AMT_PHASEOUT_RATE = 0.50
AMT_28_PERCENT_ABOVE = {"single": 244500, "mfj": 244500, "hoh": 244500, "mfs": 122250}

# SALT (state and local tax) deduction cap and its phase-down for high incomes
SALT_CAP = 40400
SALT_FLOOR = 10000
SALT_PHASEOUT_START = 505000
SALT_PHASEOUT_RATE = 0.30
SALT_SEPARATE_SHARE = 0.5         # filing separately: half the cap, half the floor, half the start

# ---------- Tax credits (subtracted from the tax itself) ----------
# Child tax credit and the $500 credit for other dependents
CHILD_CREDIT = 2200               # per child under 17
CHILD_CREDIT_REFUNDABLE = 1700    # most of each child's credit that can come back as a refund
OTHER_DEPENDENT_CREDIT = 500      # older children, parents...
CHILD_CREDIT_PHASEOUT = {"single": 200000, "mfj": 400000, "hoh": 200000, "mfs": 200000}
CHILD_CREDIT_CUT_PER_1000 = 50    # lose $50 for each $1,000 (or part) over the line
CHILD_REFUND_EARNED_FLOOR = 2500
CHILD_REFUND_RATE = 0.15          # refund grows by 15% of earned income above the floor

# Education credits: full below the first number, gone at the second.
# Not allowed when married filing separately, so "mfs" is left out on purpose.
EDUCATION_PHASEOUT = {"single": (80000, 90000), "mfj": (160000, 180000), "hoh": (80000, 90000)}
AOTC_REFUNDABLE_SHARE = 0.40      # American Opportunity: 40% can be refunded
LLC_RATE = 0.20                   # Lifetime Learning: 20% of up to $10,000
LLC_MAX_TUITION = 10000

# Foreign tax credit you can take without filing Form 1116
FOREIGN_TAX_CREDIT_MAX = {"single": 300, "mfj": 600, "hoh": 300, "mfs": 300}

# ---------- Investing rules ----------
# Most of the money goes into a broad index fund. Only a small slice
# is allowed to follow the Reddit + news signals. This keeps one bad
# prediction from hurting the client much.
CORE_FUND = "VOO"             # S&P 500 index fund
# The news stock picker failed its test (see news_picker_lab/RESULTS.md), so it
# is OFF and every dollar goes to the index fund. The signals are still scored
# and logged, as an experiment. Only turn this on after a picker passes.
PICK_STOCKS = False

# These only matter when PICK_STOCKS is True:
CORE_SHARE = 0.80             # 80% of new money goes to the core fund
SIGNAL_SHARE = 0.20           # 20% follows the sentiment signals
MAX_PER_STOCK = 0.05          # no single signal stock above 5% of the money
MIN_CONFIDENCE = 0.55         # ignore signals weaker than this

# Stocks the bot is allowed to look at
WATCHLIST = ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA", "JPM"]

# Reddit communities to read
SUBREDDITS = ["stocks", "investing", "wallstreetbets", "StockMarket"]

# Sentiment model: "vader" (fast, no download) or "finbert" (more accurate on
# financial text; needs `pip install transformers torch` and downloads the model)
SENTIMENT_MODEL = "vader"

# How much each source counts toward the final score (must add to 1.0)
WEIGHT_NEWS = 0.45
WEIGHT_REDDIT = 0.25
WEIGHT_MOMENTUM = 0.30

# Claude model used by document_reader.py --ai (needs ANTHROPIC_API_KEY)
CLAUDE_MODEL = "claude-sonnet-5-5"

# Where orders go: "paper" (fake money on disk), "alpaca_paper", or "alpaca_live".
# See broker.py before switching to live.
BROKER_MODE = "paper"

# Where the paper-trading account is saved
PAPER_LEDGER_FILE = "data/paper_account.json"
SIGNAL_LOG_FILE = "data/signal_log.csv"

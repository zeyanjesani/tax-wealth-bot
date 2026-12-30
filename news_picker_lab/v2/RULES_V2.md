# Stock picker version 2: plan set before scoring (2026-12-29)

**Four changes from version 1**
1. **Trade less:** each stock is held 13 months, so gains get the lower long-term tax rate.
2. **Start from the index:** 80% in the S&P 500 fund. Only 20% in good-news stocks: 4 new ones a month, about 52 in all.
3. **Smarter model:** FinBERT scores each headline from -1 to +1. A stock's score is the average over the last 63 trading days, pulled toward zero when there are few headlines. At least 3 headlines needed. FinBERT is used as it comes, not trained on our prices.
4. **Exact times:** only possible with live Alpaca news. The live version may only use news published before the moment it decides.

## Step 1: check on 2013-2025
We already saw how version 1 did on these years, so **this can't prove version 2 works.** It can only stop a bad idea. To move on, the 20% stock part must, after costs:
- beat at least 95 of 100 random pickers that follow the same trading rules, and
- the whole 80/20 mix must leave more money after taxes than the index fund alone.

One setup only. No changing the numbers above to make it pass.

## Step 2: live test with fake money
Only if step 1 passes. The code is locked, then tracked on new news against the index fund for at least 12 months. Stock picking stays off in the bot until then.

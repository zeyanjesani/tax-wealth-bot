# portfolio.py
# Decides how to split the tax savings across investments.
#
# Rule of thumb used by most real advisors: keep the core boring.
#   100% -> broad S&P 500 index fund (VOO), because the stock picker failed its test
# If config.PICK_STOCKS is turned on, up to 20% follows the Reddit + news signals.
# Any part of the 20% the signals can't confidently use goes back to VOO.
# DOWN signals are never shorted with client money; they're just skipped.

import config


def plan_orders(amount, signals, core_price):
    """
    amount     -> dollars to invest (the tax saved)
    signals    -> list from signals.scan_watchlist()
    core_price -> current price of the core index fund
    Returns (orders, notes). Each order is {"ticker", "dollars", "price", "reason"}.
    """
    if not config.PICK_STOCKS:
        order = {
            "ticker": config.CORE_FUND,
            "dollars": round(amount, 2),
            "price": core_price,
            "reason": "Index fund (stock picks are off: they failed testing)",
        }
        return [order], ["Signals are tracked as an experiment only. They don't move any money."]

    orders = []
    notes = []

    signal_budget = amount * config.SIGNAL_SHARE
    max_each = amount * config.MAX_PER_STOCK

    # Keep only confident UP signals
    picks = []
    for signal in signals:
        if signal["direction"] == "UP" and signal["confidence"] >= config.MIN_CONFIDENCE:
            picks.append(signal)
        elif signal["direction"] == "DOWN":
            notes.append(f"{signal['ticker']}: signal is DOWN ({signal['confidence']:.2f}), not buying.")
        else:
            notes.append(f"{signal['ticker']}: signal too weak ({signal['direction']}, {signal['confidence']:.2f}), skipping.")

    # Split the signal budget by how much stronger than a coin flip each pick is
    total_edge = 0.0
    for pick in picks:
        total_edge = total_edge + (pick["confidence"] - 0.50)

    spent_on_signals = 0.0
    for pick in picks:
        if total_edge <= 0:
            break
        share = (pick["confidence"] - 0.50) / total_edge
        dollars = signal_budget * share
        if dollars > max_each:
            dollars = max_each
        dollars = round(dollars, 2)
        if dollars < 1:
            continue
        orders.append({
            "ticker": pick["ticker"],
            "dollars": dollars,
            "price": pick["price"],
            "reason": f"UP signal, confidence {pick['confidence']:.2f}",
        })
        spent_on_signals = spent_on_signals + dollars

    # Everything else goes to the core index fund
    core_dollars = round(amount - spent_on_signals, 2)
    orders.insert(0, {
        "ticker": config.CORE_FUND,
        "dollars": core_dollars,
        "price": core_price,
        "reason": "Core index fund (plus any unused signal budget)",
    })

    return orders, notes

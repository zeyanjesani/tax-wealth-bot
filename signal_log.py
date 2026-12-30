# signal_log.py
# The only way to know if Reddit + news actually predicts anything is to
# write every prediction down and check it later. This file does both.
#
#   log_signals()   -> append today's predictions to data/signal_log.csv
#   score_signals() -> for predictions at least N days old, check whether
#                      the price today is above or below the prediction-day
#                      price, and report the hit rate.
# A hit rate near 50% means the signals are no better than a coin flip.

import csv
import os
from datetime import date, datetime

import data_sources

FIELDS = ["date", "ticker", "direction", "confidence", "score", "price"]


def log_signals(signals, log_file):
    folder = os.path.dirname(log_file)
    if folder:
        os.makedirs(folder, exist_ok=True)
    new_file = not os.path.exists(log_file)

    with open(log_file, "a", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=FIELDS)
        if new_file:
            writer.writeheader()
        for signal in signals:
            writer.writerow({
                "date": date.today().isoformat(),
                "ticker": signal["ticker"],
                "direction": signal["direction"],
                "confidence": signal["confidence"],
                "score": signal["score"],
                "price": signal["price"],
            })


def score_signals(log_file, days_later=5, demo=False):
    """Check UP/DOWN predictions that are at least `days_later` days old."""
    if not os.path.exists(log_file):
        return None

    checked = 0
    correct = 0
    with open(log_file) as file:
        for row in csv.DictReader(file):
            if row["direction"] == "HOLD" or not row["price"]:
                continue
            age = (date.today() - datetime.strptime(row["date"], "%Y-%m-%d").date()).days
            if age < days_later:
                continue

            # Compare the price on the prediction day with today's price
            prices = data_sources.get_closing_prices(row["ticker"], demo=demo, days=10)
            if len(prices) == 0:
                continue
            went_up = prices[-1] > float(row["price"])

            checked = checked + 1
            if (row["direction"] == "UP" and went_up) or (row["direction"] == "DOWN" and not went_up):
                correct = correct + 1

    if checked == 0:
        return {"checked": 0, "correct": 0, "hit_rate": None}
    return {"checked": checked, "correct": correct, "hit_rate": round(correct / checked, 2)}

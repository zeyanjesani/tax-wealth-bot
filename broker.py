# broker.py
# Where orders actually go. Every broker has the same three methods,
# so the rest of the program doesn't care which one it's talking to:
#     buy(ticker, dollars, price)
#     positions()
#     cash()
#
# Switching from paper trading to real trading later = change BROKER_MODE
# in config.py. Nothing else in the code has to change.
#
#   "paper"         -> PaperBroker: fake money, saved to a JSON file on disk
#   "alpaca_paper"  -> Alpaca's own paper account (real market, fake money)
#   "alpaca_live"   -> Alpaca with real money. Only for YOUR OWN account.
#                      Investing other people's money for them requires
#                      registering as an investment adviser (SEC / state).

import json
import os
from datetime import datetime


class PaperBroker:
    def __init__(self, ledger_file, starting_cash=0.0):
        self.ledger_file = ledger_file
        if os.path.exists(ledger_file):
            with open(ledger_file) as file:
                self.account = json.load(file)
        else:
            self.account = {"cash": starting_cash, "positions": {}, "trades": []}

    def deposit(self, dollars, note=""):
        self.account["cash"] = self.account["cash"] + dollars
        self.account["trades"].append({
            "time": datetime.now().isoformat(timespec="seconds"),
            "action": "DEPOSIT", "dollars": round(dollars, 2), "note": note,
        })
        self._save()

    def buy(self, ticker, dollars, price):
        if dollars > self.account["cash"] + 0.01:
            raise ValueError(f"Not enough cash to buy ${dollars:,.2f} of {ticker}")
        shares = dollars / price  # fractional shares, like most modern brokers

        positions = self.account["positions"]
        if ticker not in positions:
            positions[ticker] = {"shares": 0.0, "cost": 0.0}
        positions[ticker]["shares"] = positions[ticker]["shares"] + shares
        positions[ticker]["cost"] = positions[ticker]["cost"] + dollars

        self.account["cash"] = self.account["cash"] - dollars
        self.account["trades"].append({
            "time": datetime.now().isoformat(timespec="seconds"),
            "action": "BUY", "ticker": ticker, "dollars": round(dollars, 2),
            "price": round(price, 2), "shares": round(shares, 6),
        })
        self._save()
        return shares

    def positions(self):
        return self.account["positions"]

    def cash(self):
        return self.account["cash"]

    def _save(self):
        folder = os.path.dirname(self.ledger_file)
        if folder:
            os.makedirs(folder, exist_ok=True)
        with open(self.ledger_file, "w") as file:
            json.dump(self.account, file, indent=2)


class AlpacaBroker:
    """Real orders through Alpaca (pip install alpaca-py)."""

    def __init__(self, live=False):
        from alpaca.trading.client import TradingClient

        key = os.environ.get("ALPACA_API_KEY")
        secret = os.environ.get("ALPACA_SECRET_KEY")
        if not key or not secret:
            raise RuntimeError("Set ALPACA_API_KEY and ALPACA_SECRET_KEY first.")
        # paper=True talks to Alpaca's fake-money account
        self.client = TradingClient(key, secret, paper=not live)

    def deposit(self, dollars, note=""):
        # Real deposits happen through your bank, not through code.
        print(f"  [alpaca] Deposit ${dollars:,.2f} into the account through Alpaca's website.")

    def buy(self, ticker, dollars, price=None):
        from alpaca.trading.requests import MarketOrderRequest
        from alpaca.trading.enums import OrderSide, TimeInForce

        order = MarketOrderRequest(
            symbol=ticker,
            notional=round(dollars, 2),   # buy by dollar amount
            side=OrderSide.BUY,
            time_in_force=TimeInForce.DAY,
        )
        return self.client.submit_order(order)

    def positions(self):
        result = {}
        for position in self.client.get_all_positions():
            result[position.symbol] = {
                "shares": float(position.qty),
                "cost": float(position.cost_basis),
            }
        return result

    def cash(self):
        return float(self.client.get_account().cash)


def get_broker(mode, ledger_file):
    if mode == "paper":
        return PaperBroker(ledger_file)
    if mode == "alpaca_paper":
        return AlpacaBroker(live=False)
    if mode == "alpaca_live":
        return AlpacaBroker(live=True)
    raise ValueError(f"Unknown broker mode: {mode}")

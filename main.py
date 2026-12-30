# main.py
# Runs the whole pipeline for one client:
#   1. Save tax legally (tax_optimizer.py)
#   2. Read Reddit + news + prices for each watchlist stock (signals.py)
#   3. Plan how to invest the tax saved (portfolio.py)
#   4. Place the orders with the broker (broker.py) after you confirm
#   5. Log every prediction so you can check later if they were right
#
# Usage:
#   python main.py --demo                     # sample data, no API keys
#   python main.py --client clients/me.json   # live data
#   python main.py --score                    # how accurate were past signals?
#   python main.py --demo --docs docs/sample_2m   # read tax forms, explain how to save more

import argparse
import json
import os

import advisor
import broker as broker_module
import document_reader
import config
import data_sources
import portfolio
import signal_log
import signals as signals_module
import tax_optimizer


def money(amount):
    if abs(amount) < 0.005:
        amount = 0.0
    return f"${amount:,.2f}"


def print_tax_report(client, result):
    print("\n=== STEP 1: LEGAL TAX SAVINGS ===")
    print(f"Client: {client['name']}  ({client['filing_status']}, age {client['age']})")
    print(f"  {'Strategy':<40}{'Amount':>15}{'Tax saved':>14}")
    for row in result["breakdown"]:
        print(f"  {row['name']:<40}{money(row['amount']):>15}{money(row['tax_saved']):>14}")
    if result["tax_postponed"] > 0:
        print("  Postponed, not saved (taxed when it's paid out later):")
        deferred = result["contributions"]["nqdc"]
        print(f"  {'Deferred compensation':<40}{money(deferred):>15}{money(result['tax_postponed']):>14}")
    before, after = result["before"], result["after"]
    if after["credits"]["total"] > 0:
        print(f"  Tax credits: {money(before['credits']['total'])} before, {money(after['credits']['total'])} after")
    print(f"  Tax before: {money(before['tax'])}   (top bracket {before['top_rate']*100:.2f}%)")
    print(f"  Tax after:  {money(after['tax'])}   (top bracket {after['top_rate']*100:.2f}%)")
    print(f"  TAX SAVED:  {money(result['tax_saved'])}")
    if result["tax_postponed"] > 0:
        print(f"  (Not counted: {money(result['tax_postponed'])} that is only postponed.)")
    for note in result["rule_notes"]:
        print(f"  RULE: {note}")


def print_signals(signal_list):
    print("\n=== STEP 2: REDDIT + NEWS + MOMENTUM SIGNALS ===")
    print(f"  {'Ticker':<7}{'Signal':<7}{'Conf':>6}{'News':>7}{'Reddit':>8}{'Moment':>8}{'Posts':>7}{'News#':>7}")
    for s in signal_list:
        print(f"  {s['ticker']:<7}{s['direction']:<7}{s['confidence']:>6.2f}{s['news_score']:>7.2f}"
              f"{s['reddit_score']:>8.2f}{s['momentum_score']:>8.2f}{s['posts_read']:>7}{s['headlines_read']:>7}")
    print("  (Scores run -1 to +1. These are hints, not guarantees.)")


def print_orders(orders, notes):
    print("\n=== STEP 3: INVESTMENT PLAN ===")
    for order in orders:
        print(f"  BUY {money(order['dollars']):>12} of {order['ticker']:<6} @ {money(order['price'])}   {order['reason']}")
    for note in notes:
        print(f"  - {note}")


def read_documents(folder, method):
    """Read every tax form in a folder, explain how to save more, return the client."""
    answers_file = os.path.join(folder, "answers.json")
    with open(answers_file) as file:
        answers = json.load(file)

    method_names = {"rules": "rules + OCR", "ml": "trained ML model", "ai": "Claude API"}
    print(f"\n=== READING TAX DOCUMENTS in {folder} ({method_names[method]}) ===")
    documents = document_reader.read_folder(folder, method=method)
    for doc in documents:
        print(f"  {doc['form']:<9} {doc['file']}")
    client = document_reader.build_client(documents, answers)

    advice = advisor.advise(client)
    report = advisor.write_report(client, documents, advice)
    os.makedirs("reports", exist_ok=True)
    report_file = os.path.join("reports", "tax_report.md")
    with open(report_file, "w") as file:
        file.write(report)

    print("\n=== HOW TO SAVE MORE ===")
    print(f"  Tax with what you already do: {money(advice['tax_now'])} "
          f"({advisor.balance_words(advice['balance_now'])})")
    for number, idea in enumerate(advice["ready"], start=1):
        print(f"  {number}. {idea['name']:<40} save {money(idea['saving']):>13}")
    print(f"  Doing all of them saves {money(advice['extra_saving'])} more "
          f"-> tax {money(advice['tax_best'])} ({advisor.balance_words(advice['balance_best'])})")
    for idea in advice["postpone"]:
        print(f"  Not counted: {idea['name']} would postpone about {money(idea['saving'])}, not save it")
    for idea in advice["worth_asking"]:
        print(f"  ? {idea['name']}: could {advisor.saves_or_postpones(idea)} about {money(idea['saving'])}. {idea['question']}")
    print(f"  Full plain-English report: {report_file}")

    # From here on, use every strategy the person is ready for
    client["requested_contributions"] = None
    return client


def run(client, demo, auto_yes):
    # 1. Taxes
    tax_result = tax_optimizer.optimize(client, client.get("requested_contributions"))
    print_tax_report(client, tax_result)
    amount = tax_result["tax_saved"]
    if amount <= 0:
        print("\nNo tax saved, so nothing to invest.")
        return

    # 2. Signals
    signal_list = signals_module.scan_watchlist(demo=demo)
    print_signals(signal_list)
    signal_log.log_signals(signal_list, config.SIGNAL_LOG_FILE)

    # 3. Plan
    core_prices = data_sources.get_closing_prices(config.CORE_FUND, demo=demo)
    orders, notes = portfolio.plan_orders(amount, signal_list, core_prices[-1])
    print_orders(orders, notes)

    # 4. Execute
    print(f"\n=== STEP 4: PLACE ORDERS ({config.BROKER_MODE}) ===")
    if not auto_yes:
        answer = input("Place these orders? Type yes to continue: ")
        if answer.strip().lower() != "yes":
            print("Cancelled. Nothing was bought.")
            return

    account = broker_module.get_broker(config.BROKER_MODE, config.PAPER_LEDGER_FILE)
    account.deposit(amount, note=f"{config.TAX_YEAR} tax savings for {client['name']}")
    for order in orders:
        account.buy(order["ticker"], order["dollars"], order["price"])
        print(f"  Bought {money(order['dollars'])} of {order['ticker']}")

    print("\nHoldings now:")
    for ticker, position in account.positions().items():
        print(f"  {ticker:<6} {position['shares']:.4f} shares   cost {money(position['cost'])}")
    print(f"  Cash left: {money(account.cash())}")


def main():
    parser = argparse.ArgumentParser(description="Save tax legally, then invest the savings.")
    parser.add_argument("--client", default="clients/example_client.json")
    parser.add_argument("--demo", action="store_true", help="use sample data, no API keys needed")
    parser.add_argument("--yes", action="store_true", help="skip the confirm prompt")
    parser.add_argument("--score", action="store_true", help="check how accurate past signals were")
    parser.add_argument("--docs", help="folder of tax documents (W-2, 1099s, 1098, receipts) plus answers.json")
    parser.add_argument("--signals-only", action="store_true", help="just score the watchlist and log the signals")
    parser.add_argument("--ml", action="store_true", help="read documents with the trained model (form_ai/)")
    parser.add_argument("--ai", action="store_true", help="read documents with the Claude API instead of rules")
    args = parser.parse_args()

    if args.score:
        result = signal_log.score_signals(config.SIGNAL_LOG_FILE, demo=args.demo)
        if result is None or result["checked"] == 0:
            print("No predictions old enough to check yet. Run the bot for a week first.")
        else:
            print(f"Checked {result['checked']} predictions: {result['correct']} right, "
                  f"hit rate {result['hit_rate']:.2f} (0.50 = coin flip)")
        return

    if args.signals_only:
        signal_list = signals_module.scan_watchlist(demo=args.demo)
        print_signals(signal_list)
        signal_log.log_signals(signal_list, config.SIGNAL_LOG_FILE)
        print(f"Logged {len(signal_list)} signals to {config.SIGNAL_LOG_FILE}")
        return

    if args.docs:
        method = "ai" if args.ai else ("ml" if args.ml else "rules")
        client = read_documents(args.docs, method)
    else:
        with open(args.client) as file:
            client = json.load(file)
    run(client, args.demo, args.yes)


if __name__ == "__main__":
    main()

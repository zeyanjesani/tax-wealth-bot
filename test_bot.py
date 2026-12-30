# test_bot.py   Run: python -m unittest test_bot.py
import os
import tempfile
import unittest
from unittest import mock

import broker
import config
import portfolio
import tax_optimizer


def sample_client(**changes):
    client = {
        "name": "Test", "filing_status": "single", "age": 38,
        "wages": 350000, "business_profit": 60000,
        "state_local_taxes": 9000, "mortgage_interest": 14000, "yearly_charity": 5000,
        "has_hdhp": True, "hsa_coverage": "self",
    }
    client.update(changes)
    return client


class TaxTests(unittest.TestCase):
    def test_bracket_math_by_hand(self):
        # 382,000 taxable, single: worked out by hand = 102,469.25
        tax, top = tax_optimizer.tax_from_brackets(382000, "single")
        self.assertAlmostEqual(tax, 102469.25, places=2)
        self.assertEqual(top, 0.35)

    def test_savings_equal_contributions_times_rate(self):
        result = tax_optimizer.optimize(sample_client())
        # SEP: half the SE tax is 60,000 x 92.35% x 2.9% / 2 = 803.45, so 20% x 59,196.55 = 11,839.31
        # 24,500 + 4,400 + 11,839.31 = 40,739.31, all inside the 35% bracket.
        # A little extra: lower AGI shrinks the 0.5% charity floor (~$72), and
        # payroll HSA money skips the 0.9% extra Medicare tax ($39.60).
        self.assertAlmostEqual(result["tax_saved"], 40739.31 * 0.35 + 39.60 + 71.58, delta=1)

    def test_breakdown_adds_up(self):
        result = tax_optimizer.optimize(sample_client())
        total = sum(row["tax_saved"] for row in result["breakdown"])
        self.assertAlmostEqual(total, result["tax_saved"], places=1)

    def test_capital_gains_rates(self):
        # MFJ, $700k ordinary income: $100k of gains all at 20%
        self.assertAlmostEqual(tax_optimizer.capital_gains_tax(700000, 100000, "mfj"), 20000)
        # Single, $40k ordinary: first $9,450 of gains at 0%, rest at 15%
        self.assertAlmostEqual(tax_optimizer.capital_gains_tax(40000, 20000, "single"), (20000 - 9450) * 0.15)

    def test_harvest_saves_23_8_percent_for_top_earner(self):
        client = sample_client(filing_status="mfj", wages=1500000, business_profit=0,
                               long_term_gains=200000, harvestable_losses=60000)
        result = tax_optimizer.optimize(client, {"harvest": 60000})
        self.assertAlmostEqual(result["tax_saved"], 60000 * 0.238, delta=100)

    def test_cash_balance_limits_sep_to_6_percent(self):
        client = sample_client(business_profit=500000, wants_cash_balance=True)
        limits = tax_optimizer.legal_limits(client)
        self.assertAlmostEqual(limits["sep"], 360000 * 0.06)
        self.assertGreater(limits["cash_balance"], 0)

    def test_no_business_means_no_cash_balance(self):
        limits = tax_optimizer.legal_limits(sample_client(business_profit=0, wants_cash_balance=True))
        self.assertEqual(limits["cash_balance"], 0)

    def test_over_limit_request_is_capped(self):
        result = tax_optimizer.optimize(sample_client(), {"401k": 50000, "hsa": 0, "sep": 0})
        self.assertEqual(result["contributions"]["401k"], 24500)
        self.assertEqual(len(result["rule_notes"]), 1)

    def test_no_hdhp_means_no_hsa(self):
        result = tax_optimizer.optimize(sample_client(has_hdhp=False), {"401k": 0, "hsa": 4400, "sep": 0})
        self.assertEqual(result["contributions"]["hsa"], 0)

    def test_catch_up_at_50(self):
        limits = tax_optimizer.legal_limits(sample_client(age=52, wages=120000))
        self.assertEqual(limits["401k"], 32500)
        limits = tax_optimizer.legal_limits(sample_client(age=61, wages=120000))
        self.assertEqual(limits["401k"], 35750)

    def test_high_earner_catch_up_is_roth_so_not_counted(self):
        client = sample_client(age=52, wages=200000)
        self.assertEqual(tax_optimizer.legal_limits(client)["401k"], 24500)
        self.assertTrue(any("Roth" in note for note in tax_optimizer.optimize(client)["rule_notes"]))
        # The rule uses last year's pay when it's known, and exactly $150,000 is still fine
        client["prior_year_wages"] = 150000
        self.assertEqual(tax_optimizer.legal_limits(client)["401k"], 32500)

    def test_sep_uses_profit_after_half_the_se_tax(self):
        # 25,000 x 92.35% x 2.9% / 2 = 334.77 and wages use up part of the Social Security base:
        # 184,500 - 180,000 = 4,500 x 12.4% / 2 = 279.00, so 20% x 24,386.23 = 4,877.25
        limits = tax_optimizer.legal_limits(sample_client(wages=180000, business_profit=25000))
        self.assertAlmostEqual(limits["sep"], 4877.25, delta=0.01)

    def test_no_business_means_no_sep(self):
        limits = tax_optimizer.legal_limits(sample_client(business_profit=0))
        self.assertEqual(limits["sep"], 0)


class IrsTableTests(unittest.TestCase):
    """Tax at the top of each bracket must match the IRS's own 2026 table (Rev. Proc. 2025-32)."""

    SINGLE = [(12400, 1240), (50400, 5800), (105700, 17966), (201775, 41024),
              (256225, 58448), (640600, 192979.25)]
    MFJ = [(24800, 2480), (100800, 11600), (211400, 35932), (403550, 82048),
           (512450, 116896), (768700, 206583.50)]

    def test_single_table(self):
        for income, tax in self.SINGLE:
            self.assertAlmostEqual(tax_optimizer.tax_from_brackets(income, "single")[0], tax, places=2, msg=income)

    def test_mfj_table(self):
        for income, tax in self.MFJ:
            self.assertAlmostEqual(tax_optimizer.tax_from_brackets(income, "mfj")[0], tax, places=2, msg=income)

    def test_above_top_bracket(self):
        # IRS: $192,979.25 plus 37% of the excess over $640,600
        self.assertAlmostEqual(tax_optimizer.tax_from_brackets(700000, "single")[0],
                               192979.25 + 0.37 * (700000 - 640600), places=2)


class NewTaxPieceTests(unittest.TestCase):
    def test_self_employment_tax(self):
        # $100,000 profit, no other job: 100,000 x 92.35% x 15.3%
        client = sample_client(wages=0, business_profit=100000)
        se_tax, extra_medicare, half = tax_optimizer.self_employment_tax(client, {})
        self.assertAlmostEqual(se_tax, 100000 * 0.9235 * 0.153, places=2)
        self.assertAlmostEqual(half, se_tax / 2, places=2)
        self.assertEqual(extra_medicare, 0)

    def test_no_social_security_part_when_wages_above_base(self):
        client = sample_client(wages=300000, business_profit=100000)
        se_tax, _, _ = tax_optimizer.self_employment_tax(client, {})
        self.assertAlmostEqual(se_tax, 100000 * 0.9235 * 0.029, places=2)   # Medicare only

    def test_qbi_full_20_percent_below_threshold(self):
        client = sample_client(filing_status="single")
        self.assertAlmostEqual(tax_optimizer.qbi_deduction(client, 50000, 150000, 0), 10000)

    def test_qbi_service_business_gone_above_range(self):
        client = sample_client(filing_status="single", business_is_service=True)
        # Way above $201,750 + $75,000: only the new $400 minimum is left
        self.assertEqual(tax_optimizer.qbi_deduction(client, 50000, 400000, 0), 400)

    def test_qbi_halfway_through_range(self):
        client = sample_client(filing_status="single", business_is_service=True)
        # Halfway through the phase-in, two limits stack: only half the profit
        # counts (service business), and with no employee wages the wage limit
        # cuts what's left by half again: 20% x 25,000 x 0.5
        middle = 201750 + 37500
        self.assertAlmostEqual(tax_optimizer.qbi_deduction(client, 50000, middle, 0), 0.20 * 25000 * 0.5)

    def test_amt_kicks_in_with_stock_options(self):
        quiet = sample_client(filing_status="single", wages=200000, business_profit=0)
        options = sample_client(filing_status="single", wages=200000, business_profit=0, iso_spread=300000)
        self.assertEqual(tax_optimizer.compute_tax(quiet, {})["amt"], 0)
        self.assertGreater(tax_optimizer.compute_tax(options, {})["amt"], 50000)

    def test_state_tax_uses_rate(self):
        client = sample_client(state_tax_rate=0.05)
        result = tax_optimizer.compute_tax(client, {})
        self.assertAlmostEqual(result["state_tax"], result["agi"] * 0.05, places=2)

    def test_roth_vs_traditional(self):
        # Same rate now and later: identical result
        traditional, roth = tax_optimizer.roth_vs_traditional(10000, 0.24, 0.24, 30)
        self.assertAlmostEqual(traditional, roth, places=2)
        # Lower rate in retirement: traditional wins
        traditional, roth = tax_optimizer.roth_vs_traditional(10000, 0.37, 0.24, 30)
        self.assertGreater(traditional, roth)


class DeferredPayTests(unittest.TestCase):
    """Deferred pay postpones tax. It must never count as money saved."""

    def client(self, **changes):
        return sample_client(filing_status="mfj", wages=1500000, business_profit=0, **changes)

    def test_deferring_pay_does_not_change_tax_saved(self):
        without = tax_optimizer.optimize(self.client())
        with_deferral = tax_optimizer.optimize(self.client(nqdc_max=300000))
        self.assertEqual(with_deferral["tax_saved"], without["tax_saved"])
        self.assertGreater(with_deferral["tax_postponed"], 100000)
        self.assertNotIn("nqdc", [row["strategy"] for row in with_deferral["breakdown"]])

    def test_saved_plus_postponed_is_the_whole_drop(self):
        result = tax_optimizer.optimize(self.client(nqdc_max=300000))
        drop = result["before"]["tax"] - result["after"]["tax"]
        self.assertAlmostEqual(result["tax_saved"] + result["tax_postponed"], drop, delta=0.02)

    def test_advisor_keeps_it_out_of_the_total(self):
        import advisor
        with_plan = advisor.advise(self.client(nqdc_max=300000))
        without = advisor.advise(self.client())
        self.assertAlmostEqual(with_plan["extra_saving"], without["extra_saving"], places=2)
        self.assertEqual([i["key"] for i in with_plan["postpone"]], ["nqdc"])


class FilingStatusAndCreditTests(unittest.TestCase):
    """Expected numbers worked out by hand from the 2026 IRS tables."""

    def simple(self, status, wages, **changes):
        client = {"name": "T", "filing_status": status, "age": 35, "wages": wages, "business_profit": 0}
        client.update(changes)
        return client

    def test_head_of_household(self):
        # 100,000 - 24,150 = 75,850 taxable: 1,770 + 5,970 + 22% of 8,400
        tax = tax_optimizer.compute_tax(self.simple("hoh", 100000), {})["tax"]
        self.assertAlmostEqual(tax, 9588.00, places=2)

    def test_filing_separately_top_bracket(self):
        # 103,291.75 at $384,350, then 37%
        tax, top = tax_optimizer.tax_from_brackets(483900, "mfs")
        self.assertAlmostEqual(tax, 140125.25, places=2)

    def test_filing_separately_halves_salt_cap(self):
        self.assertAlmostEqual(tax_optimizer.salt_cap_for(200000, "mfs"), 20200)
        self.assertAlmostEqual(tax_optimizer.salt_cap_for(260000, "mfs"), 17950)
        self.assertAlmostEqual(tax_optimizer.salt_cap_for(900000, "mfs"), 5000)

    def test_child_credit_cancels_tax(self):
        tax = tax_optimizer.compute_tax(self.simple("hoh", 100000, children_under_17=2), {})["tax"]
        self.assertAlmostEqual(tax, 9588.00 - 4400, places=2)

    def test_child_credit_refund_is_capped(self):
        # $585 of tax wiped out, then $1,700 x 2 comes back
        tax = tax_optimizer.compute_tax(self.simple("hoh", 30000, children_under_17=2), {})["tax"]
        self.assertAlmostEqual(tax, -3400.00, places=2)

    def test_child_credit_phaseout_rounds_up(self):
        # $10,500 over the line counts as 11 steps of $50
        credits = tax_optimizer.compute_tax(self.simple("hoh", 210500, children_under_17=1), {})["credits"]
        self.assertAlmostEqual(credits["family"], 1650, places=2)

    def test_college_credit_halfway_through_phaseout(self):
        client = self.simple("single", 85000, education_credit="aotc", tuition_paid=4000)
        self.assertAlmostEqual(tax_optimizer.compute_tax(client, {})["credits"]["education"], 1250, places=2)

    def test_no_education_credit_filing_separately(self):
        client = self.simple("mfs", 60000, education_credit="aotc", tuition_paid=4000)
        self.assertEqual(tax_optimizer.compute_tax(client, {})["credits"]["education"], 0)

    def test_foreign_tax_credit_limit(self):
        credits = tax_optimizer.compute_tax(self.simple("single", 70000, foreign_tax_paid=500), {})["credits"]
        self.assertEqual(credits["foreign"], 300)

    def test_single_parent_matches_planner_page(self):
        client = self.simple("hoh", 95000, children_under_17=2, education_credit="llc", tuition_paid=3000)
        self.assertAlmostEqual(tax_optimizer.compute_tax(client, {})["tax"], 4088.00, places=2)
        self.assertAlmostEqual(tax_optimizer.compute_tax(client, {"401k": 8000, "hsa": 4000})["tax"], 1888.00, places=2)


class BacktestMathTests(unittest.TestCase):
    def test_buy_and_hold_compounding_and_drawdown(self):
        import pandas as pd
        from backtest.run_backtest import evaluate
        returns = pd.Series([0.10, -0.50, 0.20])          # +10%, -50%, +20%
        targets = (returns > 0).astype(int)
        result, equity = evaluate("hold", pd.Series([1.0, 1.0, 1.0]), returns, targets)
        # one trade (the first buy) costs 0.05%
        expected = (1.10 - 0.0005) * 0.50 * 1.20
        self.assertAlmostEqual(equity.iloc[-1], expected, places=6)
        self.assertAlmostEqual(result["max_drawdown"], -0.50, places=3)
        self.assertEqual(result["trades"], 1)

    def test_cash_earns_nothing(self):
        import pandas as pd
        from backtest.run_backtest import evaluate
        returns = pd.Series([0.05, -0.05, 0.05])
        result, equity = evaluate("cash", pd.Series([0.0, 0.0, 0.0]), returns, (returns > 0).astype(int))
        self.assertAlmostEqual(equity.iloc[-1], 1.0)


class PortfolioTests(unittest.TestCase):
    def make_signal(self, ticker, direction, confidence):
        return {"ticker": ticker, "direction": direction, "confidence": confidence, "price": 100.0}

    def test_picks_are_off_by_default(self):
        self.assertFalse(config.PICK_STOCKS)
        orders, _ = portfolio.plan_orders(10000, [self.make_signal("A", "UP", 0.99)], 500.0)
        self.assertEqual([(order["ticker"], order["dollars"]) for order in orders], [("VOO", 10000)])

    @mock.patch("config.PICK_STOCKS", True)
    def test_all_money_is_invested_and_caps_hold(self):
        signals = [self.make_signal("A", "UP", 0.90), self.make_signal("B", "DOWN", 0.90)]
        orders, notes = portfolio.plan_orders(10000, signals, 500.0)
        total = sum(order["dollars"] for order in orders)
        self.assertAlmostEqual(total, 10000, places=2)
        for order in orders[1:]:
            self.assertLessEqual(order["dollars"], 10000 * 0.05)
        self.assertNotIn("B", [order["ticker"] for order in orders])

    def test_no_signals_means_all_core(self):
        orders, _ = portfolio.plan_orders(5000, [], 500.0)
        self.assertEqual(len(orders), 1)
        self.assertEqual(orders[0]["dollars"], 5000)


class PaperBrokerTests(unittest.TestCase):
    def test_buy_and_save(self):
        path = os.path.join(tempfile.mkdtemp(), "acct.json")
        account = broker.PaperBroker(path)
        account.deposit(1000)
        account.buy("VOO", 500, 250)
        reopened = broker.PaperBroker(path)
        self.assertAlmostEqual(reopened.positions()["VOO"]["shares"], 2.0)
        self.assertAlmostEqual(reopened.cash(), 500)

    def test_cannot_overspend(self):
        account = broker.PaperBroker(os.path.join(tempfile.mkdtemp(), "a.json"))
        account.deposit(100)
        with self.assertRaises(ValueError):
            account.buy("VOO", 500, 250)


class DocumentReaderTests(unittest.TestCase):
    W2_TEXT = """Form W-2 Wage and Tax Statement 2026
Employer's name, address, and ZIP code
Test Corp
1 Wages, tips, other compensation 150,000.00
2 Federal income tax withheld 30,000.00
12a Code D 20,000.00
12b Code W 3,000.00"""

    def test_detects_and_reads_w2(self):
        import document_reader as reader
        self.assertEqual(reader.detect_form(self.W2_TEXT), "W-2")
        fields = reader.extract_w2(self.W2_TEXT)
        self.assertEqual(fields["box1_wages"], 150000)
        self.assertEqual(fields["box2_fed_withheld"], 30000)
        self.assertEqual(fields["box12"], {"D": 20000, "W": 3000})
        self.assertEqual(fields["employer"], "Test Corp")

    def test_negative_amounts_in_parentheses(self):
        import document_reader as reader
        self.assertEqual(reader.to_number("(1,250.00)"), -1250)

    def test_build_client_adds_back_401k_and_hsa(self):
        import document_reader as reader
        docs = [{"file": "w2", "form": "W-2", "fields": reader.extract_w2(self.W2_TEXT)}]
        client = reader.build_client(docs, {"filing_status": "single", "age": 30})
        self.assertEqual(client["wages"], 173000)
        self.assertEqual(client["current"]["401k"], 20000)
        self.assertEqual(client["federal_withheld"], 30000)


class AdvisorTests(unittest.TestCase):
    def test_suggests_maxing_401k_and_prices_it(self):
        import advisor
        client = sample_client(business_profit=0, has_hdhp=False)
        client["current"] = {"401k": 10000}
        advice = advisor.advise(client)
        idea = [i for i in advice["ready"] if i["key"] == "401k"][0]
        self.assertEqual(idea["extra"], 14500)
        self.assertAlmostEqual(idea["saving"], 14500 * 0.35, delta=60)

    def test_maxed_strategies_are_not_suggested(self):
        import advisor
        client = sample_client(business_profit=0, has_hdhp=False)
        client["current"] = {"401k": 24500}
        advice = advisor.advise(client)
        self.assertNotIn("401k", [i["key"] for i in advice["ready"]])
        self.assertIn("401k", [i["key"] for i in advice["maxed"]])

    def test_asks_about_hsa_when_no_hdhp(self):
        import advisor
        advice = advisor.advise(sample_client(has_hdhp=False))
        self.assertIn("hsa", [i["key"] for i in advice["worth_asking"]])


if __name__ == "__main__":
    unittest.main()

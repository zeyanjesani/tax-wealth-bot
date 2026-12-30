# advisor.py
# Looks at what a person is ALREADY doing (from their documents), compares it
# with what the law allows, and explains in plain English how to save more.
#
# Three kinds of advice:
#   1. Ready now      - they qualify, they're just not using it fully
#   2. Worth asking   - they'd qualify if something changes (e.g. switch to a
#                       high-deductible health plan, ask HR about deferred comp)
#   3. Already maxed  - nothing more to do
# Every dollar figure comes from re-running the real tax calculation.

import copy

import tax_optimizer as engine
from tax_optimizer import STRATEGY_ORDER, STRATEGY_NAMES, POSTPONE_ONLY, get


EXPLAIN = {
    "401k": {
        "deadline": "December 31: it has to come out of paychecks during the year.",
        "what": "Put more of your pay into your work 401(k) before tax.",
        "how": "Raise your contribution percentage in your employer's benefits portal. It applies to future paychecks, so do it early in the year.",
        "watch": "The money is taxed when you take it out in retirement, and early withdrawals before 59½ usually have a 10% penalty. If you are 50 or older and earned over $150,000 last year, the extra catch-up money must go in as Roth, so it is not in the numbers here.",
    },
    "hsa": {
        "deadline": "April 15 of the next year if you contribute directly; payroll contributions by December 31.",
        "what": "Put money into a health savings account. It goes in tax-free, grows tax-free and comes out tax-free for medical costs.",
        "how": "Contribute through payroll if your employer offers it (that also skips Social Security and Medicare tax), or directly at an HSA provider.",
        "watch": "Only allowed while you're on a high-deductible health plan.",
    },
    "sep": {
        "deadline": "The tax filing deadline, including extensions. A solo 401(k) employee deferral must be elected by December 31.",
        "what": "Open a solo 401(k) or SEP-IRA for your side business and put part of the profit in it.",
        "how": "Open one at any big brokerage (Fidelity, Schwab, Vanguard). A SEP can be opened and funded up to the tax filing deadline.",
        "watch": "Your work 401(k) and a solo 401(k) share one $24,500 employee limit. The profit-sharing part shown here is separate from that.",
    },
    "cash_balance": {
        "deadline": "A new plan can be adopted up to the tax filing deadline (including extensions), but plan it with the actuary well before.",
        "what": "Set up a cash balance pension plan for your business. It lets older, high-earning owners put away far more than a 401(k).",
        "how": "Hire a third-party plan administrator and an actuary. The actuary sets the exact yearly amount. Set it up before the end of the tax year.",
        "watch": "You're expected to fund it for at least 3 to 5 years, it costs a few thousand dollars a year to run, and you must cover any employees. Once it holds over $250,000 it files Form 5500-EZ every year.",
    },
    "nqdc": {
        "deadline": "Elected the year BEFORE the pay is earned. Too late for this year if enrollment has closed; plan it for next year.",
        "what": "Defer part of your salary or bonus through your employer's deferred compensation plan.",
        "how": "Elect the deferral during your employer's enrollment window, which is usually the year BEFORE the pay is earned.",
        "watch": "Tax is postponed, not erased; it's paid when the money comes out. Until then the money is an IOU from your employer, so if the company goes bankrupt you can lose it.",
    },
    "daf": {
        "deadline": "December 31: the money must be in the fund by then.",
        "what": "Give several years of planned charity at once through a donor-advised fund, so you can itemize big this year.",
        "how": "Open a donor-advised fund at a brokerage, put the money in this year, then recommend grants to charities over the next few years. Giving stock that went up in value instead of cash also avoids capital gains tax.",
        "watch": "In the years between, you'll take the standard deduction, so the savings over all the years together are smaller than this year's number. For top earners each dollar is worth 35%, not 37%, starting 2026.",
    },
    "harvest": {
        "deadline": "December 31: the sale must happen inside the tax year.",
        "what": "Sell investments that are down to cancel out gains you already took.",
        "how": "Sell the losing positions before December 31, then buy something similar (not identical) so you stay invested.",
        "watch": "Wash-sale rule: if you buy the same or a substantially identical investment within 30 days before or after, the loss doesn't count.",
    },
}


def tax_of(client, moves):
    return engine.compute_tax(client, moves)["tax"]


def advise(client):
    current = dict(client.get("current", {}))
    for key in STRATEGY_ORDER:
        current.setdefault(key, 0)

    limits = engine.legal_limits(client)
    tax_none = tax_of(client, {})
    tax_now = tax_of(client, current)

    # Pay they already defer lowers this year's tax, but it isn't a saving
    current_real = dict(current)
    for key in POSTPONE_ONLY:
        current_real[key] = 0
    tax_now_real = tax_of(client, current_real)

    ready, postpone, worth_asking, maxed = [], [], [], []

    for key in STRATEGY_ORDER:
        have = current[key]
        can = limits[key]
        if can > have + 1:
            moves = dict(current)
            moves[key] = can
            saving = tax_now - tax_of(client, moves)
            idea = {"key": key, "name": STRATEGY_NAMES[key], "now": have,
                    "possible": can, "extra": can - have, "saving": saving}
            if key in POSTPONE_ONLY:
                postpone.append(idea)
            else:
                ready.append(idea)
        elif can > 0:
            maxed.append({"key": key, "name": STRATEGY_NAMES[key], "now": have})

    worth_asking = what_if_ideas(client, current, tax_now, limits)

    # Doing everything that's ready now at once
    best_moves = dict(current)
    for idea in ready:
        best_moves[idea["key"]] = idea["possible"]
    tax_best = tax_of(client, best_moves)

    paid = get(client, "federal_withheld", 0) + get(client, "estimated_payments", 0)

    ready.sort(key=lambda idea: idea["saving"], reverse=True)
    return {
        "tax_with_nothing": tax_none,
        "tax_now": tax_now,
        "already_saving": tax_none - tax_now_real,
        "already_postponed": tax_now_real - tax_now,
        "tax_best": tax_best,
        "extra_saving": tax_now - tax_best,
        "ready": ready,
        "postpone": postpone,           # deferred pay: shown apart, never added to savings
        "worth_asking": worth_asking,
        "maxed": maxed,
        "paid": paid,
        "balance_now": paid - tax_now,      # positive = refund, negative = owe
        "balance_best": paid - tax_best,
    }


def roth_note(client):
    """Pre-tax vs Roth: depends on tax rate now vs in retirement."""
    rate_now = engine.compute_tax(client, dict(client.get("current", {})))["top_rate"]
    rate_later = get(client, "retirement_tax_rate", 0.24)
    years = max(5, 65 - client["age"])
    traditional, roth = engine.roth_vs_traditional(10000, rate_now, rate_later, years)
    better = "pre-tax (traditional)" if traditional >= roth else "Roth"
    return (f"- **Pre-tax or Roth?** You're in the {rate_now * 100:.2f}% bracket now. If you expect "
            f"{rate_later * 100:.2f}% in retirement, $10,000.00 of pay put in today is worth "
            f"{money(traditional)} after tax at 65 as pre-tax, or {money(roth)} as Roth (7% a year), "
            f"so {better} wins. If you expect a higher rate later, Roth wins.")


def what_if_ideas(client, current, tax_now, limits):
    """Strategies the person doesn't qualify for YET, priced with a 'what if'."""
    ideas = []

    def saving_if(changed_client, key, amount):
        moves = dict(current)
        moves[key] = amount
        return tax_now - tax_of(changed_client, moves)

    if limits["hsa"] == 0:
        coverage = "family" if client["filing_status"] == "mfj" else "self"
        trial = copy.deepcopy(client)
        trial["has_hdhp"] = True
        trial["hsa_coverage"] = coverage
        amount = engine.legal_limits(trial)["hsa"]
        ideas.append({"key": "hsa", "name": STRATEGY_NAMES["hsa"],
                      "question": f"Can you switch to a high-deductible health plan at open enrollment? A {coverage} HSA would allow ${amount:,.2f} a year.",
                      "saving": saving_if(trial, "hsa", amount)})

    if limits["cash_balance"] == 0 and client["business_profit"] > 50000:
        trial = copy.deepcopy(client)
        trial["wants_cash_balance"] = True
        trial_limits = engine.legal_limits(trial)
        moves = dict(current)
        moves["cash_balance"] = trial_limits["cash_balance"]
        moves["sep"] = trial_limits["sep"]
        saving = tax_now - tax_of(trial, moves)
        ideas.append({"key": "cash_balance", "name": STRATEGY_NAMES["cash_balance"],
                      "question": f"Your business makes ${client['business_profit']:,.2f}. Are you willing to commit to funding a pension plan for several years? About ${trial_limits['cash_balance']:,.2f} a year at your age (the solo 401(k) profit-sharing would drop to ${trial_limits['sep']:,.2f}).",
                      "saving": saving})

    if limits["nqdc"] == 0 and client["wages"] > 300000:
        trial_amount = round(client["wages"] * 0.10, -3)
        trial = copy.deepcopy(client)
        trial["nqdc_max"] = trial_amount
        ideas.append({"key": "nqdc", "name": STRATEGY_NAMES["nqdc"],
                      "question": f"Ask HR whether there's a deferred compensation plan. Deferring 10% of pay (${trial_amount:,.2f}) would postpone this much tax.",
                      "saving": saving_if(trial, "nqdc", trial_amount)})

    if limits["daf"] == 0 and get(client, "yearly_charity", 0) > 0:
        trial = copy.deepcopy(client)
        trial["bunch_years"] = 3
        amount = engine.legal_limits(trial)["daf"]
        ideas.append({"key": "daf", "name": STRATEGY_NAMES["daf"],
                      "question": f"You give about ${client['yearly_charity']:,.2f} a year. Would you put 3 years of giving (${amount + client['yearly_charity']:,.2f}) into a donor-advised fund now?",
                      "saving": saving_if(trial, "daf", amount)})

    total_gains = get(client, "long_term_gains", 0) + get(client, "short_term_gains", 0)
    if limits["harvest"] == 0 and total_gains > 0:
        trial = copy.deepcopy(client)
        trial["harvestable_losses"] = 10000
        ideas.append({"key": "harvest", "name": STRATEGY_NAMES["harvest"],
                      "question": f"You sold ${total_gains:,.2f} of gains this year. Check your brokerage for positions that are down. Every $10,000.00 of losses sold saves about this much.",
                      "saving": saving_if(trial, "harvest", 10000)})

    ideas.sort(key=lambda idea: idea["saving"], reverse=True)
    return ideas


# ---------------- turning advice into words ----------------

def money(amount):
    if abs(amount) < 0.005:
        amount = 0.0
    return f"${amount:,.2f}"


def saves_or_postpones(idea):
    if idea["key"] in POSTPONE_ONLY:
        return "postpone"
    return "save"


def balance_words(balance):
    if balance >= 0:
        return f"refund of about {money(balance)}"
    return f"you'd owe about {money(-balance)}"


def write_report(client, documents, advice):
    """Plain-English report as Markdown text (also fine to print)."""
    lines = []
    lines.append(f"# Tax savings report: {client['name']}")
    lines.append("")
    lines.append("## Documents read")
    for doc in documents:
        shown = {k: v for k, v in doc["fields"].items() if v not in (0, 0.0, "", {})}
        lines.append(f"- **{doc['form']}** from `{doc['file']}`: {shown}")
    lines.append("")
    lines.append("Check these numbers against the real forms before relying on anything below.")
    lines.append("")

    lines.append("## Where you stand")
    lines.append(f"- Federal tax with no strategies: {money(advice['tax_with_nothing'])}")
    lines.append(f"- Federal tax with what you already do: {money(advice['tax_now'])} "
                 f"(you're already saving {money(advice['already_saving'])})")
    if advice["already_postponed"] > 0:
        lines.append(f"  - Another {money(advice['already_postponed'])} is postponed by pay you already defer. "
                     "You'll owe tax on it later, so it isn't counted as saved.")
    detail = engine.compute_tax(client, dict(client.get("current", {})))
    lines.append(f"  - Income tax {money(detail['ordinary_tax'] + detail['gains_tax'])}, "
                 f"self-employment tax {money(detail['se_tax'])}, extra Medicare {money(detail['additional_medicare'])}, "
                 f"investment income tax {money(detail['niit'])}, AMT {money(detail['amt'])}, "
                 f"state (estimate) {money(detail['state_tax'])}")
    if detail["credits"]["total"] > 0:
        lines.append(f"  - Tax credits: children and dependents {money(detail['credits']['family'])}, "
                     f"education {money(detail['credits']['education'])}, foreign tax {money(detail['credits']['foreign'])}")
    if detail["qbi_deduction"] > 0:
        lines.append(f"  - Includes a {money(detail['qbi_deduction'])} business income (QBI) deduction")
    lines.append(f"- Tax already paid through withholding and estimated payments: {money(advice['paid'])}, "
                 f"so right now: {balance_words(advice['balance_now'])}")
    lines.append("")

    lines.append(f"## Ways to save more: {money(advice['extra_saving'])} if you do all of them")
    if not advice["ready"]:
        lines.append("You're already using every strategy you qualify for.")
    for number, idea in enumerate(advice["ready"], start=1):
        text = EXPLAIN[idea["key"]]
        lines.append(f"### {number}. {idea['name']}: save {money(idea['saving'])}")
        if idea["now"] > 0:
            lines.append(f"You put in {money(idea['now'])} now; the legal limit for you is {money(idea['possible'])}, "
                         f"so you can add {money(idea['extra'])}.")
        else:
            lines.append(f"Amount: {money(idea['possible'])}.")
        lines.append(f"- **What it is:** {text['what']}")
        lines.append(f"- **How to do it:** {text['how']}")
        lines.append(f"- **Deadline:** {text['deadline']}")
        lines.append(f"- **Watch out:** {text['watch']}")
        if idea["key"] == "401k":
            lines.append(roth_note(client))
        lines.append("")
    lines.append(f"With all of these: tax {money(advice['tax_best'])}, {balance_words(advice['balance_best'])}.")
    lines.append("")

    if advice["postpone"]:
        lines.append("## Postponing tax (not a saving)")
        for idea in advice["postpone"]:
            text = EXPLAIN[idea["key"]]
            lines.append(f"- **{idea['name']}:** deferring {money(idea['extra'])} more would move about "
                         f"{money(idea['saving'])} of tax to a later year. It is not in the total above.")
            lines.append(f"- **How to do it:** {text['how']}")
            lines.append(f"- **Deadline:** {text['deadline']}")
            lines.append(f"- **Watch out:** {text['watch']}")
        lines.append("")

    if advice["worth_asking"]:
        lines.append("## Worth asking about")
        for idea in advice["worth_asking"]:
            lines.append(f"- **{idea['name']}** (could {saves_or_postpones(idea)} about {money(idea['saving'])}): {idea['question']}")
        lines.append("")

    if advice["maxed"]:
        lines.append("## Already maxed out")
        for idea in advice["maxed"]:
            lines.append(f"- {idea['name']}: {money(idea['now'])}")
            if idea["key"] == "401k":
                lines.append("  " + roth_note(client))
        lines.append("")

    lines.append("## Not included")
    lines.append("- State tax is a rough estimate from one effective rate, not the state's real brackets.")
    lines.append("- Employee Social Security and Medicare taken from paychecks (only the self-employed part and the extra 0.9% Medicare are counted).")
    lines.append("- This is an estimate built from your documents, not tax advice. Have a CPA review it before filing.")
    return "\n".join(lines)

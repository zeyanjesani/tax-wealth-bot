# tax_optimizer.py
# Figures out how much federal tax a client saves using LEGAL,
# IRS-approved strategies only. Every amount is checked against the
# official rule. If a request breaks a rule, it is cut down to the legal
# amount and the reason is written into `rule_notes`.
#
# Strategies (each one is mainstream and used by CPAs every day):
#   401k          pre-tax 401(k) at work
#   hsa           health savings account (needs a high-deductible plan)
#   sep           solo 401(k) / SEP profit-sharing on side-business profit
#   cash_balance  cash balance pension plan for the side business
#   nqdc          deferring part of salary/bonus through the employer's plan
#   daf           "bunching" several years of charity into a donor-advised fund
#   harvest       tax-loss harvesting: selling losing investments to cancel gains

import math

import config

STRATEGY_NAMES = {
    "401k": "Pre-tax 401(k)",
    "hsa": "Health savings account",
    "sep": "Solo 401(k) / SEP on business profit",
    "cash_balance": "Cash balance pension plan",
    "nqdc": "Deferred compensation (bonus deferral)",
    "daf": "Donor-advised fund (bunch charity)",
    "harvest": "Tax-loss harvesting",
}
STRATEGY_ORDER = ["401k", "hsa", "sep", "cash_balance", "nqdc", "daf", "harvest"]

# Deferred pay only moves tax to a later year. It is never counted as saved,
# so it never adds to the money the bot invests.
POSTPONE_ONLY = ["nqdc"]


def get(client, key, default=0):
    """Read an optional field from the client file."""
    value = client.get(key)
    if value is None:
        return default
    return value


# ---------------- basic tax pieces ----------------

def tax_from_brackets(taxable_income, filing_status):
    """Ordinary income tax: walk up the brackets, taxing each slice at its rate."""
    total_tax = 0.0
    bottom = 0.0
    top_rate = 0.0
    for bracket_top, rate in config.BRACKETS[filing_status]:
        if taxable_income > bottom:
            slice_top = min(taxable_income, bracket_top)
            total_tax = total_tax + (slice_top - bottom) * rate
            top_rate = rate
        bottom = bracket_top
    return total_tax, top_rate


def capital_gains_tax(ordinary_taxable, gains, filing_status):
    """Long-term gains sit ON TOP of ordinary income and use 0% / 15% / 20%."""
    tax = 0.0
    start = ordinary_taxable
    end = ordinary_taxable + gains
    bottom = 0.0
    for bracket_top, rate in config.LTCG_BRACKETS[filing_status]:
        low = max(start, bottom)
        high = min(end, bracket_top)
        if high > low:
            tax = tax + (high - low) * rate
        bottom = bracket_top
    return tax


def salt_cap_for(agi, filing_status="single"):
    """The SALT cap shrinks once income passes the phase-out start."""
    share = 1
    if filing_status == "mfs":
        share = config.SALT_SEPARATE_SHARE
    over = agi - config.SALT_PHASEOUT_START * share
    if over < 0:
        over = 0
    cap = config.SALT_CAP * share - over * config.SALT_PHASEOUT_RATE
    floor = config.SALT_FLOOR * share
    if cap < floor:
        cap = floor
    return cap


def cash_balance_ceiling(age):
    """Rough top contribution for this age (real number comes from an actuary)."""
    table = config.CASH_BALANCE_MAX_BY_AGE
    if age <= table[0][0]:
        return table[0][1]
    for i in range(len(table) - 1):
        age_low, amount_low = table[i]
        age_high, amount_high = table[i + 1]
        if age_low <= age <= age_high:
            share = (age - age_low) / (age_high - age_low)
            return amount_low + share * (amount_high - amount_low)
    return table[-1][1]


# ---------------- what the law allows ----------------

def catch_up_amount(age):
    """Extra 401(k) money allowed for older workers."""
    if 60 <= age <= 63:
        return config.LIMIT_401K_CATCHUP_60
    if age >= 50:
        return config.LIMIT_401K_CATCHUP_50
    return 0


def catch_up_must_be_roth(client):
    """The rule looks at LAST year's pay. If it isn't given, this year's pay stands in."""
    last_year = get(client, "prior_year_wages", client["wages"])
    return catch_up_amount(client["age"]) > 0 and last_year > config.ROTH_CATCHUP_WAGES


def legal_limits(client):
    """The most the IRS lets this client use for each strategy."""
    age = client["age"]
    wages = client["wages"]
    business = client["business_profit"]
    limits = {}

    # 401(k): yearly limit + catch-up, never more than pay.
    # High earners' catch-up money must be Roth, so it saves no tax now.
    k401 = config.LIMIT_401K
    if not catch_up_must_be_roth(client):
        k401 = k401 + catch_up_amount(age)
    limits["401k"] = min(wages, k401)

    # HSA: only with a high-deductible health plan
    if get(client, "has_hdhp", False):
        if get(client, "hsa_coverage", "self") == "family":
            hsa = config.LIMIT_HSA_FAMILY
        else:
            hsa = config.LIMIT_HSA_SELF
        if age >= 55:
            hsa = hsa + config.LIMIT_HSA_CATCHUP_55
    else:
        hsa = 0
    limits["hsa"] = hsa

    # Cash balance plan: needs business income; capped by age estimate and profit
    if get(client, "wants_cash_balance", False) and business > 0:
        cash_balance = min(cash_balance_ceiling(age), business * 0.75)
    else:
        cash_balance = 0
    limits["cash_balance"] = cash_balance

    # SEP / solo 401(k) profit-sharing. Pay counted is capped at COMP_LIMIT.
    # With a cash balance plan too, the combined-deduction rule holds it to 6% of pay.
    # Pay for a business owner = profit minus half the self-employment tax.
    half_se_tax = self_employment_tax(client, {})[2]
    earned = max(0, business - half_se_tax)
    if cash_balance > 0:
        sep = min(earned, config.COMP_LIMIT) * config.SEP_RATE_WITH_DB_PLAN
    else:
        sep = min(earned * config.SEP_RATE_OF_PROFIT, config.LIMIT_SEP_TOTAL)
    limits["sep"] = max(0, sep)

    # Deferred comp: only what the employer's plan allows
    limits["nqdc"] = min(get(client, "nqdc_max", 0), wages)

    # Donor-advised fund: bunch future years of giving into this year
    years = get(client, "bunch_years", 1)
    limits["daf"] = get(client, "yearly_charity", 0) * max(0, years - 1)

    # Tax-loss harvesting: only losses that really exist in the portfolio
    limits["harvest"] = get(client, "harvestable_losses", 0)

    return limits


# ---------------- extra taxes and deductions ----------------

def self_employment_tax(client, moves):
    """Social Security + Medicare on business profit (Schedule SE), plus the 0.9% extra Medicare tax."""
    status = client["filing_status"]
    se_earnings = max(0, client["business_profit"]) * config.SE_EARNINGS_SHARE
    if se_earnings < 400:              # under $400 of SE earnings: no SE tax
        se_earnings = 0
    ss_wages = min(client["wages"], config.SS_WAGE_BASE)
    ss_room = max(0, config.SS_WAGE_BASE - ss_wages)
    social_security = min(se_earnings, ss_room) * config.SE_SS_RATE
    medicare = se_earnings * config.SE_MEDICARE_RATE

    # Extra 0.9% Medicare on pay + SE earnings above the threshold.
    # HSA money through payroll isn't Medicare wages; 401(k) money still is.
    medicare_wages = client["wages"] - moves.get("hsa", 0)
    extra = max(0, medicare_wages + se_earnings - config.ADDITIONAL_MEDICARE_THRESHOLD[status])
    additional_medicare = extra * config.ADDITIONAL_MEDICARE_RATE

    se_tax = social_security + medicare
    return se_tax, additional_medicare, se_tax / 2   # half of SE tax is deductible


def qbi_deduction(client, qbi, taxable_before_qbi, net_capital_gain):
    """20% business income deduction, with the high-income limits."""
    status = client["filing_status"]
    if qbi <= 0:
        return 0.0
    original_qbi = qbi
    threshold = config.QBI_THRESHOLD[status]
    span = config.QBI_PHASE_IN_RANGE[status]
    over = max(0, taxable_before_qbi - threshold)
    phase = min(1.0, over / span)          # 0 = below threshold, 1 = fully phased in

    w2_wages = get(client, "business_w2_wages", 0)
    property_basis = get(client, "business_property_basis", 0)
    if get(client, "business_is_service", True):
        # Consulting, law, medicine, finance...: the deduction shrinks away
        share = 1 - phase
        qbi = qbi * share
        w2_wages = w2_wages * share
        property_basis = property_basis * share

    tentative = config.QBI_RATE * qbi
    wage_limit = max(0.5 * w2_wages, 0.25 * w2_wages + 0.025 * property_basis)
    if phase == 0:
        deduction = tentative
    elif tentative > wage_limit:
        deduction = tentative - (tentative - wage_limit) * phase
    else:
        deduction = tentative

    # Overall cap: 20% of taxable income minus long-term gains / qualified dividends
    cap = config.QBI_RATE * max(0, taxable_before_qbi - net_capital_gain)
    deduction = min(deduction, cap)

    if original_qbi >= config.QBI_MINIMUM_INCOME and get(client, "materially_participates", True):
        deduction = max(deduction, config.QBI_MINIMUM)
    return deduction


def alternative_minimum_tax(client, status, taxable_income, gains, deduction, deduction_type, salt_deducted, regular_tax):
    """Second tax system. Owed only if the 'tentative minimum tax' beats regular tax."""
    amti = taxable_income + get(client, "iso_spread", 0)   # exercising incentive stock options counts here
    if deduction_type == "standard":
        amti = amti + deduction        # no standard deduction under AMT
    else:
        amti = amti + salt_deducted    # no state/local tax deduction under AMT

    exemption = config.AMT_EXEMPTION[status] - config.AMT_PHASEOUT_RATE * max(0, amti - config.AMT_PHASEOUT_START[status])
    exemption = max(0, exemption)
    base = max(0, amti - exemption)

    gains_part = min(gains, base)
    ordinary_part = base - gains_part
    higher_rate_start = config.AMT_28_PERCENT_ABOVE[status]
    tentative = (0.26 * min(ordinary_part, higher_rate_start)
                 + 0.28 * max(0, ordinary_part - higher_rate_start))
    tentative = tentative + capital_gains_tax(ordinary_part, gains_part, status)
    return max(0, tentative - regular_tax)


# ---------------- tax credits ----------------

def education_credit(client, agi):
    """Returns (part that can only cancel tax, part that can be refunded)."""
    status = client["filing_status"]
    kind = get(client, "education_credit", "none")     # "aotc", "llc" or "none"
    tuition = get(client, "tuition_paid", 0)           # for one student
    if kind == "none" or status not in config.EDUCATION_PHASEOUT:
        return 0.0, 0.0

    full_until, gone_at = config.EDUCATION_PHASEOUT[status]
    share = (gone_at - agi) / (gone_at - full_until)
    share = max(0, min(1, share))

    if kind == "aotc":
        # First 4 years of college: 100% of the first $2,000, 25% of the next $2,000
        credit = min(tuition, 2000) + 0.25 * min(max(0, tuition - 2000), 2000)
        credit = credit * share
        refundable = credit * config.AOTC_REFUNDABLE_SHARE
        return credit - refundable, refundable

    credit = config.LLC_RATE * min(tuition, config.LLC_MAX_TUITION) * share
    return credit, 0.0


def tax_credits(client, agi, earned_income, income_tax):
    """
    Credits in the order Form 1040 uses them. Most can only bring income tax
    down to zero; parts of the child and college credits can be refunded.
    """
    status = client["filing_status"]
    tax_left = income_tax

    # 1. Foreign tax paid on dividends
    foreign = min(get(client, "foreign_tax_paid", 0), config.FOREIGN_TAX_CREDIT_MAX[status], tax_left)
    tax_left = tax_left - foreign

    # 2. Education
    education_limited, education_refund = education_credit(client, agi)
    education_used = min(education_limited, tax_left)
    tax_left = tax_left - education_used
    education = education_used + education_refund

    # 3. Children and other dependents
    children = get(client, "children_under_17", 0)
    others = get(client, "other_dependents", 0)
    family_credit = children * config.CHILD_CREDIT + others * config.OTHER_DEPENDENT_CREDIT
    over = max(0, agi - config.CHILD_CREDIT_PHASEOUT[status])
    family_credit = family_credit - math.ceil(over / 1000) * config.CHILD_CREDIT_CUT_PER_1000
    family_credit = max(0, family_credit)
    family_used = min(family_credit, tax_left)

    # Whatever didn't fit may be refunded, up to three separate limits
    unused = family_credit - family_used
    refund_cap = children * config.CHILD_CREDIT_REFUNDABLE
    earned_cap = max(0, earned_income - config.CHILD_REFUND_EARNED_FLOOR) * config.CHILD_REFUND_RATE
    family_refund = min(unused, refund_cap, earned_cap)
    family = family_used + family_refund

    return {"foreign": foreign, "education": education, "family": family,
            "total": foreign + education + family}


# ---------------- full tax calculation ----------------

def compute_tax(client, moves):
    """
    Total federal tax for a set of moves: income tax (ordinary + capital gains),
    NIIT, AMT, self-employment tax and extra Medicare tax. State tax is
    estimated separately with the client's state rate.
    """
    status = client["filing_status"]

    wages = client["wages"] - moves.get("401k", 0) - moves.get("hsa", 0) - moves.get("nqdc", 0)
    business = client["business_profit"]
    se_tax, additional_medicare, half_se = self_employment_tax(client, moves)
    business_deductions = moves.get("sep", 0) + moves.get("cash_balance", 0) + half_se

    # Investment gains, after harvested losses. Short-term gains count as
    # regular income; long-term gains get the lower rates.
    short_term = get(client, "short_term_gains", 0)
    gains = get(client, "long_term_gains", 0) - moves.get("harvest", 0)
    if gains < 0:
        short_term = short_term + gains   # leftover loss cancels short-term gains next
        gains = 0
    loss_vs_ordinary = 0
    if short_term < 0:
        loss_vs_ordinary = min(-short_term, config.CAPITAL_LOSS_VS_ORDINARY[status])
        short_term = 0

    interest = get(client, "interest", 0) + get(client, "ordinary_dividends_only", 0)
    qualified_dividends = get(client, "qualified_dividends", 0)

    ordinary_income = wages + business - business_deductions + short_term + interest - loss_vs_ordinary
    agi = ordinary_income + gains + qualified_dividends
    investment_income = gains + qualified_dividends + short_term + interest
    gains = gains + qualified_dividends   # qualified dividends use the same low rates

    # State income tax: a simple estimate with the client's effective state rate
    # (0 in Texas, Florida, Washington...). It also counts toward SALT below.
    state_tax = agi * get(client, "state_tax_rate", 0)

    # Itemized deductions
    salt = min(get(client, "state_local_taxes", 0) + state_tax, salt_cap_for(agi, status))
    charity_given = get(client, "yearly_charity", 0) + moves.get("daf", 0)
    charity = charity_given - agi * config.CHARITY_FLOOR_RATE
    charity = max(0, min(charity, agi * config.CHARITY_CASH_LIMIT))
    itemized = salt + get(client, "mortgage_interest", 0) + charity

    # 37% bracket: itemized deductions are trimmed by 2/37
    taxable_before = max(0, agi - itemized)
    over_top = taxable_before + itemized - config.TOP_BRACKET_START[status]
    if over_top > 0:
        itemized = itemized - config.TOP_BRACKET_ITEMIZED_CUT * min(itemized, over_top)

    standard = config.STANDARD_DEDUCTION[status]
    if itemized > standard:
        deduction, deduction_type = itemized, "itemized"
    else:
        deduction, deduction_type = standard, "standard"

    taxable_before_qbi = max(0, agi - deduction)

    # 20% business income deduction. Retirement contributions for the business
    # and half the SE tax reduce the profit that counts.
    qbi = business - business_deductions
    qbi_amount = qbi_deduction(client, qbi, taxable_before_qbi, min(gains, taxable_before_qbi))

    taxable = max(0, taxable_before_qbi - qbi_amount)
    ordinary_taxable = max(0, taxable - gains)
    gains_taxable = taxable - ordinary_taxable

    ordinary_tax, top_rate = tax_from_brackets(ordinary_taxable, status)
    gains_tax = capital_gains_tax(ordinary_taxable, gains_taxable, status)
    regular_tax = ordinary_tax + gains_tax

    salt_deducted = salt if deduction_type == "itemized" else 0
    amt = alternative_minimum_tax(client, status, taxable, gains_taxable, deduction, deduction_type,
                                  salt_deducted, regular_tax)

    niit_base = min(investment_income, max(0, agi - config.NIIT_THRESHOLD[status]))
    niit = niit_base * config.NIIT_RATE

    # Credits come off regular tax and AMT, but not NIIT or self-employment tax
    earned_income = max(0, wages + business - half_se)
    credits = tax_credits(client, agi, earned_income, regular_tax + amt)

    income_tax = regular_tax + amt + niit - credits["total"]
    federal = income_tax + se_tax + additional_medicare
    return {
        "agi": agi,
        "deduction": deduction,
        "deduction_type": deduction_type,
        "qbi_deduction": qbi_amount,
        "taxable_income": taxable,
        "ordinary_tax": ordinary_tax,
        "gains_tax": gains_tax,
        "amt": amt,
        "niit": niit,
        "credits": credits,
        "income_tax": income_tax,
        "se_tax": se_tax,
        "additional_medicare": additional_medicare,
        "federal_tax": federal,
        "state_tax": state_tax,
        "tax": federal + state_tax,     # what the strategies are measured against
        "top_rate": top_rate,
    }


def roth_vs_traditional(amount, rate_now, rate_retirement, years, growth=0.07):
    """
    Same paycheck cost both ways. Traditional: `amount` goes in pre-tax, taxed at
    withdrawal. Roth: you pay tax now, so only amount*(1-rate_now) goes in, then
    it comes out tax-free. Returns what you keep after tax in retirement.
    """
    grown = (1 + growth) ** years
    traditional = amount * grown * (1 - rate_retirement)
    roth = amount * (1 - rate_now) * grown
    return traditional, roth


def optimize(client, requested=None):
    """
    Apply the strategies. `requested` holds what the client wants for each one;
    leave it out to use the full legal amount of every strategy.
    Returns before/after tax, total savings, savings per strategy, and rule notes.
    """
    limits = legal_limits(client)
    rule_notes = []
    if requested is None:
        requested = dict(limits)

    final = {}
    for key in STRATEGY_ORDER:
        asked = requested.get(key, 0)
        allowed = limits[key]
        if asked > allowed:
            if key == "hsa" and not get(client, "has_hdhp", False):
                rule_notes.append("hsa: no high-deductible health plan, so HSA is not allowed. Set to $0.00.")
            else:
                rule_notes.append(f"{key}: asked for ${asked:,.2f}, legal limit is ${allowed:,.2f}. Capped.")
            asked = allowed
        final[key] = asked

    if catch_up_must_be_roth(client):
        rule_notes.append(f"401k: the extra ${catch_up_amount(client['age']):,.2f} catch-up must go in as Roth "
                          "at this pay, so it saves no tax now and isn't counted.")
    if client["filing_status"] == "hoh":
        if get(client, "children_under_17", 0) + get(client, "other_dependents", 0) == 0:
            rule_notes.append("head of household needs a qualifying child or relative. None is listed.")
    if get(client, "foreign_tax_paid", 0) > config.FOREIGN_TAX_CREDIT_MAX[client["filing_status"]]:
        rule_notes.append("foreign tax is above the no-Form-1116 limit, so only the first part is counted.")

    # Real savings leave out the strategies that only postpone tax
    real_moves = {}
    for key in STRATEGY_ORDER:
        if key not in POSTPONE_ONLY:
            real_moves[key] = final[key]

    before = compute_tax(client, {})
    after_real = compute_tax(client, real_moves)
    after = compute_tax(client, final)
    tax_saved = round(before["tax"] - after_real["tax"], 2)
    tax_postponed = round(after_real["tax"] - after["tax"], 2)

    # Savings from each strategy, added one at a time in order
    breakdown = []
    applied = {}
    previous_tax = before["tax"]
    for key in STRATEGY_ORDER:
        if key in POSTPONE_ONLY or final[key] <= 0:
            continue
        applied[key] = final[key]
        tax_now = compute_tax(client, applied)["tax"]
        breakdown.append({
            "strategy": key,
            "name": STRATEGY_NAMES[key],
            "amount": round(final[key], 2),
            "tax_saved": round(previous_tax - tax_now, 2),
        })
        previous_tax = tax_now

    return {
        "contributions": final,
        "limits": limits,
        "before": before,
        "after": after,
        "tax_saved": tax_saved,
        "tax_postponed": tax_postponed,       # deferred pay: owed later, not saved
        "breakdown": breakdown,
        "rule_notes": rule_notes,
    }

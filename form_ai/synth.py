# form_ai/synth.py
# Makes FAKE tax forms for training and testing the form-reading model.
#
# Real forms come in many layouts and wordings, so the generator varies:
#   - layout style: "inline" (label ... value on one line), "stacked" (value
#     under the label), "grid" (IRS-style boxes in two columns), "tight"
#     (value right after a short label)
#   - wording: several ways to write each label ("Wages, tips, other comp.")
#   - decoy numbers: other boxes that look similar (Social Security wages,
#     Medicare wages, state wages...) so the model must learn which is which
#   - number formats: "$1,234.56", "1234.56", "1,234.56"
#   - box order, spacing, font size, page position
#
# A form is a list of text items with positions. It can be drawn as a PDF
# (reportlab) or as a noisy "scanned" PNG (Pillow) for OCR tests.

import random

# Each field: list of label wordings. The LAST wording is held out for the
# "never seen" test, to check the model isn't just memorizing exact text.
FIELDS = {
    "W-2": {
        "box1_wages": ["1 Wages, tips, other compensation", "Box 1 Wages, tips, other comp.",
                       "1 Wages tips other comp", "WAGES, TIPS, OTHER COMPENSATION (box 1)",
                       "1 Total taxable wages and tips"],
        "box2_fed_withheld": ["2 Federal income tax withheld", "Box 2 Federal income tax withheld",
                              "2 Fed. income tax w/h", "FEDERAL INCOME TAX WITHHELD (box 2)",
                              "2 Federal tax withheld from pay"],
        "box12_D": ["12a Code D", "Box 12a D", "12a D", "12a CODE D", "12 Code D (401k deferral)"],
        "box12_W": ["12b Code W", "Box 12b W", "12b W", "12b CODE W", "12 Code W (HSA)"],
    },
    "1099-NEC": {
        "box1_nonemployee_comp": ["1 Nonemployee compensation", "Box 1 Nonemployee compensation",
                                  "1 Nonemployee comp.", "NONEMPLOYEE COMPENSATION (box 1)",
                                  "1 Compensation paid to non-employee"],
    },
    "1099-B": {
        "short_term_gain": ["Total short-term gain (loss)", "Short-term realized gain/loss total",
                            "Total short term gain or loss", "SHORT-TERM GAIN (LOSS) TOTAL",
                            "Net short-term capital gain or loss"],
        "long_term_gain": ["Total long-term gain (loss)", "Long-term realized gain/loss total",
                           "Total long term gain or loss", "LONG-TERM GAIN (LOSS) TOTAL",
                           "Net long-term capital gain or loss"],
    },
    "1099-INT": {
        "box1_interest": ["1 Interest income", "Box 1 Interest income", "1 Interest inc.",
                          "INTEREST INCOME (box 1)", "1 Taxable interest paid"],
    },
    "1099-DIV": {
        "box1a_total_dividends": ["1a Total ordinary dividends", "Box 1a Total ordinary dividends",
                                  "1a Total ord. dividends", "TOTAL ORDINARY DIVIDENDS (1a)",
                                  "1a Ordinary dividends, total"],
        "box1b_qualified_dividends": ["1b Qualified dividends", "Box 1b Qualified dividends",
                                      "1b Qualified divs", "QUALIFIED DIVIDENDS (1b)",
                                      "1b Dividends that qualify for lower rate"],
    },
    "1098": {
        "box1_mortgage_interest": ["1 Mortgage interest received from payer(s)/borrower(s)",
                                   "Box 1 Mortgage interest received", "1 Mortgage int. received",
                                   "MORTGAGE INTEREST RECEIVED (box 1)", "1 Interest paid on mortgage"],
        "box10_property_tax": ["10 Property tax paid", "Box 10 Real estate taxes",
                               "10 Prop. tax", "REAL ESTATE TAX PAID (box 10)", "10 Property taxes from escrow"],
    },
    "CHARITY": {
        "amount": ["Amount of cash contribution:", "Contribution amount:", "Gift amount",
                   "AMOUNT OF CONTRIBUTION", "Total donation received:"],
    },
}

# Numbers that look like answers but aren't (the model must learn to skip them)
DECOYS = {
    "W-2": ["3 Social security wages", "4 Social security tax withheld", "5 Medicare wages and tips",
            "6 Medicare tax withheld", "16 State wages, tips, etc.", "12c Code DD", "12d Code C",
            "Box 3 SS wages", "Box 5 Medicare wages"],
    "1099-NEC": ["4 Federal income tax withheld", "5 State tax withheld", "6 State/Payer's state no. income"],
    "1099-B": ["Total short-term proceeds", "Total long-term proceeds", "Total cost basis",
               "Wash sale loss disallowed", "Federal income tax withheld"],
    "1099-INT": ["3 Interest on U.S. Savings Bonds", "4 Federal income tax withheld",
                 "8 Tax-exempt interest", "2 Early withdrawal penalty"],
    "1099-DIV": ["2a Total capital gain distr.", "4 Federal income tax withheld",
                 "7 Foreign tax paid", "5 Section 199A dividends"],
    "1098": ["2 Outstanding mortgage principal", "5 Mortgage insurance premiums",
             "6 Points paid on purchase of principal residence", "3 Mortgage origination date"],
    "CHARITY": ["Value of goods or services received:", "Year-to-date giving:", "Pledge balance remaining:"],
}

TITLES = {
    "W-2": ["Form W-2 Wage and Tax Statement 2026", "W-2 Wage & Tax Statement 2026",
            "WAGE AND TAX STATEMENT (FORM W-2) 2026", "2026 Form W-2 Wage and Tax Statement"],
    "1099-NEC": ["Form 1099-NEC Nonemployee Compensation 2026", "1099-NEC 2026",
                 "FORM 1099-NEC NONEMPLOYEE COMPENSATION", "2026 Form 1099-NEC"],
    "1099-B": ["Form 1099-B Proceeds From Broker and Barter Exchange Transactions",
               "2026 Consolidated 1099-B Summary", "FORM 1099-B PROCEEDS FROM BROKER", "Tax Form 1099-B 2026"],
    "1099-INT": ["Form 1099-INT Interest Income 2026", "1099-INT 2026", "FORM 1099-INT INTEREST INCOME",
                 "2026 Form 1099-INT"],
    "1099-DIV": ["Form 1099-DIV Dividends and Distributions 2026", "1099-DIV 2026",
                 "FORM 1099-DIV DIVIDENDS AND DISTRIBUTIONS", "2026 Form 1099-DIV"],
    "1098": ["Form 1098 Mortgage Interest Statement 2026", "1098 Mortgage Interest 2026",
             "FORM 1098 MORTGAGE INTEREST STATEMENT", "2026 Form 1098"],
    "CHARITY": ["Contribution Receipt", "Thank you for your contribution", "Donation Receipt 2026",
                "Official Receipt for Your Gift"],
}

NAMES = ["Acme Tech Inc", "Northwind Consulting", "Blue Harbor Analytics", "Sample Brokerage Co",
         "Lone Star Lending", "Gulf Coast Community Fund", "Pioneer Data Labs", "Riverbend Bank",
         "Summit Health Partners", "Cypress Creek Capital"]

STYLES = ["inline", "stacked", "grid", "tight"]
PAGE_W, PAGE_H = 612, 792   # US letter in points


def random_amount(field, rng):
    if field in ("short_term_gain", "long_term_gain") and rng.random() < 0.3:
        return -round(rng.uniform(100, 80000), 2)
    if field == "box1_wages":
        return round(rng.uniform(20000, 2000000), 2)
    return round(rng.uniform(50, 400000), 2)


def format_amount(value, rng, style_choice=None):
    choice = style_choice if style_choice is not None else rng.randint(0, 3)
    negative = value < 0
    value = abs(value)
    if choice == 0:
        text = f"${value:,.2f}"
    elif choice == 1:
        text = f"{value:.2f}"
    else:
        text = f"{value:,.2f}"
    if negative:
        text = f"({text})" if rng.random() < 0.5 else "-" + text
    return text


def make_form(form_type, rng, style=None, holdout=False):
    """
    Returns (items, truth). items: list of dicts {text, x, y, size, kind}
    where y grows DOWNWARD from the top of the page. truth: field -> value.
    holdout=True uses the held-out label wording only.
    """
    style = style or rng.choice(STYLES)
    items = []
    truth = {}

    size = rng.choice([9, 10, 11])
    x_left = rng.randint(36, 70)
    y = rng.randint(40, 70)

    items.append({"text": "SAMPLE - NOT A REAL TAX FORM", "x": x_left, "y": y, "size": 8, "kind": "text"})
    y += 20
    items.append({"text": rng.choice(TITLES[form_type]), "x": x_left, "y": y, "size": size + 3, "kind": "text"})
    y += 26
    items.append({"text": rng.choice(["Payer's name", "Employer's name", "Organization", "Issued by"]),
                  "x": x_left, "y": y, "size": size, "kind": "text"})
    y += 16
    items.append({"text": rng.choice(NAMES) + " (sample)", "x": x_left, "y": y, "size": size, "kind": "text"})
    y += 30

    # Boxes to draw: real fields + some decoys, shuffled
    boxes = []
    for field, wordings in FIELDS[form_type].items():
        label = wordings[-1] if holdout else rng.choice(wordings[:-1])
        value = random_amount(field, rng)
        truth[field] = value
        boxes.append((label, value, field))
    decoys = rng.sample(DECOYS[form_type], k=min(len(DECOYS[form_type]), rng.randint(2, 4)))
    for label in decoys:
        boxes.append((label, random_amount("decoy", rng), None))
    rng.shuffle(boxes)

    amount_format = rng.randint(0, 2)   # one number format per document, like real forms
    row_gap = rng.randint(20, 30)

    if style == "grid":
        col_w = (PAGE_W - 2 * x_left) / 2
        for i, (label, value, field) in enumerate(boxes):
            col = i % 2
            row = i // 2
            bx = x_left + col * col_w
            by = y + row * (row_gap + 22)
            items.append({"text": label, "x": bx + 4, "y": by + 2, "size": size - 2, "kind": "label", "box": (bx, by, col_w - 6, row_gap + 16)})
            items.append({"text": format_amount(value, rng, amount_format), "x": bx + 8 + rng.randint(0, 30),
                          "y": by + 16, "size": size, "kind": "value", "field": field})
    else:
        for label, value, field in boxes:
            items.append({"text": label, "x": x_left, "y": y, "size": size, "kind": "label"})
            text = format_amount(value, rng, amount_format)
            if style == "inline":
                items.append({"text": text, "x": PAGE_W - x_left - len(text) * size * 0.55, "y": y,
                              "size": size, "kind": "value", "field": field})
                y += row_gap
            elif style == "stacked":
                items.append({"text": text, "x": x_left + rng.randint(0, 20), "y": y + size + 5,
                              "size": size, "kind": "value", "field": field})
                y += row_gap + size + 6
            else:  # tight: value right after the label
                from reportlab.pdfbase.pdfmetrics import stringWidth
                label_width = stringWidth(label, "Helvetica", size)
                items.append({"text": text, "x": x_left + label_width + rng.randint(12, 30), "y": y,
                              "size": size, "kind": "value", "field": field})
                y += row_gap
    return items, truth, style


def draw_pdf(items, path):
    from reportlab.pdfgen import canvas
    pdf = canvas.Canvas(path, pagesize=(PAGE_W, PAGE_H))
    for item in items:
        if "box" in item:
            bx, by, bw, bh = item["box"]
            pdf.setLineWidth(0.5)
            pdf.rect(bx, PAGE_H - by - bh, bw, bh)
        pdf.setFont("Helvetica", item["size"])
        pdf.drawString(item["x"], PAGE_H - item["y"] - item["size"], item["text"])
    pdf.save()


def draw_scan(items, path, rng):
    """A blurry, slightly rotated, speckled 'scan' as PNG, for OCR testing."""
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    scale = 2.5
    image = Image.new("L", (int(PAGE_W * scale), int(PAGE_H * scale)), 255)
    draw = ImageDraw.Draw(image)
    fonts = {}
    for item in items:
        if "box" in item:
            bx, by, bw, bh = [v * scale for v in item["box"]]
            draw.rectangle([bx, by, bx + bw, by + bh], outline=0, width=1)
        size = int(item["size"] * scale)
        if size not in fonts:
            fonts[size] = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", size)
        draw.text((item["x"] * scale, item["y"] * scale), item["text"], fill=0, font=fonts[size])
    image = image.rotate(rng.uniform(-1.2, 1.2), fillcolor=255, expand=False)
    image = image.filter(ImageFilter.GaussianBlur(rng.uniform(0.3, 0.9)))
    pixels = image.load()
    for _ in range(int(image.size[0] * image.size[1] * 0.002)):
        pixels[rng.randrange(image.size[0]), rng.randrange(image.size[1])] = rng.choice([0, 255])
    image.save(path)

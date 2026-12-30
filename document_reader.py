# document_reader.py
# Reads tax documents and pulls out the numbers the tax engine needs.
#
#   W-2        wages (box 1), federal tax withheld (box 2),
#              401(k) (box 12 code D), HSA through payroll (box 12 code W)
#   1099-NEC   freelance / business income (box 1)
#   1099-B     stock sales: short-term and long-term gain or loss
#   1099-INT   interest (box 1)
#   1099-DIV   total dividends (1a) and qualified dividends (1b)
#   1098       mortgage interest (box 1) and property tax (box 10)
#   Charity receipt   amount given
#
# Two ways to read a document:
#   1. Rules (default): turn the file into text, then find each box by its
#      label with a regular expression. Free and offline. Works well on
#      clean, computer-made PDFs. Messy scans can trip it up.
#   2. AI (--ai): send the file to the Claude API and ask for the numbers back
#      as JSON. Handles messy scans and unusual layouts. Needs ANTHROPIC_API_KEY.
#
# Either way, ALWAYS show the extracted numbers to a person to confirm.

import base64
import json
import os
import re
import subprocess

import config

PDF_TYPES = [".pdf"]
IMAGE_TYPES = [".png", ".jpg", ".jpeg", ".tif", ".tiff"]
TEXT_TYPES = [".txt"]

MONEY = r"\(?-?\$?\s*[\d,]+\.\d{2}\)?"


# ---------------- step 1: file -> text ----------------

def read_text(path):
    extension = os.path.splitext(path)[1].lower()

    if extension in TEXT_TYPES:
        with open(path) as file:
            return file.read()

    if extension in PDF_TYPES:
        import pdfplumber  # pip install pdfplumber
        pages = []
        with pdfplumber.open(path) as pdf:
            for page in pdf.pages:
                pages.append(page.extract_text() or "")
        text = "\n".join(pages)
        if text.strip():
            return text
        # No text layer means it's a scanned PDF: we'd need OCR or --ai
        print(f"  [reader] {os.path.basename(path)} has no text layer (scanned?). Try --ai.")
        return ""

    if extension in IMAGE_TYPES:
        # OCR = optical character recognition: turns a picture of text into text.
        # Uses the free Tesseract program (brew install tesseract / apt install tesseract-ocr).
        result = subprocess.run(["tesseract", path, "stdout"], capture_output=True, text=True)
        return result.stdout

    return ""


def to_number(raw):
    """'(1,234.50)' or '-1,234.50' -> -1234.5"""
    raw = raw.strip()
    negative = raw.startswith("(") or "-" in raw
    digits = re.sub(r"[^\d.]", "", raw)
    if digits == "":
        return 0.0
    value = float(digits)
    if negative:
        value = -value
    return value


def find_amount(text, label):
    """Find the first dollar amount that comes after a label (same or next line)."""
    pattern = label + r"[^\n]*?(" + MONEY + r")"
    match = re.search(pattern, text, re.IGNORECASE)
    if not match:
        pattern = label + r"[^\n]*\n[^\n]*?(" + MONEY + r")"
        match = re.search(pattern, text, re.IGNORECASE)
    if match:
        return to_number(match.group(1))
    return 0.0


def find_name(text, label):
    """The text on the line after a label, e.g. the employer's name."""
    match = re.search(label + r"[^\n]*\n\s*([^\n]+)", text, re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return ""


# ---------------- step 2: what kind of form is it? ----------------

def detect_form(text):
    t = text.lower()
    if "w-2" in t and "wage and tax statement" in t:
        return "W-2"
    if "1099-nec" in t:
        return "1099-NEC"
    if "1099-b" in t or "proceeds from broker" in t:
        return "1099-B"
    if "1099-int" in t:
        return "1099-INT"
    if "1099-div" in t:
        return "1099-DIV"
    if "1098" in t and "mortgage interest" in t:
        return "1098"
    if "contribution" in t and ("receipt" in t or "thank you" in t):
        return "CHARITY"
    return "UNKNOWN"


# ---------------- step 3: pull the boxes out (rules) ----------------

def extract_w2(text):
    fields = {
        "employer": find_name(text, r"employer'?s name"),
        "box1_wages": find_amount(text, r"1\s+wages, tips,? other comp"),
        "box2_fed_withheld": find_amount(text, r"2\s+federal income tax withheld"),
        "box12": {},
    }
    # Box 12 lines look like: "12a  Code D   24,500.00"
    for code, amount in re.findall(r"12[a-d]\s+(?:code\s+)?([A-Z]{1,2})\s+(" + MONEY + ")", text, re.IGNORECASE):
        fields["box12"][code.upper()] = to_number(amount)
    return fields


def extract_1099_nec(text):
    return {
        "payer": find_name(text, r"payer'?s name"),
        "box1_nonemployee_comp": find_amount(text, r"1\s+nonemployee compensation"),
    }


def extract_1099_b(text):
    return {
        "broker": find_name(text, r"payer'?s name"),
        "short_term_gain": find_amount(text, r"total short[- ]term[^\n]*?gain"),
        "long_term_gain": find_amount(text, r"total long[- ]term[^\n]*?gain"),
    }


def extract_1099_int(text):
    return {"payer": find_name(text, r"payer'?s name"),
            "box1_interest": find_amount(text, r"1\s+interest income")}


def extract_1099_div(text):
    return {"payer": find_name(text, r"payer'?s name"),
            "box1a_total_dividends": find_amount(text, r"1a\s+total ordinary dividends"),
            "box1b_qualified_dividends": find_amount(text, r"1b\s+qualified dividends")}


def extract_1098(text):
    return {"lender": find_name(text, r"recipient'?s/lender'?s name"),
            "box1_mortgage_interest": find_amount(text, r"1\s+mortgage interest"),
            "box10_property_tax": find_amount(text, r"10\s+(?:property|real estate) tax")}


def extract_charity(text):
    amount = find_amount(text, r"amount of (?:your )?(?:cash )?contribution")
    if amount == 0:
        amount = find_amount(text, r"contribution of")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    name = ""
    for line in lines:
        if "sample" not in line.lower():   # skip the "SAMPLE" banner on test files
            name = line
            break
    return {"charity": name, "amount": amount}


EXTRACTORS = {
    "W-2": extract_w2, "1099-NEC": extract_1099_nec, "1099-B": extract_1099_b,
    "1099-INT": extract_1099_int, "1099-DIV": extract_1099_div, "1098": extract_1098,
    "CHARITY": extract_charity,
}


# ---------------- optional: AI extraction with the Claude API ----------------

AI_PROMPT = """You are reading a US tax document. Reply with ONLY a JSON object, no other text:
{"form_type": one of "W-2","1099-NEC","1099-B","1099-INT","1099-DIV","1098","CHARITY","UNKNOWN",
 "fields": {...}}
Use these field names (numbers as plain numbers, 0 if blank, losses negative):
W-2: employer, box1_wages, box2_fed_withheld, box12 (object of code -> amount, e.g. {"D": 24500})
1099-NEC: payer, box1_nonemployee_comp
1099-B: broker, short_term_gain, long_term_gain   (use the summary totals)
1099-INT: payer, box1_interest
1099-DIV: payer, box1a_total_dividends, box1b_qualified_dividends
1098: lender, box1_mortgage_interest, box10_property_tax
CHARITY: charity, amount
Never guess a number you cannot read; use 0 and the document will be checked by a person."""


def extract_with_ai(path):
    import anthropic  # pip install anthropic
    client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY
    extension = os.path.splitext(path)[1].lower()
    with open(path, "rb") as file:
        data = base64.standard_b64encode(file.read()).decode()

    if extension in PDF_TYPES:
        block = {"type": "document", "source": {"type": "base64", "media_type": "application/pdf", "data": data}}
    else:
        media = "image/png" if extension == ".png" else "image/jpeg"
        block = {"type": "image", "source": {"type": "base64", "media_type": media, "data": data}}

    response = client.messages.create(
        model=config.CLAUDE_MODEL,
        max_tokens=1000,
        messages=[{"role": "user", "content": [block, {"type": "text", "text": AI_PROMPT}]}],
    )
    reply = response.content[0].text.strip()
    reply = reply[reply.find("{"): reply.rfind("}") + 1]
    result = json.loads(reply)
    return result.get("form_type", "UNKNOWN"), result.get("fields", {})


# ---------------- read a whole folder ----------------

NAME_LABELS = {"W-2": ("employer", r"employer'?s name"), "1099-NEC": ("payer", r"payer'?s name"),
               "1099-B": ("broker", r"payer'?s name"), "1099-INT": ("payer", r"payer'?s name"),
               "1099-DIV": ("payer", r"payer'?s name"), "1098": ("lender", r"lender'?s name")}


def extract_with_ml(path):
    """Trained model from form_ai/ (run `python form_ai/train.py` once first)."""
    from form_ai import model
    form, fields, confidence, text = model.predict_file(path)
    if form in NAME_LABELS:                     # names aren't numbers: use the rule for them
        key, label = NAME_LABELS[form]
        fields[key] = find_name(text, label)
    if form == "CHARITY":
        fields["charity"] = extract_charity(text)["charity"]
    low = [f for f, c in confidence.items() if c < 0.6]
    if low:
        print(f"  [ml] {os.path.basename(path)}: low confidence on {low}, double-check these")
    return form, fields


def read_document(path, method="rules"):
    """method: "rules" (regex), "ml" (trained model), or "ai" (Claude API)."""
    if method == "ai":
        form, fields = extract_with_ai(path)
    elif method == "ml":
        form, fields = extract_with_ml(path)
    else:
        text = read_text(path)
        form = detect_form(text)
        fields = EXTRACTORS[form](text) if form in EXTRACTORS else {}
    return {"file": os.path.basename(path), "form": form, "fields": fields}


def read_folder(folder, method="rules"):
    documents = []
    for name in sorted(os.listdir(folder)):
        path = os.path.join(folder, name)
        extension = os.path.splitext(name)[1].lower()
        if name == "answers.json" or extension not in PDF_TYPES + IMAGE_TYPES + TEXT_TYPES:
            continue
        documents.append(read_document(path, method=method))
    return documents


# ---------------- documents + answers -> client file ----------------

def build_client(documents, answers):
    """
    Add up the documents into the client format tax_optimizer.py uses.
    `answers` covers things no form shows: age, filing status, health plan, etc.
    """
    client = {
        "name": answers.get("name", "Client from documents"),
        "filing_status": answers["filing_status"],
        "age": answers["age"],
        "wages": 0.0, "business_profit": 0.0,
        "long_term_gains": 0.0, "short_term_gains": 0.0,
        "interest": 0.0, "qualified_dividends": 0.0, "ordinary_dividends_only": 0.0,
        "mortgage_interest": 0.0, "state_local_taxes": answers.get("state_income_tax_paid", 0),
        "yearly_charity": 0.0,
        "federal_withheld": 0.0,
        "estimated_payments": answers.get("estimated_tax_payments", 0),
        "current": {"401k": 0.0, "hsa": 0.0},
    }
    business_income = 0.0

    for doc in documents:
        f = doc["fields"]
        form = doc["form"]
        if form == "W-2":
            box12 = f.get("box12", {})
            k401 = box12.get("D", 0)
            hsa = box12.get("W", 0)
            # Box 1 already leaves out 401(k) and payroll HSA money, so add them
            # back to get total pay. The engine subtracts them again as "moves".
            client["wages"] += f.get("box1_wages", 0) + k401 + hsa
            client["current"]["401k"] += k401
            client["current"]["hsa"] += hsa
            client["federal_withheld"] += f.get("box2_fed_withheld", 0)
        elif form == "1099-NEC":
            business_income += f.get("box1_nonemployee_comp", 0)
        elif form == "1099-B":
            client["short_term_gains"] += f.get("short_term_gain", 0)
            client["long_term_gains"] += f.get("long_term_gain", 0)
        elif form == "1099-INT":
            client["interest"] += f.get("box1_interest", 0)
        elif form == "1099-DIV":
            total = f.get("box1a_total_dividends", 0)
            qualified = f.get("box1b_qualified_dividends", 0)
            client["qualified_dividends"] += qualified
            client["ordinary_dividends_only"] += total - qualified
        elif form == "1098":
            client["mortgage_interest"] += f.get("box1_mortgage_interest", 0)
            client["state_local_taxes"] += f.get("box10_property_tax", 0)
        elif form == "CHARITY":
            client["yearly_charity"] += f.get("amount", 0)

    client["business_profit"] = max(0.0, business_income - answers.get("business_expenses", 0))

    # Things only the person can tell us
    for key in ["has_hdhp", "hsa_coverage", "wants_cash_balance", "nqdc_max",
                "harvestable_losses", "bunch_years", "state_tax_rate", "business_is_service",
                "business_w2_wages", "business_property_basis", "iso_spread", "retirement_tax_rate",
                "materially_participates"]:
        if key in answers:
            client[key] = answers[key]
    if answers.get("hsa_outside_payroll"):
        client["current"]["hsa"] += answers["hsa_outside_payroll"]
    return client

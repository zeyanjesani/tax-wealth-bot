# make_sample_docs.py
# Creates FAKE tax documents for the made-up $2M client, so the document
# reader can be tested without anyone's real tax forms.
# Every file is stamped SAMPLE and uses invented company names.
#   python make_sample_docs.py   ->   docs/sample_2m/

import json
import os

from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "docs", "sample_2m")
os.makedirs(FOLDER, exist_ok=True)


def make_pdf(filename, title, rows):
    """rows: list of (label, value). Each row is drawn as one text line."""
    path = os.path.join(FOLDER, filename)
    pdf = canvas.Canvas(path, pagesize=letter)
    pdf.setFont("Helvetica-Bold", 10)
    pdf.drawString(50, 750, "SAMPLE - NOT A REAL TAX FORM - FOR TESTING ONLY")
    pdf.setFont("Helvetica-Bold", 14)
    pdf.drawString(50, 725, title)
    y = 695
    for label, value in rows:
        pdf.setFont("Helvetica", 11)
        pdf.drawString(50, y, label)
        if value != "":
            pdf.drawRightString(560, y, value)
        y = y - 24
    pdf.save()


def money(amount):
    return f"{amount:,.2f}"


make_pdf("w2_acme.pdf", "Form W-2 Wage and Tax Statement 2026", [
    ("Employer's name, address, and ZIP code", ""),
    ("Acme Tech Inc (sample)", ""),
    ("1 Wages, tips, other compensation", money(1466750)),
    ("2 Federal income tax withheld", money(470000)),
    ("3 Social security wages", money(184500)),
    ("5 Medicare wages and tips", money(1500000)),
    ("12a Code D", money(24500)),
    ("12b Code W", money(8750)),
])

make_pdf("1099nec_northwind.pdf", "Form 1099-NEC Nonemployee Compensation 2026", [
    ("PAYER'S name, street address, city", ""),
    ("Northwind Consulting Group (sample)", ""),
    ("1 Nonemployee compensation", money(320000)),
    ("4 Federal income tax withheld", money(0)),
])

make_pdf("1099nec_blueharbor.pdf", "Form 1099-NEC Nonemployee Compensation 2026", [
    ("PAYER'S name, street address, city", ""),
    ("Blue Harbor Analytics (sample)", ""),
    ("1 Nonemployee compensation", money(230000)),
    ("4 Federal income tax withheld", money(0)),
])

make_pdf("1099b_brokerage.pdf", "Form 1099-B Proceeds From Broker and Barter Exchange Transactions 2026", [
    ("PAYER'S name, street address, city", ""),
    ("Sample Brokerage Co (sample)", ""),
    ("Summary of proceeds, gains and losses", ""),
    ("Total short-term proceeds", money(0)),
    ("Total short-term gain (loss)", money(0)),
    ("Total long-term proceeds", money(650000)),
    ("Total long-term gain (loss)", money(200000)),
])

make_pdf("1098_mortgage.pdf", "Form 1098 Mortgage Interest Statement 2026", [
    ("RECIPIENT'S/LENDER'S name, street address", ""),
    ("Sample Home Lending (sample)", ""),
    ("1 Mortgage interest received from payer(s)/borrower(s)", money(35000)),
    ("2 Outstanding mortgage principal", money(1100000)),
    ("10 Property tax paid", money(30000)),
])

# Charity receipt as a PICTURE, to test OCR (reading text out of an image)
from PIL import Image, ImageDraw, ImageFont

image = Image.new("RGB", (1400, 700), "white")
draw = ImageDraw.Draw(image)
font_path = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
try:
    big = ImageFont.truetype(font_path, 44)
    normal = ImageFont.truetype(font_path, 34)
except OSError:
    big = normal = ImageFont.load_default()
draw.text((60, 50), "Gulf Coast Community Fund", fill="black", font=big)
draw.text((60, 140), "SAMPLE RECEIPT - FOR TESTING ONLY", fill="black", font=normal)
draw.text((60, 230), "Thank you for your contribution.", fill="black", font=normal)
draw.text((60, 310), "Date: December 12, 2026", fill="black", font=normal)
draw.text((60, 390), "Amount of cash contribution: $25,000.00", fill="black", font=normal)
draw.text((60, 470), "No goods or services were provided in exchange.", fill="black", font=normal)
image.save(os.path.join(FOLDER, "charity_receipt.png"))

# Answers to questions no tax form can answer
answers = {
    "name": "Example $2M Client (made-up)",
    "filing_status": "mfj",
    "age": 48,
    "business_expenses": 50000,
    "estimated_tax_payments": 120000,
    "state_income_tax_paid": 0,
    "has_hdhp": True,
    "hsa_coverage": "family",
    "wants_cash_balance": False,
    "nqdc_max": 300000,
    "harvestable_losses": 60000,
    "bunch_years": 1,
    "business_is_service": True,
    "state_tax_rate": 0.0,
    "retirement_tax_rate": 0.24,
}
with open(os.path.join(FOLDER, "answers.json"), "w") as file:
    json.dump(answers, file, indent=2)

print(f"Sample documents written to {FOLDER}")

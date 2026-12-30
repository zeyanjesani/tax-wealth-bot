# form_ai/features.py
# Turns a document into "candidates" (every dollar amount on the page) and
# describes each one with features the model can learn from:
#   - the words to its LEFT on the same line   ("1 Wages, tips, other comp ...")
#   - the words just ABOVE it                    (labels sit above values in IRS boxes)
#   - the words to its RIGHT
#   - where it is on the page, how far it is from those words, its format
# The model then decides, for each candidate: which box is this, or none?

import math
import re
import subprocess

AMOUNT = re.compile(r"^\(?-?\$?\(?\d[\d,]*(\.\d{1,2})?\)?$")


def words_from_pdf(path):
    """Each word with its position: text, x0, x1, top, bottom, plus page size."""
    import pdfplumber
    with pdfplumber.open(path) as pdf:
        page = pdf.pages[0]
        words = page.extract_words(keep_blank_chars=False, use_text_flow=False)
        width, height = page.width, page.height
        text = page.extract_text() or ""
    result = [{"text": w["text"], "x0": w["x0"], "x1": w["x1"], "top": w["top"], "bottom": w["bottom"]}
              for w in words]
    return merge_dollar_signs(result), width, height, text


def words_from_image(path):
    """OCR with Tesseract, keeping each word's box (TSV output)."""
    from PIL import Image
    width, height = Image.open(path).size
    out = subprocess.run(["tesseract", path, "stdout", "--psm", "6", "tsv"], capture_output=True, text=True).stdout
    words = []
    for line in out.splitlines()[1:]:
        parts = line.split("\t")
        if len(parts) < 12 or not parts[11].strip():
            continue
        left, top, w, h = (float(parts[6]), float(parts[7]), float(parts[8]), float(parts[9]))
        words.append({"text": parts[11].strip(), "x0": left, "x1": left + w, "top": top, "bottom": top + h})
    words = merge_dollar_signs(words)
    text = rebuild_text(words)
    return words, width, height, text


def rebuild_text(words):
    """Plain text from positioned words (for the form-type classifier)."""
    lines = []          # each line: list of words
    for word in sorted(words, key=lambda w: w["top"]):
        if lines and same_line(lines[-1][0], word):
            lines[-1].append(word)
        else:
            lines.append([word])
    text_lines = []
    for line in lines:
        text_lines.append(" ".join(w["text"] for w in sorted(line, key=lambda w: w["x0"])))
    return "\n".join(text_lines)


def merge_dollar_signs(words):
    """'$' and '1,234.56' drawn as separate words -> one word '$1,234.56'."""
    merged = []
    i = 0
    while i < len(words):
        word = words[i]
        if word["text"] in ("$", "($") and i + 1 < len(words):
            nxt = words[i + 1]
            same_line = abs(nxt["top"] - word["top"]) < 5
            if same_line and 0 <= nxt["x0"] - word["x1"] < 12:
                merged.append({"text": word["text"] + nxt["text"], "x0": word["x0"], "x1": nxt["x1"],
                               "top": min(word["top"], nxt["top"]), "bottom": max(word["bottom"], nxt["bottom"])})
                i += 2
                continue
        merged.append(word)
        i += 1
    return merged


def parse_amount(text):
    negative = text.startswith("(") or text.startswith("-") or "(" in text
    digits = re.sub(r"[^\d.]", "", text)
    if not digits or digits == ".":
        return None
    try:
        value = float(digits)
    except ValueError:
        return None
    return -value if negative else value


def is_candidate(text):
    if not AMOUNT.match(text):
        return False
    value = parse_amount(text)
    if value is None:
        return False
    # Box numbers like "1", "12a", "10" are not amounts
    return ("." in text) or ("," in text) or ("$" in text) or abs(value) >= 100


def same_line(a, b):
    height = max(a["bottom"] - a["top"], 1)
    return abs((a["top"] + a["bottom"]) / 2 - (b["top"] + b["bottom"]) / 2) < 0.6 * height


def candidates(words, width, height, form_type):
    """One feature row per dollar amount on the page."""
    rows = []
    for c in words:
        if not is_candidate(c["text"]):
            continue
        h = max(c["bottom"] - c["top"], 1)

        line = [w for w in words if w is not c and same_line(w, c)]
        left = sorted([w for w in line if w["x1"] <= c["x0"] + 1], key=lambda w: w["x0"])
        right = sorted([w for w in line if w["x0"] >= c["x1"] - 1], key=lambda w: w["x0"])
        left_text = " ".join(w["text"] for w in left[-12:])
        right_text = " ".join(w["text"] for w in right[:6])
        gap_left = (c["x0"] - left[-1]["x1"]) / width if left else 1.0

        # Nearest line above, within a window around the candidate
        lo, hi = c["x0"] - 0.15 * width, c["x1"] + 0.10 * width
        above = [w for w in words if w["bottom"] <= c["top"] + 1 and c["top"] - w["bottom"] < 3.5 * h
                 and lo <= w["x0"] <= hi]
        if above:
            nearest = max(w["bottom"] for w in above)
            above = sorted([w for w in above if nearest - w["bottom"] < 0.6 * h], key=lambda w: w["x0"])
            gap_above = (c["top"] - nearest) / height
        else:
            gap_above = 1.0
        above_text = " ".join(w["text"] for w in above[:12])

        value = parse_amount(c["text"])
        numbers_on_line = sum(1 for w in line if is_candidate(w["text"]))
        rows.append({
            "word": c,
            "value": value,
            "form_type": form_type,
            "left_text": left_text.lower(),
            "above_text": above_text.lower(),
            "right_text": right_text.lower(),
            "gap_left": gap_left,
            "gap_above": gap_above,
            "x_rel": c["x0"] / width,
            "y_rel": c["top"] / height,
            "has_dollar": float("$" in c["text"]),
            "has_decimal": float("." in c["text"]),
            "is_negative": float(value is not None and value < 0),
            "log_value": math.log10(abs(value) + 1) if value is not None else 0.0,
            "numbers_on_line": float(numbers_on_line),
        })
    return rows


TEXT_COLUMNS = ["left_text", "above_text", "right_text"]
NUMERIC_COLUMNS = ["gap_left", "gap_above", "x_rel", "y_rel", "has_dollar", "has_decimal",
                   "is_negative", "log_value", "numbers_on_line"]

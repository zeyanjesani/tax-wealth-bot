# form_ai/train.py
# Trains and tests the machine-learning tax form reader.
#
#   1. Generate fake forms (form_ai/synth.py) as PDFs
#   2. Turn every dollar amount into a feature row (form_ai/features.py)
#   3. Train two models:
#        - form-type classifier: TF-IDF of all words + logistic regression
#        - field model: for each amount, which box is it (or none)?
#          character n-grams of nearby words + position features + logistic regression
#   4. Test on forms it has never seen, four ways, and compare with the
#      rule-based reader in document_reader.py:
#        A. new forms, familiar wording
#        B. new forms, label wording it NEVER saw in training
#        C. blurry, rotated "scans" read with OCR
#        D. a whole layout style left out of training (IRS-style grid boxes)
#
# Usage: python form_ai/train.py        (about 3-5 minutes)

import json
import os
import random
import shutil
import sys
import time

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from sklearn.compose import ColumnTransformer                   # noqa: E402
from sklearn.feature_extraction.text import TfidfVectorizer     # noqa: E402
from sklearn.linear_model import LogisticRegression             # noqa: E402
from sklearn.pipeline import make_pipeline                      # noqa: E402
from sklearn.preprocessing import OneHotEncoder, StandardScaler # noqa: E402

import document_reader as rules        # noqa: E402
from form_ai import features, synth    # noqa: E402
from form_ai.model import MODEL_PATH, predict_words  # noqa: E402

GENERATED = os.path.join(HERE, "generated")
FORM_TYPES = list(synth.FIELDS.keys())

TRAIN_PER_TYPE = 250
TEST_PER_TYPE = 50
SCANS_PER_TYPE = 12


# ---------------- data ----------------

def generate(name, per_type, seed, holdout=False, styles=None, scans=False):
    """Make documents on disk. Returns a list of dicts describing each one."""
    rng = random.Random(seed)
    folder = os.path.join(GENERATED, name)
    os.makedirs(folder, exist_ok=True)
    docs = []
    for form_type in FORM_TYPES:
        for i in range(per_type):
            style = rng.choice(styles) if styles else None
            items, truth, used_style = synth.make_form(form_type, rng, style=style, holdout=holdout)
            base = f"{form_type}_{i:04d}"
            if scans:
                path = os.path.join(folder, base + ".png")
                synth.draw_scan(items, path, rng)
            else:
                path = os.path.join(folder, base + ".pdf")
                synth.draw_pdf(items, path)
            docs.append({"path": path, "form_type": form_type, "truth": truth, "items": items, "style": used_style})
    return docs


def read_words(doc):
    if doc["path"].endswith(".pdf"):
        return features.words_from_pdf(doc["path"])
    return features.words_from_image(doc["path"])


def label_candidates(rows, items):
    """Which box (if any) each candidate amount really is, from the generator's answer key."""
    values = [it for it in items if it["kind"] == "value"]
    labels = []
    for row in rows:
        label = "none"
        for it in values:
            true_value = features.parse_amount(it["text"])
            close = abs(row["word"]["x0"] - it["x"]) < 45 and abs(row["word"]["top"] - it["y"]) < 18
            if true_value is not None and abs(true_value - row["value"]) < 0.005 and close:
                label = it["field"] or "none"
                break
        labels.append(label)
    return labels


def build_training_table(docs):
    rows_all, labels_all, texts, types = [], [], [], []
    for doc in docs:
        words, width, height, text = read_words(doc)
        doc["cache"] = (words, width, height, text)
        rows = features.candidates(words, width, height, doc["form_type"])
        rows_all.extend(rows)
        labels_all.extend(label_candidates(rows, doc["items"]))
        texts.append(text.lower())
        types.append(doc["form_type"])
    table = pd.DataFrame(rows_all)
    return table, labels_all, texts, types


# ---------------- models ----------------

def make_field_model():
    columns = ColumnTransformer([
        ("left", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), max_features=4000, sublinear_tf=True), "left_text"),
        ("above", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), max_features=4000, sublinear_tf=True), "above_text"),
        ("right", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), max_features=1000, sublinear_tf=True), "right_text"),
        ("form", OneHotEncoder(handle_unknown="ignore"), ["form_type"]),
        ("numbers", StandardScaler(), features.NUMERIC_COLUMNS),
    ])
    return make_pipeline(columns, LogisticRegression(C=4.0, max_iter=3000))


def make_type_model():
    return make_pipeline(TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True),
                         LogisticRegression(C=4.0, max_iter=2000))


def train(docs):
    table, labels, texts, types = build_training_table(docs)
    field_model = make_field_model()
    field_model.fit(table[features.TEXT_COLUMNS + features.NUMERIC_COLUMNS + ["form_type"]], labels)
    type_model = make_type_model()
    type_model.fit(texts, types)
    print(f"  trained on {len(docs)} forms, {len(table):,} amounts "
          f"({sum(1 for l in labels if l != 'none'):,} real boxes, {sum(1 for l in labels if l == 'none'):,} decoys/other)")
    return {"field_model": field_model, "type_model": type_model}


# ---------------- predictors to compare ----------------

def predict_ml(models, doc):
    words, width, height, text = doc.get("cache") or read_words(doc)
    form, found, _ = predict_words(models, words, width, height, text)
    return form, found


def predict_rules(doc):
    """The existing regex reader, mapped to the same flat field names."""
    words, width, height, text = doc.get("cache") or read_words(doc)
    if doc["path"].endswith(".pdf"):
        text = rules.read_text(doc["path"])
    else:
        text = rules.read_text(doc["path"])
    form = rules.detect_form(text)
    found = {}
    if form in rules.EXTRACTORS:
        fields = rules.EXTRACTORS[form](text)
        for key, value in fields.items():
            if key == "box12":
                for code, amount in value.items():
                    found["box12_" + code] = amount
            elif isinstance(value, (int, float)):
                found[key] = value
    return form, found


def evaluate(docs, predictor):
    fields_right = fields_total = docs_right = types_right = 0
    by_style = {}
    for doc in docs:
        form, found = predictor(doc)
        types_right += int(form == doc["form_type"])
        all_right = True
        for field, true_value in doc["truth"].items():
            got = found.get(field) if form == doc["form_type"] else None
            right = got is not None and abs(got - true_value) < 0.005
            fields_right += int(right)
            fields_total += 1
            all_right = all_right and right
            style = by_style.setdefault(doc["style"], [0, 0])
            style[0] += int(right)
            style[1] += 1
        docs_right += int(all_right)
    return {
        "form_type_accuracy": types_right / len(docs),
        "field_accuracy": fields_right / fields_total,
        "whole_form_accuracy": docs_right / len(docs),
        "field_accuracy_by_style": {k: v[0] / v[1] for k, v in sorted(by_style.items())},
    }


def pct(x):
    return f"{x * 100:.2f}%"


def main():
    start = time.time()
    shutil.rmtree(GENERATED, ignore_errors=True)

    print("Generating fake forms...")
    train_docs = generate("train", TRAIN_PER_TYPE, seed=1)
    test_a = generate("test_familiar", TEST_PER_TYPE, seed=2)
    test_b = generate("test_new_wording", TEST_PER_TYPE, seed=3, holdout=True)
    test_c = generate("test_scans", SCANS_PER_TYPE, seed=4, scans=True)

    print("Training...")
    models = train(train_docs)

    tests = {"A. New forms, familiar wording": test_a,
             "B. New forms, never-seen wording": test_b,
             "C. Blurry rotated scans (OCR)": test_c}
    results = {}
    for name, docs in tests.items():
        print(f"Testing: {name}")
        ml = evaluate(docs, lambda d: predict_ml(models, d))
        rule = evaluate(docs, predict_rules)
        results[name] = {"ml": ml, "rules": rule, "forms": len(docs)}
        print(f"  ML model    fields {pct(ml['field_accuracy'])}  whole forms {pct(ml['whole_form_accuracy'])}")
        print(f"  Rules       fields {pct(rule['field_accuracy'])}  whole forms {pct(rule['whole_form_accuracy'])}")

    print("Testing: D. Grid layout left out of training")
    no_grid = [d for d in train_docs if d["style"] != "grid"]
    grid_test = [d for d in test_a + test_b if d["style"] == "grid"]
    models_no_grid = train(no_grid)
    ml_d = evaluate(grid_test, lambda d: predict_ml(models_no_grid, d))
    rule_d = evaluate(grid_test, predict_rules)
    results["D. Grid layout never seen in training"] = {"ml": ml_d, "rules": rule_d, "forms": len(grid_test)}
    print(f"  ML model    fields {pct(ml_d['field_accuracy'])}   Rules fields {pct(rule_d['field_accuracy'])}")

    import joblib
    joblib.dump(models, MODEL_PATH, compress=3)

    lines = ["# Tax form reader: ML model vs rules", ""]
    lines.append(f"Trained on {len(train_docs):,} generated forms ({TRAIN_PER_TYPE} each of "
                 f"{', '.join(FORM_TYPES)}), with decoy boxes and 4 layout styles.")
    lines.append("")
    lines.append("| Test | Forms | ML: form type | ML: boxes right | ML: whole form right | Rules: form type | Rules: boxes right | Rules: whole form right |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for name, r in results.items():
        m, ru = r["ml"], r["rules"]
        lines.append(f"| {name} | {r['forms']} | {pct(m['form_type_accuracy'])} | {pct(m['field_accuracy'])} | "
                     f"{pct(m['whole_form_accuracy'])} | {pct(ru['form_type_accuracy'])} | {pct(ru['field_accuracy'])} | "
                     f"{pct(ru['whole_form_accuracy'])} |")
    lines.append("")
    lines.append("## Boxes right, by layout style")
    lines.append("| Test | Style | ML | Rules |")
    lines.append("|---|---|---|---|")
    for name, r in results.items():
        for style, value in r["ml"]["field_accuracy_by_style"].items():
            rule_value = r["rules"]["field_accuracy_by_style"].get(style, 0)
            lines.append(f"| {name} | {style} | {pct(value)} | {pct(rule_value)} |")
    with open(os.path.join(HERE, "results.md"), "w") as file:
        file.write("\n".join(lines))
    with open(os.path.join(HERE, "results.json"), "w") as file:
        json.dump(results, file, indent=2)
    print(f"\nSaved model to {MODEL_PATH} and results to form_ai/results.md ({time.time() - start:.0f}s)")


if __name__ == "__main__":
    main()

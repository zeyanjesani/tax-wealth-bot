# form_ai/model.py
# Uses the trained model to read a tax form.
#   1. Form-type classifier: reads all the text and decides W-2, 1099-NEC, ...
#   2. Field model: scores every dollar amount on the page for every box of
#      that form, and picks the most likely amount for each box.

import os

import pandas as pd

from form_ai import features
from form_ai.synth import FIELDS

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(HERE, "model.joblib")
MIN_CONFIDENCE = 0.25

_models = None


def load_models(path=MODEL_PATH):
    global _models
    if _models is None:
        import joblib
        if not os.path.exists(path):
            raise FileNotFoundError("No trained model yet. Run: python form_ai/train.py")
        _models = joblib.load(path)
    return _models


def predict_words(models, words, width, height, text):
    """Returns (form_type, {field: value}, {field: confidence})."""
    form = str(models["type_model"].predict([text.lower()])[0])
    rows = features.candidates(words, width, height, form)
    if not rows:
        return form, {}, {}
    frame = pd.DataFrame(rows)
    probabilities = models["field_model"].predict_proba(frame[features.TEXT_COLUMNS + features.NUMERIC_COLUMNS + ["form_type"]])
    classes = list(models["field_model"].classes_)

    found, confidence = {}, {}
    used = set()
    # Fill the most confident boxes first, so one amount isn't used twice
    pairs = []
    for field in FIELDS.get(form, {}):
        if field not in classes:
            continue
        column = classes.index(field)
        for i in range(len(rows)):
            pairs.append((probabilities[i][column], field, i))
    for score, field, i in sorted(pairs, reverse=True):
        if field in found or i in used or score < MIN_CONFIDENCE:
            continue
        found[field] = rows[i]["value"]
        confidence[field] = float(score)
        used.add(i)
    return form, found, confidence


def to_reader_format(form, found):
    """Match the field names document_reader.py expects (box 12 as a dict)."""
    fields = {}
    for key, value in found.items():
        if key.startswith("box12_"):
            fields.setdefault("box12", {})[key.split("_")[1]] = value
        else:
            fields[key] = value
    if form == "W-2":
        fields.setdefault("box12", {})
    return fields


def predict_file(path):
    models = load_models()
    extension = os.path.splitext(path)[1].lower()
    if extension == ".pdf":
        words, width, height, text = features.words_from_pdf(path)
    else:
        words, width, height, text = features.words_from_image(path)
    form, found, confidence = predict_words(models, words, width, height, text)
    return form, to_reader_format(form, found), confidence, text

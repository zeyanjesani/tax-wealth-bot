# Scores news headlines with FinBERT, a language model trained on finance text.
# Score: +1 = very good news, -1 = very bad news, 0 = neutral.
#
# Reads:  ~/Downloads/finsaber/news_*.parquet
# Writes: ~/Downloads/finsaber/finbert/scores_YEAR.parquet
# If it stops, run it again: finished years are skipped.

import glob
import os
import sys
import time

import pandas as pd

FIRST_YEAR = 2012
PER_COMPANY_MONTH = 8      # enough to judge a company's news, and keeps this quick
TEXT_LENGTH = 150          # same part of each article the first model read
BATCH = 128

FOLDER = os.path.join(os.path.expanduser("~"), "Downloads", "finsaber")
OUT_FOLDER = os.path.join(FOLDER, "finbert")


def choose_headlines(path):
    """Pick up to 8 different headlines per company per month, spread across the month."""
    news = pd.read_parquet(path, columns=["date", "symbol", "news_text"])
    news["date"] = pd.to_datetime(news["date"])
    news["text"] = news["news_text"].fillna("").str.slice(0, TEXT_LENGTH)
    news = news[news["text"].str.len() >= 10]
    news = news.drop_duplicates(["symbol", "date", "text"])
    news["month"] = news["date"].dt.month
    # Shuffle with a fixed seed, so every run picks the same headlines
    news = news.sample(frac=1, random_state=0)
    news = news.groupby(["symbol", "month"]).head(PER_COMPANY_MONTH)
    return news[["date", "symbol", "text"]].sort_values(["symbol", "date"]).reset_index(drop=True)


def load_model():
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    if torch.backends.mps.is_available():
        device = "mps"           # the Mac's graphics chip: much faster
    else:
        device = "cpu"
    print("Loading FinBERT (the first time downloads about 440 MB)...")
    tokenizer = AutoTokenizer.from_pretrained("ProsusAI/finbert")
    model = AutoModelForSequenceClassification.from_pretrained("ProsusAI/finbert")
    model = model.to(device)
    model.eval()

    good, bad = None, None
    for number, name in model.config.id2label.items():
        if name.lower() == "positive":
            good = int(number)
        if name.lower() == "negative":
            bad = int(number)
    print("Running on:", device)
    return tokenizer, model, device, good, bad


def score_texts(texts, parts, label):
    import torch
    tokenizer, model, device, good, bad = parts
    # Group similar lengths together, so less time is wasted on padding
    order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
    scores = [0.0] * len(texts)
    started = time.time()
    for start in range(0, len(order), BATCH):
        chunk = order[start:start + BATCH]
        words = tokenizer([texts[i] for i in chunk], padding=True, truncation=True,
                          max_length=64, return_tensors="pt").to(device)
        with torch.no_grad():
            chances = torch.softmax(model(**words).logits, dim=1).cpu()
        for position, i in enumerate(chunk):
            scores[i] = float(chances[position, good] - chances[position, bad])
        done = start + len(chunk)
        if (start // BATCH) % 40 == 0 or done == len(order):
            speed = done / (time.time() - started)
            left = (len(order) - done) / speed / 60
            print(f"\r{label}: {done:,} of {len(order):,}  ({speed:,.0f} a second, {left:.1f} min left)   ", end="", flush=True)
    print()
    return scores


def main():
    files = []
    for path in sorted(glob.glob(os.path.join(FOLDER, "news_*.parquet"))):
        year = int(os.path.basename(path)[5:9])
        if year >= FIRST_YEAR:
            files.append((year, path))
    if len(files) == 0:
        print("No news files found in", FOLDER)
        sys.exit(1)

    os.makedirs(OUT_FOLDER, exist_ok=True)
    parts = load_model()
    good_test, bad_test = score_texts(["Profit rose sharply and the company raised its forecast.",
                                       "The company cut its forecast after a large loss."], parts, "Quick check")
    if good_test < 0.3 or bad_test > -0.3:
        print("FinBERT is not scoring correctly. Send Claude a screenshot.", good_test, bad_test)
        sys.exit(1)

    for year, path in files:
        out_path = os.path.join(OUT_FOLDER, f"scores_{year}.parquet")
        if os.path.exists(out_path):
            print(year, "already done")
            continue
        news = choose_headlines(path)
        news["score"] = score_texts(news["text"].tolist(), parts, str(year))
        news[["date", "symbol", "score"]].to_parquet(out_path + ".part", index=False)
        os.replace(out_path + ".part", out_path)
    print("\nALL DONE. Tell Claude it's finished.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped. Run it again to continue where it left off.")

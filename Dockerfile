# Runs the whole project in a container, with Tesseract for OCR.
#   docker build -t tax-wealth-bot .
#   docker run --rm tax-wealth-bot                                  # demo with sample forms
#   docker run --rm -v "$PWD/my_docs:/app/my_docs" tax-wealth-bot \
#       python main.py --demo --ml --docs my_docs                   # your own forms
FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
RUN python make_sample_data.py && python make_sample_docs.py

CMD ["python", "main.py", "--demo", "--yes", "--ml", "--docs", "docs/sample_2m"]

# Tax form reader: ML model vs rules

Trained on 1,750 generated forms (250 each of W-2, 1099-NEC, 1099-B, 1099-INT, 1099-DIV, 1098, CHARITY), with decoy boxes and 4 layout styles.

| Test | Forms | ML: form type | ML: boxes right | ML: whole form right | Rules: form type | Rules: boxes right | Rules: whole form right |
|---|---|---|---|---|---|---|---|
| A. New forms, familiar wording | 350 | 100.00% | 100.00% | 100.00% | 92.29% | 44.31% | 32.29% |
| B. New forms, never-seen wording | 350 | 100.00% | 87.08% | 78.00% | 84.57% | 4.46% | 0.00% |
| C. Blurry rotated scans (OCR) | 84 | 100.00% | 87.82% | 82.14% | 94.05% | 32.05% | 23.81% |
| D. Grid layout never seen in training | 158 | 100.00% | 56.75% | 48.10% | 92.41% | 10.73% | 8.23% |

## Boxes right, by layout style
| Test | Style | ML | Rules |
|---|---|---|---|
| A. New forms, familiar wording | grid | 100.00% | 21.32% |
| A. New forms, familiar wording | inline | 100.00% | 54.21% |
| A. New forms, familiar wording | stacked | 100.00% | 53.69% |
| A. New forms, familiar wording | tight | 100.00% | 41.72% |
| B. New forms, never-seen wording | grid | 91.50% | 1.31% |
| B. New forms, never-seen wording | inline | 91.62% | 6.70% |
| B. New forms, never-seen wording | stacked | 92.31% | 5.92% |
| B. New forms, never-seen wording | tight | 71.14% | 3.36% |
| C. Blurry rotated scans (OCR) | grid | 97.73% | 27.27% |
| C. Blurry rotated scans (OCR) | inline | 74.07% | 18.52% |
| C. Blurry rotated scans (OCR) | stacked | 97.62% | 40.48% |
| C. Blurry rotated scans (OCR) | tight | 76.74% | 37.21% |
| D. Grid layout never seen in training | grid | 56.75% | 10.73% |
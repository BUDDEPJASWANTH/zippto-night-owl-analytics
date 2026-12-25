# Zippto Night Owl — Data Analyst (Gen AI) Round 2

A reproducible Python + SQLite + Streamlit analysis of the supplied Zippto Night Owl dataset.

## Project structure

- `data/source_dataset.zip` — original supplied dataset (kept unchanged).
- `src/analysis.py` — data quality fixes, timezone normalization, refund linkage, unit economics, 12 answers, experiment outcomes and SQLite export.
- `sql/answers.sql` — SQL answer queries / reproducible query references.
- `app.py` — interactive Streamlit dashboard.
- `output/` — generated clean datasets, SQLite database, answer table, quality log and experiment outputs.
- `report/` — CFO memo and project report.

## Run locally

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python src/analysis.py
streamlit run app.py
```

## Cleaning rules

1. Remove exact duplicate rows, then retain one canonical row per `order_id`. Among repeated IDs, 1,547 occur across app/legacy POS systems and the app copy is preferred; 1,022 same-source groups differ only by city alias and one row is retained before city normalization.
2. Normalize city aliases to Bengaluru, Mumbai, Gurugram and Hyderabad.
3. Interpret timestamp strings ending in `Z` as UTC and convert to Asia/Kolkata; interpret naive timestamps as IST.
4. Exclude test orders and non-delivered rows from delivered-order metrics.
5. Keep refunds as separate negative rows, link `-R` rows to the original order ID and subtract refunded GMV in net GMV / refund metrics.
6. Use 00:00–03:59 IST as night; launch starts 2026-09-28 00:00 IST.

## Important methodology note

Night store cost is a fixed cost for every night-enabled store-night from launch through the last observed launch-period date, including store-nights with zero delivered orders. It is deducted at city/period aggregate level; therefore per-order night margin includes the full fixed cost burden. The experiment's customer-level margin test is pre-shared-store-cost because the fixed cost is common to both randomized groups; this is explicitly labeled in the dashboard.

## Before submission

- Run the pipeline from a clean environment and inspect `output/12_answers.csv`.
- Deploy the Streamlit app (Streamlit Community Cloud is one option) and ensure the public URL opens without login.
- Create a public GitHub repository after the challenge unlock date; push this project.
- Publish the report PDF / public document and test the links in a signed-out browser.
- Do not claim work you cannot explain. Review the timestamp, duplicate, refund and fixed-cost logic before the walkthrough.

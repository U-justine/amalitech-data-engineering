# PII Detection & Data Quality Validation Pipeline

Profiles, validates, cleans and masks a messy customer CSV, and writes a report for each step.

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python pipeline.py               # run everything
python -m pytest                 # run the tests
```

To run it on another file:

```bash
python pipeline.py --input data/raw/customers_raw.csv --output-dir data/processed --reports-dir reports
```

## Project structure

| Path | What it is |
|------|------------|
| [data/raw/customers_raw.csv](data/raw/customers_raw.csv) | Input file (never changed) |
| [data/processed/customers_cleaned.csv](data/processed/customers_cleaned.csv) | Part 4 output, with `dq_flags` and `needs_review` columns |
| [data/processed/customers_masked.csv](data/processed/customers_masked.csv) | Part 5 output |
| [data/processed/customers_rejected.csv](data/processed/customers_rejected.csv) | The 72 flagged rows as they arrived, with the reasons (contains real PII) |
| [src/config.py](src/config.py) | Paths, columns, limits and regex patterns |
| [src/utils.py](src/utils.py) | Date, phone and missing-value helpers |
| [src/loader.py](src/loader.py) | Reads the CSV as text and checks its columns |
| [src/report_writer.py](src/report_writer.py) | Helper for writing the .txt reports |
| [src/profiler/](src/profiler/) | Part 1: data quality profile, one file per section |
| [src/pii_detector.py](src/pii_detector.py) | Part 2: PII detection and risk |
| [src/validator.py](src/validator.py) | Part 3: rule checks |
| [src/cleaner/](src/cleaner/) | Part 4: cleaning, one file per step |
| [src/masker.py](src/masker.py) | Part 5: masking and leak check |
| [pipeline.py](pipeline.py) | Part 6: runs every step in order |
| [reports/](reports/) | All the .txt reports |
| [logs/](logs/) | Run log (`pipeline.log`, not committed) |
| [tests/](tests/) | 40 tests, run with pytest |
| [reflection.md](reflection.md) | Part 7 |
| [requirements.txt](requirements.txt) | Python packages needed |

## Pipeline flow

Load → Profile → Validate (raw) → Clean → Validate (cleaned) → Detect PII → Mask → Save → Report

| Part | Deliverable | Made by |
|------|-------------|---------|
| 1 | [data_quality_report.txt](reports/data_quality_report.txt) | [src/profiler/](src/profiler/) |
| 2 | [pii_detection_report.txt](reports/pii_detection_report.txt) | [src/pii_detector.py](src/pii_detector.py) |
| 3 | [validation_results.txt](reports/validation_results.txt) | [src/validator.py](src/validator.py) |
| 4 | [cleaning_log.txt](reports/cleaning_log.txt), [customers_cleaned.csv](data/processed/customers_cleaned.csv), [customers_rejected.csv](data/processed/customers_rejected.csv) | [src/cleaner/](src/cleaner/) |
| 5 | [masked_sample.txt](reports/masked_sample.txt), [customers_masked.csv](data/processed/customers_masked.csv) | [src/masker.py](src/masker.py) |
| 6 | [pipeline_execution_report.txt](reports/pipeline_execution_report.txt) | [pipeline.py](pipeline.py) |
| 7 | [reflection.md](reflection.md) | written by hand |

## Key design decisions

- **Everything is read as text.** Bad values are seen as they arrived instead of being silently converted by pandas.
- **Flag, don't delete.** Unfixable values are blanked and the row is flagged in `dq_flags` / `needs_review`. Rows are dropped only if they have no usable id.
- **Duplicate ids are restored, not removed.** They belong to different people, and each email holds the real id (`anthony.davis165@` → 165). If it doesn't, the next free id is used.
- **Names are recovered from `first.last@` emails** only when the other name matches the row.
- **Dates are checked against a fixed reference date** (`RUN_DATE` in [src/config.py](src/config.py), the extract date 2026-12-02), so every run gives the same results.
- **Income is banded when masking.** Set `MASK_INCOME = False` in [src/config.py](src/config.py) to keep exact values.
- **Leak check:** the masked file is not saved if any real email, phone, address or name survives masking.

## Results on [customers_raw.csv](data/raw/customers_raw.csv)

- 220 rows; 92 (41.8%) failed at least one rule; 101 rule failures in total
- After cleaning: 0 failures; 72 rows flagged for review; 0 rows dropped
- 7 of 10 columns contain PII; 200 records hold a full identity kit
- Masking leak check: passed

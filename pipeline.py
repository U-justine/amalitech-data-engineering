"""Runs all the steps in order and writes the run report."""

import argparse
import logging
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path

from src import config
from src.cleaner import clean, cleaning_report, rejected_rows
from src.loader import file_sha256, load_inferred, load_raw
from src.masker import leak_check, mask_dataframe, masked_sample_report
from src.pii_detector import detect_pii
from src.profiler import profile
from src.report_writer import Report, pct
from src.validator import rows_failed, validate, validation_report

log = logging.getLogger("pipeline")


# Show log messages on the screen and save them in logs/pipeline.log.
def setup_logging():
    config.LOGS_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-7s | %(message)s",
        handlers=[
            logging.FileHandler(config.LOGS_DIR / "pipeline.log", encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )


# Run one step: time it, log it and note OK or FAILED.
# If the step fails, the error is passed on so the run stops.
def run_stage(run, name, func, *args):
    log.info("START  %s", name)
    start = time.perf_counter()
    try:
        result = func(*args)
    except Exception as error:
        seconds = time.perf_counter() - start
        run["stages"].append([name, "FAILED", f"{seconds:.2f}", f"{type(error).__name__}: {error}"])
        log.error("FAILED %s: %s", name, error)
        raise
    seconds = time.perf_counter() - start
    run["stages"].append([name, "OK", f"{seconds:.2f}", ""])
    log.info("DONE   %s (%.2fs)", name, seconds)
    return result


# Step 1: read the file as text, read it the way pandas guesses it, and take its fingerprint.
def load(path):
    return load_raw(path), load_inferred(path), file_sha256(path)


# Step 5: check the cleaned data again, then build the validation and cleaning reports.
def check_again(raw, raw_results, cleaned, cleaning_log):
    clean_results = validate(cleaned, allow_missing=True)
    reports = [
        ("validation", validation_report(raw_results, clean_results)),
        ("cleaning", cleaning_report(raw, cleaned, cleaning_log, raw_results, clean_results)),
    ]
    return clean_results, reports


# Step 7: mask the data. Stop if any real personal data is still there.
def mask(cleaned):
    masked = mask_dataframe(cleaned)
    leaks = leak_check(masked, cleaned)
    if any(leaks.values()):
        raise RuntimeError(f"Masking leak check failed: {leaks}")
    return masked, masked_sample_report(cleaned, masked, leaks)


# Step 8: save the cleaned, masked and rejected CSV files.
# The rejected file lists every flagged row as it arrived, with the reasons.
def save(raw, cleaned, masked, folder):
    folder.mkdir(parents=True, exist_ok=True)
    cleaned_path = folder / config.CLEANED_FILE.name
    masked_path = folder / config.MASKED_FILE.name
    rejected_path = folder / config.REJECTED_FILE.name
    cleaned.to_csv(cleaned_path, index=False)
    masked.to_csv(masked_path, index=False)
    rejected_rows(raw, cleaned).to_csv(rejected_path, index=False)
    return [cleaned_path, masked_path, rejected_path]


# Step 9: save the reports.
def write_reports(reports, folder):
    paths = []
    for key, report in reports:
        paths.append(report.save(folder / config.REPORT_FILES[key]))
    return paths


# Run every step in order. Returns True if it all worked.
def run_pipeline(input_path, output_dir, reports_dir):
    run = {"id": uuid.uuid4().hex[:8], "started": datetime.now(), "input": input_path,
           "stages": [], "files": [], "numbers": {}}
    n = run["numbers"]
    log.info("Run %s started on %s", run["id"], input_path.name)

    ok = True
    try:
        raw, inferred, n["sha256"] = run_stage(run, "1. Load", load, input_path)
        n["rows_in"] = len(raw)

        quality, _ = run_stage(run, "2. Profile raw data", profile, raw, inferred)
        reports = [("quality", quality)]

        raw_results = run_stage(run, "3. Validate raw data", validate, raw)

        cleaned, cleaning_log = run_stage(run, "4. Clean", clean, raw)
        n["rows_out"] = len(cleaned)
        n["flagged"] = int(cleaned["needs_review"].sum())
        n["changed"] = len(cleaning_log.changes)

        clean_results, more = run_stage(run, "5. Validate cleaned data", check_again,
                                        raw, raw_results, cleaned, cleaning_log)
        reports += more
        n["before"] = (len(raw_results["failures"]), rows_failed(raw_results))
        n["after"] = (len(clean_results["failures"]), rows_failed(clean_results))

        pii, n["pii"] = run_stage(run, "6. Detect PII", detect_pii, raw, cleaned)
        reports.append(("pii", pii))

        masked, sample = run_stage(run, "7. Mask PII", mask, cleaned)
        reports.append(("masked_sample", sample))

        run["files"] += run_stage(run, "8. Save datasets", save, raw, cleaned, masked, output_dir)
        run["files"] += run_stage(run, "9. Write reports", write_reports, reports, reports_dir)
    except Exception as error:
        ok = False
        # log.exception also writes where the error happened (file and line) to the log.
        log.exception("Pipeline stopped: %s", error)
    finally:
        # The run report is written even when a step failed.
        write_run_report(run, ok, reports_dir)

    log.info("Run %s %s", run["id"], "SUCCEEDED" if ok else "FAILED")
    return ok


# Write pipeline_execution_report.txt: how the run went, step by step.
def write_run_report(run, ok, reports_dir):
    finished = datetime.now()
    n = run["numbers"]
    r = Report("Pipeline run report", "Part 6: summary of the last pipeline run")

    r.section("Run")
    r.kv("Run id", run["id"])
    r.kv("Status", "SUCCESS" if ok else "FAILED")
    r.kv("Started", f"{run['started']:%Y-%m-%d %H:%M:%S}")
    r.kv("Finished", f"{finished:%Y-%m-%d %H:%M:%S}")
    r.kv("Duration", f"{(finished - run['started']).total_seconds():.2f}s")
    r.kv("Input file", run["input"].name)
    r.kv("Input SHA-256", n.get("sha256", "n/a"))
    r.kv("Reference date", config.RUN_DATE)

    r.section("Stages")
    r.table(["stage", "status", "seconds", "error"], run["stages"], max_col_width=60)

    r.section("Data")
    r.kv("Rows loaded", n.get("rows_in", "n/a"))
    r.kv("Rows written", n.get("rows_out", "n/a"))
    if "flagged" in n:
        r.kv("Rows flagged needs_review", f"{n['flagged']} ({pct(n['flagged'], n['rows_out'])})")
        r.kv("Values changed by cleaning", n["changed"])
    if "after" in n:
        r.kv("Validation failures (raw)", f"{n['before'][0]} in {n['before'][1]} rows")
        r.kv("Validation failures (cleaned)", f"{n['after'][0]} in {n['after'][1]} rows")
    if "pii" in n:
        r.kv("PII columns", ", ".join(n["pii"]["pii_columns"]))
        r.kv("Records with full identity kit", n["pii"]["identity_kit_records"])
    if ok:
        r.kv("Masking leak check", "passed")

    r.section("Files written")
    rows = [[f"{p.parent.name}/{p.name}", p.stat().st_size] for p in run["files"]]
    r.table(["file", "bytes"], rows, max_col_width=60)

    r.section("Errors")
    failed = [stage for stage in run["stages"] if stage[1] == "FAILED"]
    if not failed:
        r.line("None.")
    for stage in failed:
        r.bullet(f"{stage[0]}: {stage[3]}")
    r.line()
    r.line("Full log: logs/pipeline.log")

    path = r.save(reports_dir / config.REPORT_FILES["execution"])
    log.info("Run report written to %s", path)


# Read the options from the command line. All of them are optional.
def parse_args():
    parser = argparse.ArgumentParser(description="PII detection and data quality pipeline")
    parser.add_argument("--input", type=Path, default=config.RAW_FILE, help="the raw customer CSV")
    parser.add_argument("--output-dir", type=Path, default=config.DATA_PROCESSED, help="where to save the CSVs")
    parser.add_argument("--reports-dir", type=Path, default=config.REPORTS_DIR, help="where to save the reports")
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    setup_logging()
    success = run_pipeline(args.input.resolve(), args.output_dir.resolve(), args.reports_dir.resolve())
    sys.exit(0 if success else 1)

"""Load the raw CSV and check it has the expected schema."""

import hashlib
import logging
from pathlib import Path

import pandas as pd

from src.config import EXPECTED_COLUMNS

log = logging.getLogger(__name__)


# Raised when the input file doesn't match the expected schema.
class SchemaError(Exception):
    pass


# Read every column as text, so bad values arrive exactly as written
# Stops if the file is missing, empty, or lacks an expected column.
def load_raw(path) -> pd.DataFrame:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Input file not found: {path}")

    df = pd.read_csv(path, dtype=str, keep_default_na=False).astype(object)

    if df.empty:
        raise SchemaError(f"Input file has no data rows: {path}")

    missing = [c for c in EXPECTED_COLUMNS if c not in df.columns]
    if missing:
        raise SchemaError(f"Missing expected columns: {missing}")

    extra = [c for c in df.columns if c not in EXPECTED_COLUMNS]
    if extra:
        log.warning("Ignoring unexpected columns: %s", extra)

    df = df[EXPECTED_COLUMNS].reset_index(drop=True)
    log.info("Loaded %d rows x %d columns from %s", len(df), len(df.columns), path.name)
    return df


# Read the CSV the default pandas way, to show which types pandas guesses.
def load_inferred(path) -> pd.DataFrame:
    return pd.read_csv(path)


# Fingerprint of the input file, recorded in the execution report.
def file_sha256(path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()

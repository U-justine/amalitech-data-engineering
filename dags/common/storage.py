# Functions to read, write and move files in MinIO.

import gzip
import io
import json
from datetime import datetime, timezone
from functools import lru_cache

import boto3
import pandas as pd
from botocore.client import Config
from botocore.exceptions import ClientError

from common import config


# Connect to MinIO. The connection is made once and then reused.
@lru_cache(maxsize=1)
def s3():
    return boto3.client(
        "s3",
        endpoint_url=config.MINIO_ENDPOINT,
        aws_access_key_id=config.MINIO_USER,
        aws_secret_access_key=config.MINIO_PASSWORD,
        region_name="us-east-1",
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}, connect_timeout=5),
    )


# Create the bucket if it does not exist yet.
def make_bucket():
    try:
        s3().head_bucket(Bucket=config.BUCKET)
    except ClientError:
        s3().create_bucket(Bucket=config.BUCKET)


# List all files in a folder, oldest first.
def list_files(folder):
    files = []
    pages = s3().get_paginator("list_objects_v2").paginate(Bucket=config.BUCKET, Prefix=folder)
    for page in pages:
        for item in page.get("Contents", []):
            files.append(
                {
                    "key": item["Key"],
                    "etag": item["ETag"].strip('"'),
                    "modified": item["LastModified"].isoformat(),
                }
            )
    files.sort(key=lambda f: (f["modified"], f["key"]))
    return files


# Read a file and return its content as bytes.
def read(key):
    return s3().get_object(Bucket=config.BUCKET, Key=key)["Body"].read()


# Write bytes into a file (it is created or replaced).
def write(key, data):
    s3().put_object(Bucket=config.BUCKET, Key=key, Body=data)


# Move a file: copy it to the new name, then delete the old one.
def move(old_key, new_key):
    s3().copy_object(
        Bucket=config.BUCKET, CopySource={"Bucket": config.BUCKET, "Key": old_key}, Key=new_key
    )
    s3().delete_object(Bucket=config.BUCKET, Key=old_key)


# Read a JSON file. If the file does not exist, return the default value.
def read_json(key, default=None):
    try:
        return json.loads(read(key))
    except ClientError:
        return default


# Save a Python value (dict or list) as a JSON file.
def write_json(key, data):
    write(key, json.dumps(data, indent=2, default=str).encode())


# Today's date as text, for example "2026-12-09". Used to name folders.
def today():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


# The outbox
# A "batch" is one cleaned file waiting for the database. It is saved as two files:
#   <name>.csv.gz  the clean rows (compressed)
#   <name>.json    information about the batch (source file, row counts...)
# The .json file is written last, so we never pick up a half-written batch.


# Save a cleaned table into the outbox.
def save_batch(name, clean_rows, info):
    csv_bytes = clean_rows.to_csv(index=False).encode()
    write(f"{config.OUTBOX}{name}.csv.gz", gzip.compress(csv_bytes))
    write_json(f"{config.OUTBOX}{name}.json", info)


# Return the names of all batches waiting in the outbox, oldest first.
def waiting_batches():
    names = []
    for f in list_files(config.OUTBOX):
        if f["key"].endswith(".json"):
            name = f["key"][len(config.OUTBOX) : -len(".json")]
            names.append(name)
    return sorted(names)


# Open a batch: return its clean rows (as a table) and its information.
def open_batch(name):
    info = read_json(f"{config.OUTBOX}{name}.json")
    csv_bytes = gzip.decompress(read(f"{config.OUTBOX}{name}.csv.gz"))
    rows = pd.read_csv(io.BytesIO(csv_bytes), keep_default_na=False, na_values=[""])
    if len(rows) > 0:
        rows["order_ts"] = pd.to_datetime(rows["order_ts"])
        rows["order_date"] = rows["order_ts"].dt.date
        for column in ["order_id", "customer_id", "product_id"]:
            rows[column] = rows[column].astype(str)
    return rows, info


# Move a batch out of the outbox into another folder (loaded or quarantine).
def archive_batch(name, folder):
    for ending in [".csv.gz", ".json"]:
        move(f"{config.OUTBOX}{name}{ending}", f"{folder}{today()}/{name}{ending}")

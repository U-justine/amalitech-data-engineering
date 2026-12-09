# Writes the rows as CSV files, then uploads them to MinIO or saves them on this computer.

import csv
import io
import os

from catalog import COLUMNS


# Turn the rows into the bytes of a CSV file.
def to_csv(rows):
    buffer = io.StringIO()
    extra_columns = [name for name in (rows[0] if rows else {}) if name not in COLUMNS]
    writer = csv.DictWriter(buffer, fieldnames=COLUMNS + extra_columns)
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue().encode()


# Connect to MinIO with the settings from .env.
def minio_client():
    import boto3
    from botocore.client import Config

    return boto3.client(
        "s3",
        endpoint_url=os.environ.get("MINIO_ENDPOINT", "http://localhost:9000"),
        aws_access_key_id=os.environ["MINIO_ROOT_USER"],
        aws_secret_access_key=os.environ["MINIO_ROOT_PASSWORD"],
        region_name="us-east-1",
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )


# Upload the files to MinIO (into incoming/, or incoming/backfill/ for history).
def upload(files, subfolder=""):
    from botocore.exceptions import ClientError

    bucket = os.environ.get("MINIO_BUCKET", "raw-data")
    folder = os.environ.get("MINIO_RAW_PREFIX", "incoming/") + subfolder
    s3 = minio_client()
    try:
        s3.head_bucket(Bucket=bucket)
    except ClientError:
        s3.create_bucket(Bucket=bucket)
        print(f"Created bucket {bucket}")
    for name, data in files.items():
        s3.put_object(Bucket=bucket, Key=f"{folder}{name}", Body=data, ContentType="text/csv")
        print(f"Uploaded s3://{bucket}/{folder}{name} ({len(data):,} bytes)")


# Save the files in a folder on this computer instead of MinIO.
def save_locally(files, folder):
    os.makedirs(folder, exist_ok=True)
    for name, data in files.items():
        path = os.path.join(folder, name)
        with open(path, "wb") as f:
            f.write(data)
        print(f"Wrote {path}")

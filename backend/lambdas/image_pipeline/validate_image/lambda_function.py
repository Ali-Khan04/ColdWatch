
import json
import logging
import os

import boto3
from botocore.exceptions import ClientError

logger = logging.getLogger()
logger.setLevel(logging.INFO)

s3 = boto3.client("s3")

ALLOWED_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}

MAX_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB


def lambda_handler(event, context):
    """
    Validate an image stored in S3.

    Expected input:
    {
        "bucket": "your-bucket-name",
        "key": "incoming/sample.jpg"
    }
    """

    bucket = event.get("bucket")
    key = event.get("key")

    if not bucket or not key:
        raise ValueError("Both bucket and key are required")

    extension = os.path.splitext(key)[1].lower()

    if extension not in ALLOWED_TYPES:
        raise ValueError(f"Unsupported image extension: {extension}")

    try:
        response = s3.head_object(
            Bucket=bucket,
            Key=key
        )

    except ClientError as error:
        error_code = error.response["Error"]["Code"]
        logger.error("S3 validation failed: %s", error_code)
        raise

    content_type = response.get("ContentType", "")
    size_bytes = response.get("ContentLength", 0)

    if content_type != ALLOWED_TYPES[extension]:
        raise ValueError(
            f"Content type mismatch: {content_type}"
        )

    if size_bytes <= 0 or size_bytes > MAX_SIZE_BYTES:
        raise ValueError("Image must be between 1 byte and 10 MB")

    result = {
        "valid": True,
        "bucket": bucket,
        "key": key,
        "content_type": content_type,
        "size_bytes": size_bytes,
        "message": "Image validation successful"
    }

    logger.info("Image validated: %s", json.dumps(result))

    return result

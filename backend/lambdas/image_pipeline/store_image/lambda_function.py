
import json
import logging
import boto3
from botocore.exceptions import ClientError

logger = logging.getLogger()
logger.setLevel(logging.INFO)

s3 = boto3.client("s3")


def lambda_handler(event, context):

    bucket = event.get("bucket")
    key = event.get("key")

    if not bucket or not key:
        raise ValueError("Both bucket and key are required")

    try:
        response = s3.head_object(
            Bucket=bucket,
            Key=key
        )
    except ClientError as error:
        logger.error(
            "Could not verify stored image: %s",
            error.response["Error"]["Code"]
        )
        raise

    result = {
        "stored": True,
        "bucket": bucket,
        "key": key,
        "content_type": response.get("ContentType"),
        "size_bytes": response.get("ContentLength"),
        "last_modified": response.get("LastModified").isoformat(),
        "message": "Final image successfully verified in S3"
    }

    logger.info("Storage verification: %s", json.dumps(result))

    return result

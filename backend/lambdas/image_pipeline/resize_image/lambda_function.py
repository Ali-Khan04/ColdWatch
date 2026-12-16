
import io
import json
import logging
import boto3
from PIL import Image, ImageOps

logger = logging.getLogger()
logger.setLevel(logging.INFO)

s3 = boto3.client("s3")

MAX_DIMENSION = 1024


def lambda_handler(event, context):
    """
    Resize an image stored in S3 while preserving its aspect ratio.

    Expected input:
    {
        "bucket": "your-bucket-name",
        "key": "incoming/test-image.jpg"
    }
    """

    bucket = event.get("bucket")
    key = event.get("key")

    if not bucket or not key:
        raise ValueError("Both bucket and key are required")

    # Download the original image from S3
    response = s3.get_object(Bucket=bucket, Key=key)
    image_bytes = response["Body"].read()

    # Open image using Pillow
    with Image.open(io.BytesIO(image_bytes)) as image:
        image = ImageOps.exif_transpose(image)
        image.thumbnail(
            (MAX_DIMENSION, MAX_DIMENSION),
            Image.Resampling.LANCZOS
        )

        # Preserve the original image format
        image_format = image.format or "JPEG"

        output = io.BytesIO()

        if image_format.upper() == "JPEG":
            image = image.convert("RGB")

        image.save(output, format=image_format)
        output.seek(0)

    # Generate the output S3 key
    filename = key.rsplit("/", 1)[-1]
    output_key = f"processed/resized/{filename}"

    # Upload resized image
    s3.put_object(
        Bucket=bucket,
        Key=output_key,
        Body=output.getvalue(),
        ContentType=response.get("ContentType", "application/octet-stream")
    )

    result = {
        "bucket": bucket,
        "original_key": key,
        "resized_key": output_key,
        "max_dimension": MAX_DIMENSION,
        "message": "Image resized successfully"
    }

    logger.info("Resize result: %s", json.dumps(result))

    return result

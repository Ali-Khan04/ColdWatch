
import io
import json
import logging
import boto3

from PIL import Image, ImageDraw, ImageFont

logger = logging.getLogger()
logger.setLevel(logging.INFO)

s3 = boto3.client("s3")

WATERMARK_TEXT = "ColdWatch"
WATERMARK_OPACITY = 150


def lambda_handler(event, context):
    """
    Add a visible ColdWatch watermark to a resized image in S3.

    Expected input:
    {
        "bucket": "your-bucket-name",
        "key": "processed/resized/test-image.jpg"
    }
    """

    bucket = event.get("bucket")
    key = event.get("key")

    if not bucket or not key:
        raise ValueError("Both bucket and key are required")

    # Download resized image from S3
    response = s3.get_object(Bucket=bucket, Key=key)
    image_bytes = response["Body"].read()

    with Image.open(io.BytesIO(image_bytes)) as original:
        image = original.convert("RGBA")

    # Create transparent overlay
    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Load a default font
    font_size = max(20, image.width // 20)

    try:
        font = ImageFont.truetype("DejaVuSans.ttf", font_size)
    except OSError:
        font = ImageFont.load_default()

    # Position watermark in bottom-right corner
    padding = max(12, image.width // 40)

    text_bbox = draw.textbbox((0, 0), WATERMARK_TEXT, font=font)
    text_width = text_bbox[2] - text_bbox[0]
    text_height = text_bbox[3] - text_bbox[1]

    x = image.width - text_width - padding
    y = image.height - text_height - padding

    # Draw watermark with subtle shadow
    draw.text(
        (x + 2, y + 2),
        WATERMARK_TEXT,
        font=font,
        fill=(0, 0, 0, WATERMARK_OPACITY)
    )

    draw.text(
        (x, y),
        WATERMARK_TEXT,
        font=font,
        fill=(255, 255, 255, WATERMARK_OPACITY)
    )

    # Combine original image and watermark overlay
    watermarked = Image.alpha_composite(image, overlay)

    output = io.BytesIO()

    # JPEG does not support transparency
    output_image = watermarked.convert("RGB")

    image_format = original.format or "JPEG"

    if image_format.upper() not in ("JPEG", "PNG", "WEBP"):
        image_format = "JPEG"

    output_content_type = {
        "JPEG": "image/jpeg",
        "PNG": "image/png",
        "WEBP": "image/webp"
    }[image_format.upper()]

    output_image.save(output, format=image_format, quality=90)
    output.seek(0)

    # Generate output key
    filename = key.rsplit("/", 1)[-1]
    output_key = f"processed/watermarked/{filename}"

    # Upload watermarked image
    s3.put_object(
        Bucket=bucket,
        Key=output_key,
        Body=output.getvalue(),
        ContentType=output_content_type
    )

    result = {
        "bucket": bucket,
        "original_key": key,
        "watermarked_key": output_key,
        "watermark": WATERMARK_TEXT,
        "message": "Watermark applied successfully"
    }

    logger.info("Watermark result: %s", json.dumps(result))

    return result

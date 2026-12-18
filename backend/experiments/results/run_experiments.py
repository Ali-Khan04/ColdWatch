
import argparse
import csv
import json
import os
import re
import shutil
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import boto3
from botocore.exceptions import ClientError


# ============================================================
# COLDWATCH EXPERIMENT CONFIGURATION
# ============================================================

REGION = "us-east-1"

BUCKET = "serverless-research-cloud-lab-project"

STATE_MACHINE_ARN = (
    "arn:aws:states:us-east-1:884203718580:"
    "stateMachine:coldwatch-image-processing-workflow"
)

FUNCTIONS = [
    ("ValidateImage", "coldwatch-validate-image"),
    ("ResizeImage", "coldwatch-resize-image"),
    ("WatermarkImage", "coldwatch-watermark-image"),
    ("StoreImage", "coldwatch-store-image"),
]

BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parent.parent

MANIFEST_PATH = (
    PROJECT_ROOT / "research" / "datasets" / "metadata.csv"
)

RESULTS_DIR = BASE_DIR / "results"

LAMBDA_CSV = RESULTS_DIR / "lambda_metrics.csv"
WORKFLOW_CSV = RESULTS_DIR / "workflow_results.csv"

LOG_INGESTION_WAIT_SECONDS = 5


# ============================================================
# AWS CLIENTS
# ============================================================

sfn = boto3.client("stepfunctions", region_name=REGION)
logs = boto3.client("logs", region_name=REGION)


# ============================================================
# CSV SCHEMAS
# ============================================================

LAMBDA_FIELDS = [
    "experiment_phase",
    "execution_name",
    "execution_arn",
    "image_key",
    "function_name",
    "request_id",
    "duration_ms",
    "billed_duration_ms",
    "memory_size_mb",
    "max_memory_used_mb",
    "init_duration_ms",
    "init_status",
]

WORKFLOW_FIELDS = [
    "experiment_phase",
    "execution_name",
    "execution_arn",
    "image_key",
    "status",
    "start_time_utc",
    "stop_time_utc",
    "workflow_duration_ms",
    "lambda_count",
]


# ============================================================
# CSV UTILITIES
# ============================================================

def append_csv(path, fields, row):
    path.parent.mkdir(parents=True, exist_ok=True)

    exists = path.exists() and path.stat().st_size > 0

    with path.open("a", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fields)

        if not exists:
            writer.writeheader()

        writer.writerow(row)



def ensure_csv_schema(path, fields):
    """
    Add newly introduced columns to an existing CSV without losing rows.

    Historical rows that predate experiment_phase are labelled
    historical_existing because their original phase cannot be reliably
    reconstructed from the CSV alone.
    """
    if not path.exists() or path.stat().st_size == 0:
        return

    with path.open("r", newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        existing_fields = reader.fieldnames or []
        rows = list(reader)

    if existing_fields == fields:
        return

    if not existing_fields:
        return

    for row in rows:
        for field in fields:
            if field not in row:
                row[field] = ""
        if "experiment_phase" in fields and not row.get("experiment_phase"):
            row["experiment_phase"] = "historical_existing"

    backup_path = path.with_suffix(path.suffix + ".bak")
    shutil.copy2(path, backup_path)

    temp_path = path.with_suffix(path.suffix + ".tmp")

    with temp_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    os.replace(temp_path, path)


# ============================================================
# DATASET MANIFEST
# ============================================================

def load_dataset_keys():
    if not MANIFEST_PATH.exists():
        raise FileNotFoundError(
            f"Dataset manifest not found: {MANIFEST_PATH}"
        )

    image_keys = []

    with MANIFEST_PATH.open(
        "r", newline="", encoding="utf-8"
    ) as file:
        reader = csv.DictReader(file)

        required = {"filename", "folder"}

        if not required.issubset(reader.fieldnames or []):
            raise ValueError(
                "metadata.csv must contain filename and folder"
            )

        for row in reader:
            filename = row["filename"].strip()
            folder = row["folder"].strip()

            if not filename or not folder:
                raise ValueError(
                    f"Invalid manifest row: {row}"
                )

            image_keys.append(
                f"dataset/{folder}/{filename}"
            )

    if not image_keys:
        raise ValueError("No images found in metadata.csv")

    if len(image_keys) != len(set(image_keys)):
        raise ValueError("Duplicate image keys found")

    return image_keys


# ============================================================
# STEP FUNCTIONS OPERATIONS
# ============================================================

def start_workflow(image_key, experiment_phase):

    safe_phase = re.sub(r"[^A-Za-z0-9_-]+", "-", experiment_phase).strip("-_")
    if not safe_phase:
        raise ValueError("experiment_phase must contain letters or numbers")

    execution_name = (
        f"cw-{safe_phase[:30]}-"
        f"{datetime.now(timezone.utc):%Y%m%dT%H%M%S}-"
        f"{uuid.uuid4().hex[:8]}"
    )

    response = sfn.start_execution(
        stateMachineArn=STATE_MACHINE_ARN,
        name=execution_name,
        input=json.dumps({
            "bucket": BUCKET,
            "key": image_key,
        }),
    )

    print(f"Started: {execution_name}")
    print(f"Execution ARN: {response['executionArn']}")

    return execution_name, response["executionArn"]


def wait_for_execution(execution_arn):

    while True:
        response = sfn.describe_execution(
            executionArn=execution_arn
        )

        status = response["status"]

        if status in (
            "SUCCEEDED",
            "FAILED",
            "TIMED_OUT",
            "ABORTED",
        ):
            return response

        print(f"Workflow status: {status}")
        time.sleep(2)


def get_execution_history(execution_arn):

    events = []
    next_token = None

    while True:
        kwargs = {
            "executionArn": execution_arn,
            "includeExecutionData": True,
            "maxResults": 100,
        }

        if next_token:
            kwargs["nextToken"] = next_token

        response = sfn.get_execution_history(**kwargs)

        events.extend(response["events"])

        next_token = response.get("nextToken")

        if not next_token:
            break

    return events


# ============================================================
# EXTRACT LAMBDA REQUEST IDS
# ============================================================

def extract_lambda_request_ids(events):

    succeeded_events = [
        event
        for event in events
        if event["type"] == "TaskSucceeded"
    ]

    if len(succeeded_events) != len(FUNCTIONS):
        raise RuntimeError(
            f"Expected {len(FUNCTIONS)} successful tasks, "
            f"found {len(succeeded_events)}"
        )

    results = []

    for (state_name, function_name), event in zip(
        FUNCTIONS, succeeded_events
    ):

        output = json.loads(
            event["taskSucceededEventDetails"]["output"]
        )

        request_id = (
            output.get("SdkResponseMetadata", {}).get("RequestId")
        )

        if not request_id:
            raise RuntimeError(
                f"Request ID missing for {function_name}"
            )

        results.append({
            "state_name": state_name,
            "function_name": function_name,
            "request_id": request_id,
        })

    return results


# ============================================================
# CLOUDWATCH METRIC COLLECTION
# ============================================================


def get_report_for_request(
    function_name,
    request_id,
    start_ms,
    end_ms,
):
    log_group = f"/aws/lambda/{function_name}"

    # Retry CloudWatch queries because log ingestion is asynchronous.
    max_attempts = 8
    wait_seconds = 3

    for attempt in range(1, max_attempts + 1):

        events = []
        next_token = None

        while True:
            kwargs = {
                "logGroupName": log_group,
                "startTime": start_ms,
                "endTime": end_ms,
                "filterPattern": "REPORT",
                "limit": 10000,
            }

            if next_token:
                kwargs["nextToken"] = next_token

            response = logs.filter_log_events(**kwargs)

            events.extend(response.get("events", []))

            next_token = response.get("nextToken")

            if not next_token:
                break

        matching = [
            event["message"]
            for event in events
            if re.search(
                rf"\bRequestId:\s*{re.escape(request_id)}\b",
                event["message"],
            )
        ]

        if len(matching) == 1:
            message = matching[0]
            break

        if len(matching) > 1:
            raise RuntimeError(
                f"{function_name}: duplicate REPORT records "
                f"for {request_id}"
            )

        if attempt < max_attempts:
            print(
                f"REPORT not available for {function_name}. "
                f"Retry {attempt}/{max_attempts - 1} "
                f"in {wait_seconds}s..."
            )
            time.sleep(wait_seconds)
            wait_seconds = min(wait_seconds * 1.5, 15)

    else:
        raise RuntimeError(
            f"{function_name}: REPORT not found for "
            f"{request_id} after {max_attempts} attempts"
        )

    def extract(pattern):
        match = re.search(pattern, message)
        return float(match.group(1)) if match else None

    metrics = {
        "duration_ms": extract(r"Duration:\s*([\d.]+)\s*ms"),
        "billed_duration_ms": extract(
            r"Billed Duration:\s*(\d+)\s*ms"
        ),
        "memory_size_mb": extract(
            r"Memory Size:\s*(\d+)\s*MB"
        ),
        "max_memory_used_mb": extract(
            r"Max Memory Used:\s*(\d+)\s*MB"
        ),
        "init_duration_ms": extract(
            r"Init Duration:\s*([\d.]+)\s*ms"
        ),
    }

    required_metrics = [
        "duration_ms",
        "billed_duration_ms",
        "memory_size_mb",
        "max_memory_used_mb",
    ]

    if any(metrics[key] is None for key in required_metrics):
        raise RuntimeError(
            f"Incomplete REPORT record for {request_id}: {message}"
        )

    metrics["init_status"] = (
        "init_reported"
        if metrics["init_duration_ms"] is not None
        else "no_init_reported"
    )

    return metrics


# ============================================================
# RUN ONE WORKFLOW EXPERIMENT
# ============================================================

def run_experiment(image_key, experiment_phase):

    execution_name, execution_arn = start_workflow(image_key, experiment_phase)

    execution = wait_for_execution(execution_arn)

    print(f"Workflow finished: {execution['status']}")

    if execution["status"] != "SUCCEEDED":
        raise RuntimeError(
            f"Execution {execution_name} failed: "
            f"{execution['status']}"
        )

    events = get_execution_history(execution_arn)

    request_records = extract_lambda_request_ids(events)

    # Allow CloudWatch time to ingest invocation logs.
    time.sleep(LOG_INGESTION_WAIT_SECONDS)

    start_ms = int(execution["startDate"].timestamp() * 1000) - 5000
    end_ms = int(execution["stopDate"].timestamp() * 1000) + 10000

    # Collect all Lambda metrics first.
    lambda_rows = []

    for record in request_records:

        metrics = get_report_for_request(
            record["function_name"],
            record["request_id"],
            start_ms,
            end_ms,
        )

        lambda_row = {
            "experiment_phase": experiment_phase,
            "execution_name": execution_name,
            "execution_arn": execution_arn,
            "image_key": image_key,
            "function_name": record["function_name"],
            "request_id": record["request_id"],
            **metrics,
        }

        lambda_rows.append(lambda_row)

        print(
            f"Collected {record['function_name']}: "
            f"{metrics['duration_ms']} ms"
        )

    # Save Lambda records after all four are collected.
    for row in lambda_rows:
        append_csv(LAMBDA_CSV, LAMBDA_FIELDS, row)

    start_date = execution["startDate"]
    stop_date = execution["stopDate"]

    workflow_duration = (
        stop_date - start_date
    ).total_seconds() * 1000

    workflow_row = {
        "experiment_phase": experiment_phase,
        "execution_name": execution_name,
        "execution_arn": execution_arn,
        "image_key": image_key,
        "status": execution["status"],
        "start_time_utc": start_date.astimezone(
            timezone.utc
        ).isoformat(),
        "stop_time_utc": stop_date.astimezone(
            timezone.utc
        ).isoformat(),
        "workflow_duration_ms": round(workflow_duration, 3),
        "lambda_count": len(request_records),
    }

    append_csv(WORKFLOW_CSV, WORKFLOW_FIELDS, workflow_row)

    print(f"\nWorkflow duration: {workflow_duration:.2f} ms")


# ============================================================
# MAIN
# ============================================================

def main():

    parser = argparse.ArgumentParser(
        description="ColdWatch automated experiment runner"
    )

    parser.add_argument(
        "--key",
        default="dataset/jpg/jpg_001.jpg",
        help="S3 image key for a single-image experiment",
    )

    parser.add_argument(
        "--count",
        type=int,
        default=1,
        help="Number of repeated executions of one image",
    )

    parser.add_argument(
        "--all",
        action="store_true",
        help="Run one experiment for every image in metadata.csv",
    )

    parser.add_argument(
        "--delay",
        type=float,
        default=3,
        help="Delay between workflow executions in seconds",
    )

    parser.add_argument(
        "--phase",
        required=True,
        help=(
            "Label for this experiment batch, e.g. validate_384, "
            "resize_384, baseline_repeat"
        ),
    )

    args = parser.parse_args()

    if args.count < 1:
        parser.error("--count must be at least 1")

    if args.delay < 0:
        parser.error("--delay cannot be negative")

    if args.all:
        image_keys = load_dataset_keys()
    else:
        image_keys = [args.key] * args.count

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    # Safely upgrade old CSV headers before writing any new measurements.
    ensure_csv_schema(LAMBDA_CSV, LAMBDA_FIELDS)
    ensure_csv_schema(WORKFLOW_CSV, WORKFLOW_FIELDS)

    print("\n====================================")
    print("       COLDWATCH EXPERIMENTS")
    print("====================================")
    print(f"Region: {REGION}")
    print(f"Experiment phase: {args.phase}")
    print(f"Total experiments: {len(image_keys)}")
    print(f"Results directory: {RESULTS_DIR}")

    for index, image_key in enumerate(image_keys, start=1):

        print(
            f"\n========== Experiment "
            f"{index}/{len(image_keys)} =========="
        )

        print(f"Image: {image_key}")

        run_experiment(image_key, args.phase)

        if index < len(image_keys):
            time.sleep(args.delay)

    print("\n====================================")
    print("       EXPERIMENTS COMPLETED")
    print("====================================")
    print(f"Lambda metrics: {LAMBDA_CSV}")
    print(f"Workflow metrics: {WORKFLOW_CSV}")


if __name__ == "__main__":
    main()

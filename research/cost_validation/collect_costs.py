#!/usr/bin/env python3
"""Collect tagged AWS costs and compare them with ColdWatch's empirical model.

Cost Explorer dates use an inclusive start and exclusive end. The report keeps
UsageQuantity grouped by usage type because quantities with different units
must not be summed together.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from datetime import date, datetime, time, timezone
from pathlib import Path
from typing import Any

import boto3
from botocore.exceptions import BotoCoreError, ClientError

REPO_ROOT = Path(__file__).resolve().parents[2]
API_DIR = REPO_ROOT / "backend" / "api"
sys.path.insert(0, str(API_DIR))

try:
    from estimator import estimate_workload
except ImportError as exc:  # pragma: no cover - environment-specific import
    raise SystemExit(
        "Could not import backend/api/estimator.py. Run this script from the "
        "ColdWatch repository and ensure its model_data directory is present."
    ) from exc

DEFAULT_REGION = "us-east-1"
DEFAULT_STATE_MACHINE_ARN = (
    "arn:aws:states:us-east-1:884203718580:stateMachine:"
    "coldwatch-image-processing-workflow"
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Compare tagged AWS Cost Explorer costs with ColdWatch model estimates."
    )
    parser.add_argument("--start", required=True, help="Start date YYYY-MM-DD (inclusive).")
    parser.add_argument("--end", required=True, help="End date YYYY-MM-DD (exclusive).")
    parser.add_argument("--region", default=DEFAULT_REGION)
    parser.add_argument("--state-machine-arn", default=DEFAULT_STATE_MACHINE_ARN)
    parser.add_argument("--tag-key", default="CostValidationScope")
    parser.add_argument("--tag-value", default="ImageWorkflow")
    parser.add_argument("--image-size", choices=["small", "medium", "large"], default="medium")
    parser.add_argument(
        "--cold-start-mode",
        choices=["warm", "observed_mix", "cold"],
        default="observed_mix",
    )
    parser.add_argument("--validate-memory", type=int, choices=[256, 384, 512], default=512)
    parser.add_argument("--resize-memory", type=int, choices=[384, 512], default=512)
    parser.add_argument("--watermark-memory", type=int, choices=[384, 512], default=512)
    parser.add_argument("--store-memory", type=int, choices=[384, 512], default=512)
    parser.add_argument(
        "--image-count",
        type=int,
        default=None,
        help="Optional manual execution count; by default count executions from Step Functions.",
    )
    parser.add_argument(
        "--output-dir",
        default=str(REPO_ROOT / "research" / "cost_validation" / "results"),
    )
    return parser.parse_args()


def parse_date(value: str, label: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise SystemExit(f"{label} must use YYYY-MM-DD format.") from exc


def get_execution_counts(
    sfn_client: Any,
    state_machine_arn: str,
    start_date: date,
    end_date: date,
) -> dict[str, Any]:
    """Count every execution started in [start, end), grouped by status."""
    start_dt = datetime.combine(start_date, time.min, tzinfo=timezone.utc)
    end_dt = datetime.combine(end_date, time.min, tzinfo=timezone.utc)
    counts: dict[str, int] = defaultdict(int)
    total = 0
    next_token = None

    while True:
        request: dict[str, Any] = {
            "stateMachineArn": state_machine_arn,
            "maxResults": 1000,
        }
        if next_token:
            request["nextToken"] = next_token
        page = sfn_client.list_executions(**request)

        executions = page.get("executions", [])
        stop_paging = False
        for execution in executions:
            started = execution["startDate"].astimezone(timezone.utc)
            if started < start_dt:
                stop_paging = True
                break
            if start_dt <= started < end_dt:
                status = execution.get("status", "UNKNOWN")
                counts[status] += 1
                total += 1

        if stop_paging:
            break
        next_token = page.get("nextToken")
        if not next_token:
            break

    return {"total": total, "by_status": dict(sorted(counts.items()))}


def get_tagged_cost_rows(
    ce_client: Any,
    start_date: date,
    end_date: date,
    tag_key: str,
    tag_value: str,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    next_token = None

    while True:
        request: dict[str, Any] = {
            "TimePeriod": {"Start": start_date.isoformat(), "End": end_date.isoformat()},
            "Granularity": "DAILY",
            "Metrics": ["UnblendedCost", "UsageQuantity"],
            "GroupBy": [
                {"Type": "DIMENSION", "Key": "SERVICE"},
                {"Type": "DIMENSION", "Key": "USAGE_TYPE"},
            ],
            "Filter": {
                "Tags": {
                    "Key": tag_key,
                    "Values": [tag_value],
                    "MatchOptions": ["EQUALS"],
                }
            },
        }
        if next_token:
            request["NextPageToken"] = next_token
        response = ce_client.get_cost_and_usage(**request)

        for day in response.get("ResultsByTime", []):
            for group in day.get("Groups", []):
                keys = group.get("Keys", ["", ""])
                metrics = group.get("Metrics", {})
                cost = metrics.get("UnblendedCost", {})
                usage = metrics.get("UsageQuantity", {})
                rows.append(
                    {
                        "date": day.get("TimePeriod", {}).get("Start", ""),
                        "service": keys[0] if len(keys) > 0 else "",
                        "usage_type": keys[1] if len(keys) > 1 else "",
                        "unblended_cost_usd": float(cost.get("Amount", 0.0)),
                        "cost_unit": cost.get("Unit", "USD"),
                        "usage_quantity": float(usage.get("Amount", 0.0)),
                        "usage_unit": usage.get("Unit", ""),
                    }
                )

        next_token = response.get("NextPageToken")
        if not next_token:
            break

    return rows


def sum_service_cost(rows: list[dict[str, Any]], token: str) -> float:
    return sum(
        row["unblended_cost_usd"]
        for row in rows
        if token in row["service"].lower()
    )


def percent_error(actual: float, predicted: float) -> float | None:
    if predicted <= 0:
        return None
    return abs(actual - predicted) / predicted * 100.0


def main() -> int:
    args = parse_args()
    start_date = parse_date(args.start, "--start")
    end_date = parse_date(args.end, "--end")
    if end_date <= start_date:
        raise SystemExit("--end must be later than --start; --end is exclusive.")

    if args.image_count is not None:
        if args.image_count < 1:
            raise SystemExit("--image-count must be at least 1.")
        execution_counts = {
            "total": args.image_count,
            "by_status": {"MANUAL_COUNT": args.image_count},
        }
    else:
        sfn = boto3.client("stepfunctions", region_name=args.region)
        execution_counts = get_execution_counts(
            sfn, args.state_machine_arn, start_date, end_date
        )

    execution_count = execution_counts["total"]
    if execution_count < 1:
        raise SystemExit(
            "No workflow executions were found in this date range. Check the "
            "state machine ARN and dates, or supply --image-count explicitly."
        )
    if execution_count > 1_000_000:
        raise SystemExit(
            "This range contains over one million executions; split the range "
            "into smaller validation windows."
        )

    model_input = {
        "image_size": args.image_size,
        "images_per_workload": 1,
        "monthly_workloads": execution_count,
        "cold_start_mode": args.cold_start_mode,
        "memory_configuration": {
            "validate": args.validate_memory,
            "resize": args.resize_memory,
            "watermark": args.watermark_memory,
            "store": args.store_memory,
        },
    }
    model = estimate_workload(model_input)
    predicted_lambda = (
        model["costs"]["lambda_per_image_usd"] * execution_count
    )
    predicted_step_functions = (
        model["costs"]["step_functions_per_image_usd"] * execution_count
    )
    predicted_total = predicted_lambda + predicted_step_functions

    ce = boto3.client("ce", region_name="us-east-1")
    rows = get_tagged_cost_rows(
        ce, start_date, end_date, args.tag_key, args.tag_value
    )

    actual_lambda = sum_service_cost(rows, "lambda")
    actual_step_functions = sum_service_cost(rows, "step functions")
    actual_total = sum(row["unblended_cost_usd"] for row in rows)

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    stem = f"cost-validation-{start_date.isoformat()}-to-{end_date.isoformat()}"
    csv_path = output_dir / f"{stem}.csv"
    json_path = output_dir / f"{stem}.json"

    fieldnames = [
        "date", "service", "usage_type", "unblended_cost_usd",
        "cost_unit", "usage_quantity", "usage_unit",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    summary = {
        "period": {
            "start_inclusive": start_date.isoformat(),
            "end_exclusive": end_date.isoformat(),
            "region": args.region,
        },
        "attribution": {
            "tag_key": args.tag_key,
            "tag_value": args.tag_value,
            "state_machine_arn": args.state_machine_arn,
        },
        "workload": {
            "workflow_executions": execution_count,
            "execution_status_counts": execution_counts["by_status"],
            "images_per_execution": 1,
            "image_size_sample": args.image_size,
            "cold_start_mode": args.cold_start_mode,
            "memory_configuration_mb": model_input["memory_configuration"],
        },
        "predicted_model_cost_usd": {
            "lambda": predicted_lambda,
            "step_functions": predicted_step_functions,
            "total": predicted_total,
        },
        "aws_cost_explorer_unblended_cost_usd": {
            "lambda": actual_lambda,
            "step_functions": actual_step_functions,
            "total_tagged": actual_total,
        },
        "absolute_percentage_error_vs_model_percent": {
            "lambda": percent_error(actual_lambda, predicted_lambda),
            "step_functions": percent_error(actual_step_functions, predicted_step_functions),
            "total": percent_error(actual_total, predicted_total),
        },
        "usage_by_service_and_usage_type": rows,
        "limitations": [
            "Cost Explorer data is delayed and may be revised; do not query immediately after a test run.",
            "UnblendedCost is the reported AWS cost metric, not a per-execution invoice; free-tier treatment, discounts, credits, rounding, and shared account usage can affect comparison.",
            "Only costs carrying the activated resource cost-allocation tag are included.",
            "The API Lambda is intentionally not tagged as part of the four-function image workflow model.",
            "The analytical model currently assumes its configured Step Functions transitions per image; compare its Step Functions prediction with observed usage quantity and inspect the state-machine definition before drawing conclusions.",
            "S3, CloudWatch Logs, data transfer, and other excluded services are not part of the current analytical model.",
            "UsageQuantity is retained per usage type because AWS reports different units that must not be added together.",
        ],
    }
    json_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print(f"Executions counted: {execution_count}")
    print(f"Cost Explorer rows: {len(rows)}")
    print(f"Predicted model cost: ${predicted_total:.8f}")
    print(f"AWS tagged unblended cost: ${actual_total:.8f}")
    if not rows:
        print(
            "WARNING: Cost Explorer returned no tagged rows. Confirm tag activation "
            "and allow the billing data refresh to complete."
        )
    print(f"CSV: {csv_path}")
    print(f"JSON: {json_path}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (BotoCoreError, ClientError) as exc:
        print(f"AWS API error: {exc}", file=sys.stderr)
        raise SystemExit(2)

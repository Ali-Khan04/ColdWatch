"""Empirical ColdWatch performance and cost estimator (stdlib only)."""

import csv
import math
from pathlib import Path
from statistics import median

DATA = Path(__file__).resolve().parent / "model_data"

FUNCTIONS = {
    "validate": (
        "coldwatch-validate-image",
        "Validate image",
        [256, 384, 512],
    ),
    "resize": (
        "coldwatch-resize-image",
        "Resize image",
        [384, 512],
    ),
    "watermark": (
        "coldwatch-watermark-image",
        "Watermark image",
        [384, 512],
    ),
    "store": (
        "coldwatch-store-image",
        "Store image",
        [384, 512],
    ),
}

# These exact images form the three-image matched subset used by
# the 24-configuration experiment. They are representative samples,
# not universal image-size thresholds.
IMAGE_SAMPLES = {
    "small": {
        "image_key": "dataset/jpeg/jpeg_004.jpeg",
        "filename": "jpeg_004.jpeg",
        "size_kb": 57.56,
        "width": 960,
        "height": 1280,
        "format": "JPEG",
    },
    "medium": {
        "image_key": "dataset/png/png_015.png",
        "filename": "png_015.png",
        "size_kb": 240.68,
        "width": 389,
        "height": 449,
        "format": "PNG",
    },
    "large": {
        "image_key": "dataset/png/png_017.png",
        "filename": "png_017.png",
        "size_kb": 1170.12,
        "width": 1139,
        "height": 705,
        "format": "PNG",
    },
}

STEP_TRANSITIONS = 4
STEP_TRANSITION_USD = 0.000025


def read_model_csv(name):
    path = DATA / name

    if not path.is_file():
        raise RuntimeError(
            f"Estimator data file is missing: {name}"
        )

    with path.open(
        "r",
        encoding="utf-8-sig",
        newline="",
    ) as handle:
        return list(csv.DictReader(handle))


def number(value, label):
    try:
        result = float(value)
    except (TypeError, ValueError):
        raise RuntimeError(f"Invalid model value: {label}")

    if not math.isfinite(result):
        raise RuntimeError(f"Invalid model value: {label}")

    return result


def whole_number(value, label, minimum, maximum):
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        raise ValueError(
            f"{label} must be a whole number."
        )

    if (
        not parsed.is_integer()
        or not minimum <= parsed <= maximum
    ):
        raise ValueError(
            f"{label} must be a whole number "
            f"from {minimum:,} to {maximum:,}."
        )

    return int(parsed)


def estimate_workload(payload):
    if not isinstance(payload, dict):
        raise ValueError(
            "Request body must be a JSON object."
        )

    image_size = str(
        payload.get("image_size", "medium")
    ).lower()

    if image_size not in IMAGE_SAMPLES:
        raise ValueError(
            "Image size must be small, medium, or large."
        )

    sample = IMAGE_SAMPLES[image_size]

    supplied_memory = (
        payload.get("memory_configuration") or {}
    )

    if not isinstance(supplied_memory, dict):
        raise ValueError(
            "memory_configuration must be a JSON object."
        )

    memory = {}

    for key, (function_name, label, options) in FUNCTIONS.items():
        selected = whole_number(
            supplied_memory.get(key, 512),
            f"{label} memory",
            min(options),
            max(options),
        )

        if selected not in options:
            allowed = ", ".join(
                str(value) for value in options
            )

            raise ValueError(
                f"{label} memory must be one of "
                f"{allowed} MB."
            )

        memory[key] = selected

    images_per_workload = whole_number(
        payload.get("images_per_workload", 1),
        "Images per workload",
        1,
        100,
    )

    monthly_workloads = whole_number(
        payload.get("monthly_workloads", 10000),
        "Monthly workloads",
        1,
        1_000_000,
    )

    cold_mode = str(
        payload.get("cold_start_mode", "observed_mix")
    ).lower()

    if cold_mode not in {"warm", "observed_mix", "cold"}:
        raise ValueError(
            "Cold-start mode must be warm, observed_mix, or cold."
        )

    # Build the exact configuration key used by the V2
    # complete-case experimental predictions.
    configuration = " | ".join(
        f"{FUNCTIONS[key][0]}={memory[key]}MB"
        for key in FUNCTIONS
    )

    all_predictions = read_model_csv(
        "common_image_configuration_predictions.csv"
    )

    selected_rows = [
        row
        for row in all_predictions
        if (
            row["image_key"] == sample["image_key"]
            and row["configuration"] == configuration
        )
    ]

    if len(selected_rows) != len(FUNCTIONS):
        raise ValueError(
            "No complete measured prediction exists for "
            "this image and memory configuration."
        )

    by_function = {
        row["function_name"]: row
        for row in selected_rows
    }

    function_predictions = []
    handler_duration_ms = 0.0
    lambda_cost_per_image = 0.0

    for key, (function_name, label, _) in FUNCTIONS.items():
        row = by_function.get(function_name)

        if row is None:
            raise RuntimeError(
                f"Model data is incomplete for {function_name}."
            )

        duration = number(
            row["predicted_duration_ms"],
            "predicted duration",
        )

        billed = number(
            row["observed_median_billed_duration_ms"],
            "billed duration",
        )

        cost = number(
            row["estimated_lambda_cost_usd"],
            "Lambda cost",
        )

        handler_duration_ms += duration
        lambda_cost_per_image += cost

        function_predictions.append({
            "label": label,
            "function_name": function_name,
            "memory_mb": memory[key],
            "predicted_duration_ms": round(duration, 3),
            "observed_median_billed_duration_ms": round(
                billed, 3
            ),
            "estimated_lambda_cost_usd": cost,
        })

    # Use the actual measured orchestration residuals
    # from the common-image experimental subset.
    overhead_rows = read_model_csv(
        "common_image_workflow_overhead.csv"
    )

    overhead_values = [
        number(
            row["orchestration_overhead_ms"],
            "orchestration overhead",
        )
        for row in overhead_rows
        if (
            row.get("orchestration_overhead_ms") not in (
                None,
                "",
            )
            and float(row["orchestration_overhead_ms"]) >= 0
        )
    ]

    if not overhead_values:
        raise RuntimeError(
            "No workflow-overhead measurements were found."
        )

    overhead_ms = median(overhead_values)

    # Historical initialization evidence.
    cold_rows = read_model_csv(
        "cold_start/cold_start_summary.csv"
    )

    if not cold_rows:
        raise RuntimeError(
            "Cold-start summary is empty."
        )

    cold = cold_rows[0]

    total_workflows = number(
        cold["all_workflows"],
        "workflow count",
    )

    init_workflows = number(
        cold["workflows_with_reported_init"],
        "init workflow count",
    )

    init_share = (
        init_workflows / total_workflows
        if total_workflows
        else 0.0
    )

    mean_init_ms = number(
        cold["mean_sum_reported_init_ms"],
        "mean init duration",
    )

    median_init_ms = number(
        cold["median_sum_reported_init_ms"],
        "median init duration",
    )

    # Performance calculations.
    warm_ms = handler_duration_ms + overhead_ms

    expected_init_ms = (
        init_share * mean_init_ms
    )

    observed_mix_ms = warm_ms + expected_init_ms
    cold_ms = warm_ms + median_init_ms

    selected_ms = {
        "warm": warm_ms,
        "observed_mix": observed_mix_ms,
        "cold": cold_ms,
    }[cold_mode]

    # Cost calculations.
    step_cost_per_image = (
        STEP_TRANSITIONS * STEP_TRANSITION_USD
    )

    total_cost_per_image = (
        lambda_cost_per_image + step_cost_per_image
    )

    monthly_image_executions = (
        monthly_workloads * images_per_workload
    )

    # Selected-memory initialization observations
    # are returned for transparency in the UI.
    init_rows = read_model_csv(
        "cold_start/init_duration_by_function_memory.csv"
    )

    init_by_function = []

    for key, (function_name, label, _) in FUNCTIONS.items():
        match = next(
            (
                row
                for row in init_rows
                if (
                    row["function_name"] == function_name
                    and int(float(row["memory_size_mb"]))
                    == memory[key]
                )
            ),
            None,
        )

        if match:
            init_by_function.append({
                "label": label,
                "memory_mb": memory[key],
                "observations": int(
                    float(match["init_observations"])
                ),
                "mean_init_ms": round(
                    number(match["mean_init_ms"], "mean init"),
                    2,
                ),
                "median_init_ms": round(
                    number(match["median_init_ms"], "median init"),
                    2,
                ),
            })

    return {
        "input": {
            "image_size": image_size,
            "memory_configuration": memory,
            "images_per_workload": images_per_workload,
            "monthly_workloads": monthly_workloads,
            "cold_start_mode": cold_mode,
        },
        "sample_image": sample,
        "function_predictions": function_predictions,
        "predictions": {
            "handler_duration_ms": round(
                handler_duration_ms, 3
            ),
            "orchestration_overhead_ms": round(
                overhead_ms, 3
            ),
            "warm_workflow_ms": round(warm_ms, 3),
            "observed_mix_workflow_ms": round(
                observed_mix_ms, 3
            ),
            "cold_workflow_ms": round(cold_ms, 3),
            "selected_workflow_ms": round(
                selected_ms, 3
            ),
            "selected_workload_ms": round(
                selected_ms * images_per_workload,
                3,
            ),
        },
        "costs": {
            "lambda_per_image_usd": lambda_cost_per_image,
            "step_functions_per_image_usd": (
                step_cost_per_image
            ),
            "total_per_image_usd": total_cost_per_image,
            "total_per_workload_usd": (
                total_cost_per_image * images_per_workload
            ),
            "monthly_image_executions": (
                monthly_image_executions
            ),
            "monthly_lambda_cost_usd": (
                lambda_cost_per_image
                * monthly_image_executions
            ),
            "monthly_step_functions_cost_usd": (
                step_cost_per_image
                * monthly_image_executions
            ),
            "estimated_monthly_cost_usd": (
                total_cost_per_image
                * monthly_image_executions
            ),
        },
        "cold_start_evidence": {
            "workflows_with_reported_init": int(
                init_workflows
            ),
            "workflows_observed": int(
                total_workflows
            ),
            "reported_init_workflow_share": init_share,
            "mean_reported_init_ms_when_present": round(
                mean_init_ms, 2
            ),
            "median_reported_init_ms_when_present": round(
                median_init_ms, 2
            ),
            "expected_init_adjustment_ms": round(
                expected_init_ms, 2
            ),
            "selected_memory_init_observations": (
                init_by_function
            ),
        },
        "model_evidence": {
            "matched_experimental_images": 3,
            "memory_configurations_tested": 24,
            "workflow_overhead_observations": len(
                overhead_values
            ),
            "workflow_overhead_median_ms": round(
                overhead_ms, 3
            ),
            "step_functions_transitions_per_image": (
                STEP_TRANSITIONS
            ),
        },
        "assumptions": [
            "Small, medium, and large refer to the three representative images in the matched experiment; they are not universal size thresholds.",
            "Latency uses measured per-image Lambda medians plus the median orchestration residual from the common-image experiment.",
            "For multiple images, batch duration is a sequential linear estimate; concurrency is not modelled.",
            "The observed-mix cold-start adjustment uses the historical Init Duration reporting share as a proxy, not a guaranteed production cold-start probability.",
            "Cold-start observations are pooled across tested memory configurations and are based on a small, heterogeneous sample.",
            "Cost uses measured non-init billed durations, Lambda request charges, and four Step Functions transitions per image execution. No separate cold-start compute charge is added.",
            "S3, CloudWatch Logs, data transfer, taxes, free-tier credits, and account-specific discounts are excluded.",
        ],
    }

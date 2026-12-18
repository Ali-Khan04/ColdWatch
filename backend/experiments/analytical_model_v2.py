#!/usr/bin/env python3
"""
ColdWatch analytical model v2.

Run from repository root:
    python backend/experiments/analytical_model.py

This version deliberately avoids filling missing image/memory measurements
with global averages:
  A) memory optimization uses only images directly measured at every required
     function/memory combination (complete-case comparison);
  B) dataset-wide evaluation uses the fully measured baseline configuration:
     Validate 256 MB, Resize 512 MB, Watermark 512 MB, Store 512 MB.

All time estimates use observed per-image medians from records without a
reported Init Duration. "no_init_reported" is not proof of a warm environment.
"""
from __future__ import annotations

import argparse
import itertools
import math
from pathlib import Path

import pandas as pd

FUNCTIONS = [
    "coldwatch-validate-image",
    "coldwatch-resize-image",
    "coldwatch-watermark-image",
    "coldwatch-store-image",
]
MEMORY_OPTIONS = {
    "coldwatch-validate-image": [256, 384, 512],
    "coldwatch-resize-image": [384, 512],
    "coldwatch-watermark-image": [384, 512],
    "coldwatch-store-image": [384, 512],
}
BASELINE_CONFIG = {
    "coldwatch-validate-image": 256,
    "coldwatch-resize-image": 512,
    "coldwatch-watermark-image": 512,
    "coldwatch-store-image": 512,
}

LAMBDA_GB_SECOND_USD = 0.0000166667
LAMBDA_REQUEST_USD = 0.20 / 1_000_000
STEP_FUNCTION_TRANSITION_USD = 0.000025
STEP_FUNCTION_TRANSITIONS_PER_EXECUTION = 4


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--input", default="backend/experiments/analysis/joined_execution_metrics.csv")
    p.add_argument("--output-dir", default="backend/experiments/analysis/model")
    p.add_argument("--lambda-rate", type=float, default=LAMBDA_GB_SECOND_USD)
    p.add_argument("--request-rate", type=float, default=LAMBDA_REQUEST_USD)
    p.add_argument("--step-transition-rate", type=float, default=STEP_FUNCTION_TRANSITION_USD)
    p.add_argument("--step-transitions", type=int, default=STEP_FUNCTION_TRANSITIONS_PER_EXECUTION)
    p.add_argument("--monthly-invocations", type=int, default=10000)
    return p.parse_args()


def usd_for_lambda(memory_mb: int, billed_ms: float, rate: float, request_rate: float) -> float:
    return (memory_mb / 1024.0) * (billed_ms / 1000.0) * rate + request_rate


def main():
    args = parse_args()
    src = Path(args.input)
    out = Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)
    if not src.exists():
        raise FileNotFoundError(f"Input not found: {src}. Run analyze_experiments.py first.")

    raw = pd.read_csv(src)
    required = {
        "execution_arn", "image_key", "function_name", "duration_ms",
        "billed_duration_ms", "memory_size_mb", "init_status",
        "workflow_duration_ms", "status",
    }
    missing = required - set(raw.columns)
    if missing:
        raise ValueError(f"Missing required columns: {sorted(missing)}")

    for c in ["duration_ms", "billed_duration_ms", "memory_size_mb", "workflow_duration_ms"]:
        raw[c] = pd.to_numeric(raw[c], errors="coerce")
    raw = raw[raw["status"].eq("SUCCEEDED") & raw["function_name"].isin(FUNCTIONS)].copy()
    raw["memory_size_mb"] = raw["memory_size_mb"].astype(int)

    # Keep initialization evidence separate from ordinary invocation model.
    init = raw["init_status"].fillna("unknown").eq("init_reported")
    raw.assign(init_reported=init).groupby(
        ["function_name", "memory_size_mb"], as_index=False
    ).agg(
        invocations=("duration_ms", "size"),
        init_reports=("init_reported", "sum"),
        mean_init_duration_ms=("init_duration_ms", "mean") if "init_duration_ms" in raw.columns
        else ("duration_ms", "size"),
    ).to_csv(out / "initialization_observations.csv", index=False)

    data = raw.loc[~init].copy()
    if data.empty:
        raise ValueError("No records without reported Init Duration are available.")

    # One robust observation per image/function/memory: median across repeats.
    per_image = data.groupby(
        ["function_name", "memory_size_mb", "image_key"], as_index=False
    ).agg(
        predicted_duration_ms=("duration_ms", "median"),
        predicted_billed_duration_ms=("billed_duration_ms", "median"),
        repetitions=("duration_ms", "size"),
    )
    per_image.to_csv(out / "per_image_function_model.csv", index=False)

    # Exact image intersection for which all 4 functions have all supported
    # memory settings directly measured.
    required_pairs = {
        (fn, mem) for fn in FUNCTIONS for mem in MEMORY_OPTIONS[fn]
    }
    available = set(zip(per_image["function_name"], per_image["memory_size_mb"]))
    missing_pairs = required_pairs - available
    if missing_pairs:
        raise ValueError(f"Required function/memory pairs have no measurements: {sorted(missing_pairs)}")

    image_sets = {
        pair: set(per_image.loc[
            (per_image.function_name == pair[0]) &
            (per_image.memory_size_mb == pair[1]), "image_key"
        ])
        for pair in required_pairs
    }
    common_images = sorted(set.intersection(*image_sets.values()))
    if not common_images:
        raise ValueError("No images have direct measurements for every configuration option.")

    # Estimate orchestration residual for the same common-image subset, using
    # executions where all four Lambda REPORT records have no reported init.
    common_rows = data[data["image_key"].isin(common_images)].copy()
    executions = common_rows.groupby(["execution_arn", "image_key"], as_index=False).agg(
        lambda_count=("function_name", "nunique"),
        sum_handler_duration_ms=("duration_ms", "sum"),
        workflow_duration_ms=("workflow_duration_ms", "first"),
    )
    executions = executions[executions.lambda_count.eq(4)].copy()
    executions["orchestration_overhead_ms"] = (
        executions.workflow_duration_ms - executions.sum_handler_duration_ms
    )
    valid_overhead = executions[executions.orchestration_overhead_ms >= 0]
    if valid_overhead.empty:
        raise ValueError("No valid non-negative orchestration residuals for common images.")
    overhead_median = float(valid_overhead.orchestration_overhead_ms.median())
    overhead_mean = float(valid_overhead.orchestration_overhead_ms.mean())
    executions.to_csv(out / "common_image_workflow_overhead.csv", index=False)

    # Lookup direct per-image measurements. No global fallback is permitted.
    lookup = per_image.set_index(["function_name", "memory_size_mb", "image_key"])
    prediction_rows = []
    config_rows = []
    for combo in itertools.product(*[MEMORY_OPTIONS[f] for f in FUNCTIONS]):
        config = dict(zip(FUNCTIONS, combo))
        image_times, image_costs, image_lambda_costs = [], [], []
        for image_key in common_images:
            total_ms = 0.0
            lambda_cost = 0.0
            for fn in FUNCTIONS:
                mem = config[fn]
                record = lookup.loc[(fn, mem, image_key)]
                duration = float(record.predicted_duration_ms)
                billed_ms = float(record.predicted_billed_duration_ms)
                function_cost = usd_for_lambda(mem, billed_ms, args.lambda_rate, args.request_rate)
                total_ms += duration
                lambda_cost += function_cost
                prediction_rows.append({
                    "configuration": " | ".join(f"{f}={config[f]}MB" for f in FUNCTIONS),
                    "image_key": image_key,
                    "function_name": fn,
                    "memory_mb": mem,
                    "predicted_duration_ms": duration,
                    "observed_median_billed_duration_ms": billed_ms,
                    "estimated_lambda_cost_usd": function_cost,
                })
            workflow_ms = total_ms + overhead_median
            step_cost = args.step_transitions * args.step_transition_rate
            image_times.append(workflow_ms)
            image_lambda_costs.append(lambda_cost)
            image_costs.append(lambda_cost + step_cost)

        config_rows.append({
            **{f"{fn}_memory_mb": config[fn] for fn in FUNCTIONS},
            "predicted_workflow_ms_mean": sum(image_times) / len(image_times),
            "predicted_workflow_ms_median": float(pd.Series(image_times).median()),
            "estimated_lambda_cost_usd_per_execution_mean": sum(image_lambda_costs) / len(image_lambda_costs),
            "estimated_step_functions_cost_usd_per_execution": (
                args.step_transitions * args.step_transition_rate
            ),
            "estimated_total_cost_usd_per_execution_mean": sum(image_costs) / len(image_costs),
            "estimated_monthly_cost_usd": sum(image_costs) / len(image_costs) * args.monthly_invocations,
            "directly_measured_images": len(common_images),
            "fallback_estimates_used": 0,
        })

    configs = pd.DataFrame(config_rows).sort_values(
        ["predicted_workflow_ms_mean", "estimated_total_cost_usd_per_execution_mean"]
    )
    configs.to_csv(out / "memory_configuration_optimizer.csv", index=False)
    pd.DataFrame(prediction_rows).to_csv(out / "common_image_configuration_predictions.csv", index=False)

    # Pareto frontier: no other row is both faster and cheaper.
    frontier = []
    for _, row in configs.iterrows():
        dominated = (
            (configs.predicted_workflow_ms_mean <= row.predicted_workflow_ms_mean) &
            (configs.estimated_total_cost_usd_per_execution_mean <= row.estimated_total_cost_usd_per_execution_mean) &
            (
                (configs.predicted_workflow_ms_mean < row.predicted_workflow_ms_mean) |
                (configs.estimated_total_cost_usd_per_execution_mean < row.estimated_total_cost_usd_per_execution_mean)
            )
        ).any()
        if not dominated:
            frontier.append(row)
    pd.DataFrame(frontier).to_csv(out / "pareto_frontier.csv", index=False)

    # Dataset-wide measured baseline. All image/function/memory combinations
    # are directly observed at this exact baseline setting.
    baseline_rows = data.copy()
    for fn, mem in BASELINE_CONFIG.items():
        baseline_rows = baseline_rows[
            ~baseline_rows.function_name.eq(fn) | baseline_rows.memory_size_mb.eq(mem)
        ]
    baseline_per_image = baseline_rows.groupby(["execution_arn", "image_key"], as_index=False).agg(
        lambda_count=("function_name", "nunique"),
        sum_handler_duration_ms=("duration_ms", "sum"),
        sum_billed_duration_ms=("billed_duration_ms", "sum"),
        workflow_duration_ms=("workflow_duration_ms", "first"),
    )
    baseline_per_image = baseline_per_image[baseline_per_image.lambda_count.eq(4)].copy()
    baseline_per_image["predicted_workflow_ms"] = (
        baseline_per_image.sum_handler_duration_ms + overhead_median
    )
    step_cost = args.step_transitions * args.step_transition_rate
    baseline_per_image["estimated_lambda_cost_usd"] = 0.0

    # Calculate each function's cost from its directly observed median billed duration.
    base_lookup = per_image.set_index(["function_name", "memory_size_mb", "image_key"])
    for idx, row in baseline_per_image.iterrows():
        total_cost = 0.0
        for fn, mem in BASELINE_CONFIG.items():
            key = (fn, mem, row.image_key)
            if key not in base_lookup.index:
                total_cost = float("nan")
                break
            billed = float(base_lookup.loc[key, "predicted_billed_duration_ms"])
            total_cost += usd_for_lambda(mem, billed, args.lambda_rate, args.request_rate)
        baseline_per_image.loc[idx, "estimated_lambda_cost_usd"] = total_cost
    baseline_per_image["estimated_step_functions_cost_usd"] = step_cost
    baseline_per_image["estimated_total_cost_usd"] = (
        baseline_per_image.estimated_lambda_cost_usd + step_cost
    )
    baseline_per_image.to_csv(out / "dataset_wide_baseline_per_image.csv", index=False)

    baseline_summary = pd.DataFrame([{
        "configuration": "Validate=256MB | Resize=512MB | Watermark=512MB | Store=512MB",
        "images_evaluated": baseline_per_image.image_key.nunique(),
        "workflow_duration_mean_ms": baseline_per_image.predicted_workflow_ms.mean(),
        "workflow_duration_median_ms": baseline_per_image.predicted_workflow_ms.median(),
        "lambda_cost_mean_usd": baseline_per_image.estimated_lambda_cost_usd.mean(),
        "step_functions_cost_usd": step_cost,
        "total_cost_mean_usd": baseline_per_image.estimated_total_cost_usd.mean(),
        "estimated_monthly_cost_usd": baseline_per_image.estimated_total_cost_usd.mean() * args.monthly_invocations,
    }])
    baseline_summary.to_csv(out / "dataset_wide_baseline_summary.csv", index=False)

    fastest = configs.iloc[0]
    cheapest = configs.loc[configs.estimated_total_cost_usd_per_execution_mean.idxmin()]
    report = f"""# ColdWatch Analytical Model — Complete-Case Version

## Data basis
- Successful workflow executions in source CSV: {raw.execution_arn.nunique()}
- Lambda records in source CSV: {len(raw)}
- Lambda records without a reported Init Duration used for ordinary-duration estimates: {len(data)}
- Images with direct measurements for every function and every supported memory setting: {len(common_images)}
- Memory configurations evaluated: {len(configs)}
- Fallback estimates in optimizer: 0

## Memory optimization (matched-image comparison)
The optimizer compares all 24 configurations on the same {len(common_images)} images.
Every function/memory/image estimate comes from direct measurements; no global-average fallback is used.

### Fastest predicted configuration
{fastest.to_string()}

### Lowest estimated cost configuration
{cheapest.to_string()}

## Dataset-wide measured baseline
This result uses the directly measured baseline configuration on the full dataset.
{baseline_summary.to_string(index=False)}

## Orchestration overhead
- Median residual: {overhead_median:.2f} ms
- Mean residual: {overhead_mean:.2f} ms
- Residual is workflow elapsed time minus the sum of the four Lambda handler Duration values, for executions with four non-init-reported Lambda records and common-image inputs.

## Interpretation and limitations
- The memory optimizer is a matched-image comparison over the common subset, not a claim that all 37 images were measured at every memory setting.
- Dataset-wide results are reported separately for the fully measured baseline configuration.
- `no_init_reported` means no Init Duration appeared in the REPORT record; it does not prove that the invocation was warm.
- The model uses per-image median handler duration and billed duration across repetitions.
- Workflow time is predicted as the sum of four function durations plus the median measured orchestration residual.
- The 24 combinations are analytical predictions, not 24 end-to-end configurations run on AWS.
- Cost uses measured median billed durations, Lambda request charges, and the configured Step Functions transition count.
- Excludes S3, CloudWatch Logs, data transfer, taxes, free-tier credits, and account-specific discounts.
- Prices are configurable and default to first-tier us-east-1 x86 on-demand list rates.

## Pricing references
- Lambda: https://aws.amazon.com/lambda/pricing/
- Step Functions: https://aws.amazon.com/step-functions/pricing/
"""
    (out / "model_results.md").write_text(report, encoding="utf-8")

    print("\\nCOLDWATCH ANALYTICAL MODEL V2 COMPLETE")
    print(f"Optimizer images (matched complete-case): {len(common_images)}")
    print(f"Configurations evaluated: {len(configs)}")
    print("Fallback estimates: 0")
    print(f"Median orchestration residual: {overhead_median:.2f} ms")
    print("\\nFASTEST CONFIGURATION (matched images)")
    print(configs.iloc[0].to_string())
    print("\\nLOWEST COST CONFIGURATION (matched images)")
    print(configs.loc[configs.estimated_total_cost_usd_per_execution_mean.idxmin()].to_string())
    print("\\nDATASET-WIDE MEASURED BASELINE")
    print(baseline_summary.to_string(index=False))
    print(f"\\nOutputs saved to: {out}")


if __name__ == "__main__":
    main()
